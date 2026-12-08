"""Authentication service for Keycloak OIDC, LDAP, and sovereign JWT tokens."""

import hashlib
import logging
import secrets
import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import Settings, get_settings
from services.platform_api.src.core.exceptions import (
    AuthenticationError,
    EntityAlreadyExistsError,
)
from services.platform_api.src.core.security.jwt import (
    ExpiredTokenError,
    InvalidTokenError,
    decode_jwt,
    encode_jwt,
)
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.ldap_service import LDAPService

logger = logging.getLogger(__name__)

KEYCLOAK_ROLE_MAPPING: dict[str, UserRole] = {
    "admin": UserRole.ADMIN,
    "administrator": UserRole.ADMIN,
    "platform_admin": UserRole.ADMIN,
    "approver": UserRole.APPROVER,
    "model_approver": UserRole.APPROVER,
    "ml_engineer": UserRole.ML_ENGINEER,
    "ml-engineer": UserRole.ML_ENGINEER,
    "data_engineer": UserRole.DATA_ENGINEER,
    "data-engineer": UserRole.DATA_ENGINEER,
    "platform_engineer": UserRole.PLATFORM_ENGINEER,
    "platform-engineer": UserRole.PLATFORM_ENGINEER,
    "operator": UserRole.OPERATOR,
    "auditor": UserRole.AUDITOR,
    "compliance_auditor": UserRole.AUDITOR,
    "viewer": UserRole.VIEWER,
    "readonly": UserRole.VIEWER,
}


