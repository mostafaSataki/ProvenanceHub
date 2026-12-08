"""Automated test suite for T-070 User Profile & Account Management."""

import io
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import ApiToken, User, UserSession
from services.platform_api.src.services.auth_service import AuthService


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
    """HTTP client with test session override."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seed_users(test_db: AsyncSession) -> tuple[User, User, str, str]:
    """Seed test users (ML Engineer and Admin) and return user entities and auth tokens."""
    settings = get_settings()
    auth_service = AuthService(session=test_db, settings=settings)

    team_id = uuid.uuid4()
    team = Team(id=team_id, name="AI Platform", description="Core AI team")
    test_db.add(team)

    user1 = User(
        id=uuid.uuid4(),
        username="mostafa",
        email="mostafa@company.local",
        full_name="Mostafa Amiri",
        role=UserRole.ML_ENGINEER,
        is_active=True,
        auth_provider="sso",
    )
    user2 = User(
        id=uuid.uuid4(),
        username="other_engineer",
        email="other@company.local",
        full_name="Other Engineer",
        role=UserRole.ML_ENGINEER,
        is_active=True,
        auth_provider="sso",
    )
    test_db.add_all([user1, user2])
    await test_db.flush()

    member = TeamMember(team_id=team_id, user_id=user1.id, role="MEMBER")
    project1 = Project(
        id=uuid.uuid4(),
        name="OCR",
        team_id=team_id,
        description="OCR Project",
        created_by=user1.id,
    )
    project2 = Project(
        id=uuid.uuid4(),
        name="Document Intelligence",
        team_id=team_id,
        description="Doc Intel",
        created_by=user1.id,
    )
    test_db.add_all([member, project1, project2])
    await test_db.commit()

    token1 = auth_service.create_token_for_user(user1)
    token2 = auth_service.create_token_for_user(user2)

    return user1, user2, token1, token2


@pytest.mark.asyncio
async def test_profile_001_get_own_profile(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-PROFILE-001: Authenticated user requests /api/v1/me -> 200 and own profile only."""
    user1, _, token1, _ = seed_users

    resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token1}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == str(user1.id)
    assert data["username"] == "mostafa"
    assert data["email"] == "mostafa@company.local"
    assert data["full_name"] == "Mostafa Amiri"
    assert data["role"] == "ML_ENGINEER"
    assert data["team"] == "AI Platform"
    assert data["is_idp_managed"] is True


