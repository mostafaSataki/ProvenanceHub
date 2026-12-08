"""Integration and API tests for Keycloak OIDC, LDAP, and sovereign authentication."""

import time
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.api.deps import require_roles
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.exceptions import AuthenticationError, ForbiddenError
from services.platform_api.src.core.security.jwt import (
    ExpiredTokenError,
    InvalidTokenError,
    decode_jwt,
    encode_jwt,
)
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.ldap_service import LDAPService


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database with enforced foreign keys."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with session override."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_jwt_core_encode_decode_unit() -> None:
    """Test pure-Python JWT module encode, decode, expiration, and signature validation."""
    secret = "test_super_secret_signing_key_12345"
    payload = {"sub": "user-123", "role": "ML_ENGINEER"}

    # 1. Valid token
    token = encode_jwt(payload, secret_key=secret, expires_in=60)
    decoded = decode_jwt(token, secret_key=secret)
    assert decoded["sub"] == "user-123"
    assert decoded["role"] == "ML_ENGINEER"
    assert "exp" in decoded

    # 2. Tampered signature
    parts = token.split(".")
    tampered_token = f"{parts[0]}.{parts[1]}.invalidsignature"
    with pytest.raises(InvalidTokenError, match="Invalid token signature"):
        decode_jwt(tampered_token, secret_key=secret)

    # 3. Expired token
    expired_token = encode_jwt(payload, secret_key=secret, expires_in=-10)
    with pytest.raises(ExpiredTokenError, match="Token expired"):
        decode_jwt(expired_token, secret_key=secret)

    # 4. Wrong secret
    with pytest.raises(InvalidTokenError, match="Invalid token signature"):
        decode_jwt(token, secret_key="wrong_secret_key")


@pytest.mark.asyncio
async def test_keycloak_jwt_authentication_success(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify authenticating with a valid Keycloak OIDC JWT token."""
    settings = get_settings()

    # Create active user
    user = User(
        username="keycloak_alice",
        email="alice@provenancehub.local",
        full_name="Alice Keycloak",
        role=UserRole.ML_ENGINEER,
        is_active=True,
    )
    test_db.add(user)
    await test_db.commit()
    await test_db.refresh(user)

    # Generate token with Keycloak-style claims
    auth_service = AuthService(session=test_db, settings=settings)
    token = auth_service.create_token_for_user(user)

    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "keycloak_alice"
    assert data["email"] == "alice@provenancehub.local"
    assert data["role"] == "ML_ENGINEER"
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_jit_user_provisioning_from_keycloak_claims(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify Just-In-Time (JIT) provisioning when a new user logs in via Keycloak."""
    settings = get_settings()

    new_sub = str(uuid.uuid4())
    claims = {
        "sub": new_sub,
        "preferred_username": "new_jit_user",
        "email": "jit@provenancehub.internal",
        "name": "JIT Provisioned Engineer",
        "realm_access": {
            "roles": ["approver", "offline_access"],
        },
    }

    token = encode_jwt(
        payload=claims,
        secret_key=settings.JWT_SECRET_KEY,
        expires_in=3600,
    )

    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "new_jit_user"
    assert data["email"] == "jit@provenancehub.internal"
    assert data["full_name"] == "JIT Provisioned Engineer"
    # Role must be mapped from Keycloak role 'approver' -> APPROVER
    assert data["role"] == "APPROVER"
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_expired_jwt_token_returns_401(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify expired token is rejected with HTTP 401 Unauthorized."""
    settings = get_settings()

    expired_claims = {
        "sub": str(uuid.uuid4()),
        "preferred_username": "expired_user",
        "exp": int(time.time()) - 100,
        "iat": int(time.time()) - 200,
    }

    token = encode_jwt(
        payload=expired_claims,
        secret_key=settings.JWT_SECRET_KEY,
        expires_in=None,
    )

    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401
    data = resp.json()
    assert data["type"] == "https://errors.platform.internal/UNAUTHORIZED"
    assert "expired" in data["detail"].lower()


@pytest.mark.asyncio
async def test_tampered_jwt_signature_returns_401(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify token with invalid cryptographic signature is rejected with HTTP 401."""
    valid_format_bad_sig = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ."
        "invalid_signature_bits"
    )

    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {valid_format_bad_sig}"},
    )
    assert resp.status_code == 401
    data = resp.json()
    assert data["type"] == "https://errors.platform.internal/UNAUTHORIZED"