class AuthService:
    """Authentication and identity synchronization service."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
        ldap_service: LDAPService | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.ldap_service = ldap_service or LDAPService(self.settings)

    def map_keycloak_roles_to_platform_role(self, roles: list[str]) -> UserRole:
        """Map Keycloak realm/resource roles into highest priority Platform UserRole."""
        priority = [
            UserRole.ADMIN,
            UserRole.APPROVER,
            UserRole.ML_ENGINEER,
            UserRole.DATA_ENGINEER,
            UserRole.PLATFORM_ENGINEER,
            UserRole.OPERATOR,
            UserRole.AUDITOR,
            UserRole.VIEWER,
        ]

        mapped_roles: set[UserRole] = set()
        for role_str in roles:
            norm = role_str.strip().lower().replace("-", "_")
            if norm in KEYCLOAK_ROLE_MAPPING:
                mapped_roles.add(KEYCLOAK_ROLE_MAPPING[norm])
            # Direct string match on UserRole enum values
            for ur in UserRole:
                if norm == ur.value.lower():
                    mapped_roles.add(ur)

        for role in priority:
            if role in mapped_roles:
                return role

        return UserRole.VIEWER

    def create_token_for_user(self, user: User, expires_in: int | None = None) -> str:
        """Generate signed platform session JWT token for a user account."""
        lifetime = expires_in or self.settings.JWT_EXPIRATION_SECONDS
        claims: dict[str, Any] = {
            "sub": str(user.id),
            "preferred_username": user.username,
            "email": user.email,
            "name": user.full_name,
            "roles": [user.role.value],
            "realm_access": {
                "roles": [user.role.value.lower(), user.role.value],
            },
            "iss": f"{self.settings.KEYCLOAK_ENDPOINT_URL}/realms/{self.settings.KEYCLOAK_REALM}",
            "aud": self.settings.KEYCLOAK_CLIENT_ID,
        }
        return encode_jwt(
            payload=claims,
            secret_key=self.settings.JWT_SECRET_KEY,
            algorithm=self.settings.JWT_ALGORITHM,
            expires_in=lifetime,
        )

    def verify_token(self, token: str) -> dict[str, Any]:
        """Verify and decode a JSON Web Token."""
        try:
            return decode_jwt(
                token=token,
                secret_key=self.settings.JWT_SECRET_KEY,
                verify_exp=True,
                algorithms=[self.settings.JWT_ALGORITHM],
            )
        except ExpiredTokenError as exc:
            raise AuthenticationError("Token has expired.") from exc
        except InvalidTokenError as exc:
            raise AuthenticationError(f"Invalid authentication token: {exc}") from exc

    async def get_or_create_user_from_claims(self, claims: dict[str, Any]) -> User:
        """Resolve existing user or perform Just-In-Time (JIT) provisioning from OIDC claims."""
        sub = str(claims.get("sub", "")).strip()
        username = str(claims.get("preferred_username") or claims.get("username") or sub).strip()
        email = str(claims.get("email") or f"{username}@internal.platform").strip()
        full_name = str(claims.get("name") or claims.get("full_name") or username).strip()

        # Extract roles from standard Keycloak / OIDC locations
        roles_list: list[str] = []
        if isinstance(claims.get("realm_access"), dict):
            realm_roles = claims["realm_access"].get("roles", [])
            if isinstance(realm_roles, list):
                roles_list.extend(str(r) for r in realm_roles)
        if isinstance(claims.get("roles"), list):
            roles_list.extend(str(r) for r in claims["roles"])

        resolved_role = self.map_keycloak_roles_to_platform_role(roles_list)

        # 1. Search by UUID if sub is valid UUID
        user: User | None = None
        user_uuid: uuid.UUID | None = None
        try:
            if sub:
                user_uuid = uuid.UUID(sub)
                user = await self.session.get(User, user_uuid)
        except ValueError:
            user_uuid = None

        # 2. Search by username or email
        if user is None:
            stmt = select(User).where(or_(User.username == username, User.email == email))
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()

        if user is not None:
            # Sync metadata / role updates from Identity Provider
            updated = False
            if full_name and user.full_name != full_name:
                user.full_name = full_name
                updated = True
            if email and user.email != email:
                user.email = email
                updated = True
            if roles_list and user.role != resolved_role:
                user.role = resolved_role
                updated = True

            if updated:
                self.session.add(user)
                await self.session.flush()
            return user

        # 3. JIT User Provisioning
        new_id = user_uuid or uuid.uuid4()
        user = User(
            id=new_id,
            username=username,
            email=email,
            full_name=full_name,
            role=resolved_role,
            is_active=True,
        )
        self.session.add(user)
        await self.session.flush()
        logger.info("JIT provisioned user %s (role: %s) from OIDC claims", username, resolved_role)
        return user

    async def authenticate_user(self, username: str, password: str) -> tuple[User, str]:
        """Authenticate user against LDAP or local database and issue signed JWT."""
        clean_username = username.strip()

        # Try LDAP directory authentication if configured or user in directory
        if self.ldap_service.enabled or clean_username.lower() in self.ldap_service._mock_directory:
            ldap_user_info = await self.ldap_service.authenticate(clean_username, password)
            if ldap_user_info is None:
                raise AuthenticationError("Invalid username or password.")
            claims = {
                "preferred_username": ldap_user_info["username"],
                "email": ldap_user_info["email"],
                "name": ldap_user_info["full_name"],
                "roles": [ldap_user_info["role"].value],
            }
            user = await self.get_or_create_user_from_claims(claims)
            if not user.is_active:
                raise AuthenticationError("User account is inactive.")
            token = self.create_token_for_user(user)
            self.session.add(
                AuditEvent(
                    action=AuditAction.LOGIN,
                    user_id=user.id,
                    user_name=user.username,
                    resource_type="User",
                    resource_id=str(user.id),
                    details={"provider": "ldap", "email": user.email},
                )
            )
            await self.session.flush()
            return user, token

        # Fallback to local user lookup
        stmt = select(User).where(
            or_(User.username == clean_username, User.email == clean_username)
        )
        result = await self.session.execute(stmt)
        local_user: User | None = result.scalar_one_or_none()

        if local_user is None:
            raise AuthenticationError("Invalid username or password.")

        if not local_user.is_active:
            raise AuthenticationError("User account is inactive.")

        if not local_user.password_hash or not self.verify_password(password, local_user.password_hash):
            raise AuthenticationError("Invalid username or password.")

        token = self.create_token_for_user(local_user)
        self.session.add(
            AuditEvent(
                action=AuditAction.LOGIN,
                user_id=local_user.id,
                user_name=local_user.username,
                resource_type="User",
                resource_id=str(local_user.id),
                details={"provider": "local", "email": local_user.email},
            )
        )
        await self.session.flush()
        return local_user, token

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash password using salted PBKDF2-HMAC-SHA256 with 100,000 iterations."""
        salt = secrets.token_hex(16)
        key = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
        )
        return f"{salt}${key.hex()}"

    @staticmethod
    def verify_password(password: str, stored_hash: str) -> bool:
        """Verify password against stored salt$hash in constant time."""
        try:
            salt, hash_hex = stored_hash.split("$", 1)
            computed_key = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
            )
            return secrets.compare_digest(computed_key.hex(), hash_hex)
        except Exception:
            return False

    async def register_user(
        self,
        username: str,
        email: str,
        full_name: str,
        password: str,
        role: UserRole = UserRole.ML_ENGINEER,
        client_ip: str | None = None,
    ) -> tuple[User, str]:
        """Register a new local user with salted PBKDF2 password hashing and issue JWT."""
        clean_username = username.strip().lower()
        clean_email = email.strip().lower()

        # Check existing username or email
        stmt = select(User).where(
            or_(User.username == clean_username, User.email == clean_email)
        )
        res = await self.session.execute(stmt)
        existing = res.scalar_one_or_none()
        if existing is not None:
            raise EntityAlreadyExistsError(
                f"User with username '{username}' or email '{email}' already exists."
            )

        pw_hash = self.hash_password(password)
        new_user = User(
            username=clean_username,
            email=clean_email,
            full_name=full_name.strip(),
            role=role,
            is_active=True,
            auth_provider="local",
            status="Active",
            password_hash=pw_hash,
        )
        self.session.add(new_user)
        await self.session.flush()

        # Assign to default team if team exists
        team_stmt = select(Team).limit(1)
        team_res = await self.session.execute(team_stmt)
        default_team = team_res.scalar_one_or_none()
        if default_team is not None:
            membership = TeamMember(team_id=default_team.id, user_id=new_user.id, role="MEMBER")
            self.session.add(membership)

        token = self.create_token_for_user(new_user)

        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                user_id=new_user.id,
                user_name=new_user.username,
                resource_type="User",
                resource_id=str(new_user.id),
                request_ip=client_ip,
                details={
                    "username": new_user.username,
                    "email": new_user.email,
                    "role": new_user.role.value,
                    "provider": "local",
                },
            )
        )
        await self.session.commit()
        await self.session.refresh(new_user)
        return new_user, token