@pytest.mark.asyncio
async def test_profile_002_update_allowed_field(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
    test_db: AsyncSession,
) -> None:
    """TEST-PROFILE-002: User updates allowed profile field -> update succeeds."""
    _, _, token1, _ = seed_users

    resp = await client.patch(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {token1}"},
        json={"full_name": "Mostafa Amiri (Updated)"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["full_name"] == "Mostafa Amiri (Updated)"


@pytest.mark.asyncio
async def test_profile_003_and_security_002_reject_role_modification(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-PROFILE-003 & TEST-SECURITY-002: User attempts to change role -> request rejected."""
    _, _, token1, _ = seed_users

    resp = await client.patch(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {token1}"},
        json={"role": "ADMIN"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_profile_004_reject_team_modification(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-PROFILE-004: User attempts to change team -> request rejected when IDP controlled."""
    _, _, token1, _ = seed_users

    resp = await client.patch(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {token1}"},
        json={"team": "Executive Leadership"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_profile_005_read_permissions(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-PROFILE-005: User reads permissions -> only their own permissions returned."""
    _, _, token1, _ = seed_users

    resp = await client.get(
        "/api/v1/me/permissions",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "ML_ENGINEER"
    assert data["team"] == "AI Platform"
    assert "OCR" in data["projects"]
    assert "Document Intelligence" in data["projects"]
    perms = data["permissions"]
    assert perms["Model"] == "Read / Write"
    assert perms["Dataset"] == "Read / Write"
    assert perms["Training"] == "Execute"
    assert perms["Evaluation"] == "Execute"
    assert perms["Approval"] == "No"
    assert perms["Production"] == "No"


@pytest.mark.asyncio
async def test_session_001_list_sessions(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-SESSION-001: User lists sessions -> only their own sessions returned."""
    _, _, token1, _ = seed_users

    resp = await client.get("/api/v1/me/sessions", headers={"Authorization": f"Bearer {token1}"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["is_current"] is True
    assert "Linux" in data[0]["client_device"] or "Chrome" in data[0]["client_device"]


@pytest.mark.asyncio
async def test_session_002_revoke_another_user_session_rejected(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
    test_db: AsyncSession,
) -> None:
    """TEST-SESSION-002: User revokes another user's session ID -> rejected with 403 Forbidden."""
    _, user2, token1, _ = seed_users

    # Create session owned by user2
    other_session = UserSession(
        id=uuid.uuid4(),
        user_id=user2.id,
        session_token_hash="hash_user2_session",
        client_device="Firefox / Windows",
        is_revoked=False,
    )
    test_db.add(other_session)
    await test_db.commit()

    # user1 attempts to revoke user2's session
    resp = await client.delete(
        f"/api/v1/me/sessions/{other_session.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_token_001_create_token_and_authenticate(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-TOKEN-001: User creates API token -> returned once and subsequently authenticates."""
    user1, _, token1, _ = seed_users

    create_resp = await client.post(
        "/api/v1/me/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "name": "training-pipeline",
            "expires_in_days": 30,
            "scopes": ["CREATE_MODEL", "CREATE_DATASET"],
        },
    )
    assert create_resp.status_code == 201
    created_data = create_resp.json()
    raw_token = created_data["token"]
    assert raw_token.startswith("sov_live_")

    # Subsequently authenticate to /api/v1/me using the newly generated API token
    auth_resp = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {raw_token}"},
    )
    assert auth_resp.status_code == 200
    assert auth_resp.json()["username"] == user1.username


@pytest.mark.asyncio
async def test_token_002_token_list_masks_secret(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-TOKEN-002: User requests token list -> raw token values NOT returned."""
    _, _, token1, _ = seed_users

    # Create token
    await client.post(
        "/api/v1/me/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={"name": "ci-token", "expires_in_days": 15},
    )

    # List tokens
    list_resp = await client.get(
        "/api/v1/me/tokens",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert list_resp.status_code == 200
    tokens = list_resp.json()
    assert len(tokens) >= 1
    for t in tokens:
        assert "token" not in t  # raw secret MUST NOT exist in schema
        assert "token_prefix" in t
        assert t["token_prefix"].endswith("...")


@pytest.mark.asyncio
async def test_token_003_expired_token_rejected(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
    test_db: AsyncSession,
) -> None:
    """TEST-TOKEN-003: Expired token attempts API access -> authentication fails with 401."""
    import hashlib

    user1, _, _, _ = seed_users
    raw_secret = "sov_expired_secret_test_token"
    token_hash = hashlib.sha256(raw_secret.encode()).hexdigest()

    # Expired token in database
    expired_token = ApiToken(
        id=uuid.uuid4(),
        user_id=user1.id,
        name="expired-token",
        token_hash=token_hash,
        token_prefix=raw_secret[:10] + "...",
        expires_at=datetime.now(UTC) - timedelta(days=5),
        is_revoked=False,
    )
    test_db.add(expired_token)
    await test_db.commit()

    resp = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {raw_secret}"},
    )
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_token_004_revoked_token_rejected(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-TOKEN-004: User revokes token -> token can no longer authenticate."""
    _, _, token1, _ = seed_users

    # Create token
    create_resp = await client.post(
        "/api/v1/me/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={"name": "to-revoke", "expires_in_days": 10},
    )
    assert create_resp.status_code == 201
    data = create_resp.json()
    token_id = data["id"]
    raw_token = data["token"]

    # Verify works before revocation
    pre_resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {raw_token}"})
    assert pre_resp.status_code == 200

    # Revoke token
    del_resp = await client.delete(
        f"/api/v1/me/tokens/{token_id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert del_resp.status_code == 204

    # Verify rejected after revocation
    post_resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {raw_token}"})
    assert post_resp.status_code == 401
    assert "revoked" in post_resp.json()["detail"].lower()


@pytest.mark.asyncio
async def test_token_005_prevent_privilege_escalation_in_tokens(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """TEST-TOKEN-005: User attempts privilege escalation -> rejected."""
    _, _, token1, _ = seed_users

    # ML_ENGINEER cannot request DECIDE_APPROVAL or MANAGE_TEAM
    resp = await client.post(
        "/api/v1/me/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "name": "escalation-attempt",
            "expires_in_days": 30,
            "scopes": ["DECIDE_APPROVAL"],
        },
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_audit_001_and_002_audit_events_created(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
    test_db: AsyncSession,
) -> None:
    """TEST-AUDIT-001 & TEST-AUDIT-002: Token created and session revoked emit audit events."""
    user1, _, token1, _ = seed_users

    # 1. Create API token
    t_resp = await client.post(
        "/api/v1/me/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={"name": "audit-test-token", "expires_in_days": 7},
    )
    assert t_resp.status_code == 201

    # Check API_TOKEN_CREATED audit event in DB
    stmt_token = select(AuditEvent).where(
        AuditEvent.user_id == user1.id,
        AuditEvent.action == AuditAction.API_TOKEN_CREATED,
    )
    res_token = await test_db.execute(stmt_token)
    audit_token = res_token.scalar_one_or_none()
    assert audit_token is not None
    # Raw token secret MUST NOT exist in details or anywhere in audit event
    assert "token" not in audit_token.details
    assert "raw" not in audit_token.details

    # 2. Create and revoke session
    session_obj = UserSession(
        id=uuid.uuid4(),
        user_id=user1.id,
        session_token_hash="session_to_revoke_hash",
        client_device="Safari / macOS",
        is_revoked=False,
    )
    test_db.add(session_obj)
    await test_db.commit()

    rev_resp = await client.delete(
        f"/api/v1/me/sessions/{session_obj.id}",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert rev_resp.status_code == 204

    # Check SESSION_REVOKED audit event in DB
    stmt_session = select(AuditEvent).where(
        AuditEvent.user_id == user1.id,
        AuditEvent.action == AuditAction.SESSION_REVOKED,
    )
    res_session = await test_db.execute(stmt_session)
    audit_session = res_session.scalar_one_or_none()
    assert audit_session is not None


@pytest.mark.asyncio
async def test_notifications_get_and_patch(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """Verify operational notification preferences retrieval and toggle."""
    _, _, token1, _ = seed_users

    # GET default preferences
    get_resp = await client.get(
        "/api/v1/me/notifications",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert get_resp.status_code == 200
    pref = get_resp.json()
    assert pref["training_completed"] is True
    assert pref["training_failed"] is True

    # PATCH preferences
    patch_resp = await client.patch(
        "/api/v1/me/notifications",
        headers={"Authorization": f"Bearer {token1}"},
        json={"training_completed": False, "model_rejected": True},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["training_completed"] is False
    assert updated["model_rejected"] is True


@pytest.mark.asyncio
async def test_avatar_upload_validation(
    client: AsyncClient,
    seed_users: tuple[User, User, str, str],
) -> None:
    """Verify avatar upload magic byte validation and size enforcement."""
    _, _, token1, _ = seed_users

    # 1. Valid PNG image upload
    valid_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
    resp = await client.post(
        "/api/v1/me/avatar",
        headers={"Authorization": f"Bearer {token1}"},
        files={"file": ("avatar.png", io.BytesIO(valid_png), "image/png")},
    )
    assert resp.status_code == 200
    assert "data:image/png;base64," in resp.json()["avatar_url"]

    # 2. Executable / invalid header upload rejected
    invalid_file = b"MZ\x90\x00\x03\x00\x00\x00fake_executable"
    resp_bad = await client.post(
        "/api/v1/me/avatar",
        headers={"Authorization": f"Bearer {token1}"},
        files={"file": ("malicious.exe", io.BytesIO(invalid_file), "application/x-msdownload")},
    )
    assert resp_bad.status_code == 400