@pytest.mark.asyncio
async def test_inactive_user_token_returns_401(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify inactive/disabled user token is rejected with HTTP 401."""
    settings = get_settings()

    disabled_user = User(
        username="disabled_user",
        email="disabled@provenancehub.local",
        full_name="Disabled User",
        role=UserRole.VIEWER,
        is_active=False,
    )
    test_db.add(disabled_user)
    await test_db.commit()
    await test_db.refresh(disabled_user)

    auth_service = AuthService(session=test_db, settings=settings)
    token = auth_service.create_token_for_user(disabled_user)

    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401
    data = resp.json()
    assert "inactive" in data["detail"].lower()


@pytest.mark.asyncio
async def test_auth_token_exchange_and_verify(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify /api/v1/auth/token exchange and /api/v1/auth/verify endpoints."""
    user = User(
        username="bob_engineer",
        email="bob@provenancehub.local",
        full_name="Bob Engineer",
        role=UserRole.ML_ENGINEER,
        is_active=True,
    )
    test_db.add(user)
    await test_db.commit()

    # 1. Exchange token
    token_resp = await client.post(
        "/api/v1/auth/token",
        json={"username": "bob_engineer", "password": "any_password"},
    )
    assert token_resp.status_code == 200
    data = token_resp.json()
    token = data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["username"] == "bob_engineer"

    # 2. Verify valid token
    verify_resp = await client.post(
        "/api/v1/auth/verify",
        json={"token": token},
    )
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()
    assert verify_data["valid"] is True
    assert verify_data["username"] == "bob_engineer"
    assert verify_data["role"] == "ML_ENGINEER"

    # 3. Verify invalid token
    invalid_verify = await client.post(
        "/api/v1/auth/verify",
        json={"token": "bad.token.signature"},
    )
    assert invalid_verify.status_code == 200
    assert invalid_verify.json()["valid"] is False


@pytest.mark.asyncio
async def test_auth_token_exchange_unknown_user_returns_401(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify /api/v1/auth/token rejects unknown users with HTTP 401."""
    resp = await client.post(
        "/api/v1/auth/token",
        json={"username": "nonexistent_user", "password": "password"},
    )
    assert resp.status_code == 401
    data = resp.json()
    assert data["type"] == "https://errors.platform.internal/UNAUTHORIZED"


@pytest.mark.asyncio
async def test_auth_config_endpoint(
    client: AsyncClient,
) -> None:
    """Verify /api/v1/auth/config returns air-gapped configuration."""
    resp = await client.get("/api/v1/auth/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "auth_enabled" in data
    assert "keycloak_realm" in data
    assert data["keycloak_realm"] == "provenance-hub"


@pytest.mark.asyncio
async def test_ldap_authentication_flow(
    test_db: AsyncSession,
) -> None:
    """Verify corporate LDAP authentication and group-to-role resolution."""
    settings = get_settings()
    ldap_service = LDAPService(settings)
    # Register mock directory user belonging to corporate AI-Approvers group
    ldap_service.register_mock_user(
        username="ldap_charlie",
        password="ldap_secure_password_99",
        email="charlie@corp.internal",
        full_name="Charlie LDAP Approver",
        groups=["cn=ai-approvers,ou=groups,dc=sovereign,dc=internal"],
    )

    auth_service = AuthService(
        session=test_db,
        settings=settings,
        ldap_service=ldap_service,
    )

    # Authenticate via LDAP
    user, token = await auth_service.authenticate_user(
        username="ldap_charlie",
        password="ldap_secure_password_99",
    )
    assert user.username == "ldap_charlie"
    assert user.email == "charlie@corp.internal"
    assert user.role == UserRole.APPROVER
    assert token is not None

    # Verify wrong password fails
    with pytest.raises(AuthenticationError):
        await auth_service.authenticate_user(
            username="ldap_charlie",
            password="wrong_password",
        )


@pytest.mark.asyncio
async def test_rbac_require_roles_enforcement(
    test_db: AsyncSession,
) -> None:
    """Verify server-side RBAC dependency enforcement (403 Forbidden)."""
    admin_user = User(
        username="admin_user",
        email="admin@provenancehub.local",
        full_name="Admin",
        role=UserRole.ADMIN,
        is_active=True,
    )
    viewer_user = User(
        username="viewer_user",
        email="viewer@provenancehub.local",
        full_name="Viewer",
        role=UserRole.VIEWER,
        is_active=True,
    )
    test_db.add_all([admin_user, viewer_user])
    await test_db.commit()

    checker = require_roles(UserRole.ADMIN, UserRole.APPROVER)

    # Authorized: admin passes
    authorized_res = await checker(current_user=admin_user)
    assert authorized_res.username == "admin_user"

    # Unauthorized: viewer rejected with ForbiddenError
    with pytest.raises(ForbiddenError, match="does not have required permissions"):
        await checker(current_user=viewer_user)


@pytest.mark.asyncio
async def test_local_user_registration_and_login(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify new user registration, token issuance, and subsequent password login."""
    # 1. Register new user
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "reza_engineer",
            "email": "reza@company.local",
            "full_name": "Reza Engineer",
            "password": "SecurePassword123!",
            "role": "ML_ENGINEER",
        },
    )
    assert reg_resp.status_code == 201
    data = reg_resp.json()
    assert data["user"]["username"] == "reza_engineer"
    assert data["user"]["email"] == "reza@company.local"
    assert "access_token" in data
    token = data["access_token"]

    # Access /api/v1/me with the issued token
    me_resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["username"] == "reza_engineer"

    # 2. Login with correct password
    login_resp = await client.post(
        "/api/v1/auth/token",
        json={"username": "reza_engineer", "password": "SecurePassword123!"},
    )
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()

    # 3. Login with wrong password rejected
    bad_login = await client.post(
        "/api/v1/auth/token",
        json={"username": "reza_engineer", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401


@pytest.mark.asyncio
async def test_duplicate_registration_rejected(
    client: AsyncClient,
    test_db: AsyncSession,
) -> None:
    """Verify duplicate username or email is rejected with 409 Conflict."""
    payload = {
        "username": "unique_user",
        "email": "unique@company.local",
        "full_name": "Unique User",
        "password": "Password123!",
    }
    resp1 = await client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 201

    # Duplicate username
    resp2 = await client.post(
        "/api/v1/auth/register",
        json={**payload, "email": "different@company.local"},
    )
    assert resp2.status_code == 409

    # Duplicate email
    resp3 = await client.post(
        "/api/v1/auth/register",
        json={**payload, "username": "different_user"},
    )
    assert resp3.status_code == 409
