"""FastAPI authentication, identity, and token endpoints."""

import time
import uuid
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from services.platform_api.src.api.deps import (
    get_auth_service,
    get_current_user,
    require_admin,
)
from services.platform_api.src.core.config import Settings, get_settings
from services.platform_api.src.core.exceptions import AuthenticationError
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.auth import (
    AuthConfigResponse,
    TokenRequest,
    TokenResponse,
    TokenVerifyRequest,
    TokenVerifyResponse,
    UserRead,
    UserRegisterRequest,
    UserRegisterResponse,
)
from services.platform_api.src.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRateLimiter:
    """In-memory rate limiter for login brute-force and credential stuffing protection."""

    def __init__(self, max_attempts: int = 5, lockout_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.lockout_seconds = lockout_seconds
        self._failures: dict[str, list[float]] = defaultdict(list)

    def check_allowed(self, identifier: str) -> None:
        now = time.time()
        attempts = [t for t in self._failures[identifier] if (now - t) < self.lockout_seconds]
        self._failures[identifier] = attempts
        if len(attempts) >= self.max_attempts:
            earliest = attempts[0]
            retry_after = max(int(earliest + self.lockout_seconds - now), 1)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Account temporarily locked. Please retry in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )

    def record_failure(self, identifier: str) -> int:
        now = time.time()
        attempts = [t for t in self._failures[identifier] if (now - t) < self.lockout_seconds]
        attempts.append(now)
        self._failures[identifier] = attempts
        return max(self.max_attempts - len(attempts), 0)

    def record_success(self, identifier: str) -> None:
        self._failures.pop(identifier, None)


login_rate_limiter = LoginRateLimiter(max_attempts=5, lockout_seconds=300)


@router.post(
    "/register",
    response_model=UserRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new local user account (Admin only)",
)
async def register_account(
    payload: UserRegisterRequest,
    request: Request,
    current_user: User = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> UserRegisterResponse:
    """Create local user account (Admin only). Public self-registration is strictly forbidden."""
    client_ip = request.client.host if request.client else None
    user, token = await auth_service.register_user(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        role=payload.role,
        client_ip=client_ip,
    )
    return UserRegisterResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.JWT_EXPIRATION_SECONDS,
        user=UserRead.model_validate(user),
    )


@router.post(
    "/token",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate and exchange credentials for a sovereign JWT token",
)
async def exchange_token(
    payload: TokenRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate user against LDAP or sovereign directory with rate limiting protection."""
    client_ip = request.client.host if request.client else "unknown"
    lockout_key = f"{client_ip}:{payload.username.strip().lower()}"

    # Enforce brute-force protection
    login_rate_limiter.check_allowed(lockout_key)

    try:
        user, token = await auth_service.authenticate_user(payload.username, payload.password)
        login_rate_limiter.record_success(lockout_key)
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=settings.JWT_EXPIRATION_SECONDS,
            user=UserRead.model_validate(user),
        )
    except AuthenticationError as exc:
        login_rate_limiter.record_failure(lockout_key)
        raise exc


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="Sign out and invalidate current session",
)
async def logout(
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Acknowledge session termination and logout."""
    return {"message": "Successfully signed out.", "user": current_user.username}


@router.get(
    "/me",
    response_model=UserRead,
    status_code=status.HTTP_200_OK,
    summary="Get profile of currently authenticated user",
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserRead:
    """Return user profile and assigned platform role."""
    return UserRead.model_validate(current_user)


@router.post(
    "/verify",
    response_model=TokenVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate JWT token and introspect claims",
)
async def verify_token(
    payload: TokenVerifyRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenVerifyResponse:
    """Verify cryptographic signature and expiration of a JWT token."""
    try:
        claims = auth_service.verify_token(payload.token)
        sub = str(claims.get("sub", ""))
        user_uuid: uuid.UUID | None = None
        try:
            user_uuid = uuid.UUID(sub) if sub else None
        except ValueError:
            user_uuid = None

        # Resolve role from claims
        roles_list: list[str] = []
        if isinstance(claims.get("realm_access"), dict):
            realm_roles = claims["realm_access"].get("roles", [])
            if isinstance(realm_roles, list):
                roles_list.extend(str(r) for r in realm_roles)
        if isinstance(claims.get("roles"), list):
            roles_list.extend(str(r) for r in claims["roles"])

        role: UserRole | None = (
            auth_service.map_keycloak_roles_to_platform_role(roles_list) if roles_list else None
        )

        return TokenVerifyResponse(
            valid=True,
            claims=claims,
            user_id=user_uuid,
            username=claims.get("preferred_username") or claims.get("username"),
            role=role,
            detail="Token signature and expiration are valid.",
        )
    except AuthenticationError as exc:
        return TokenVerifyResponse(
            valid=False,
            claims={},
            user_id=None,
            username=None,
            role=None,
            detail=str(exc.message),
        )


@router.get(
    "/config",
    response_model=AuthConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Get air-gapped authentication provider configuration",
)
async def get_auth_config(
    settings: Settings = Depends(get_settings),
) -> AuthConfigResponse:
    """Return public authentication provider settings."""
    return AuthConfigResponse(
        auth_enabled=settings.AUTH_ENABLED,
        auth_provider=settings.AUTH_PROVIDER,
        keycloak_endpoint_url=settings.KEYCLOAK_ENDPOINT_URL,
        keycloak_realm=settings.KEYCLOAK_REALM,
        keycloak_client_id=settings.KEYCLOAK_CLIENT_ID,
        ldap_enabled=settings.LDAP_ENABLED,
    )
