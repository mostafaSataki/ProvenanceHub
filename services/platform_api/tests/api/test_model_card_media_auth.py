"""Comprehensive tests for strict authentication and authorization boundaries (MCM-020)."""

import hashlib
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.exceptions import EntityNotFoundError, ForbiddenError
from services.platform_api.src.main import app
from services.platform_api.src.models import (
    ApiToken,
    Base,
    Model,
    Project,
    ProjectPermission,
    ProjectShare,
    Team,
    TeamMember,
    User,
    UserRole,
)
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.model_card_access_service import ModelCardAccessService


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database session with enforced foreign keys."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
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
    """HTTP client with overridden database session."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_fixture(test_db: AsyncSession) -> dict:
    """Seed comprehensive hierarchy for authorization testing."""
    auth = AuthService(test_db)

    # 1. Users
    admin = User(username="admin_user", email="admin@test.local", full_name="Admin", role=UserRole.ADMIN)
    auditor = User(username="auditor_user", email="auditor@test.local", full_name="Auditor", role=UserRole.AUDITOR)
    ml_eng = User(username="ml_eng", email="ml@test.local", full_name="ML Eng", role=UserRole.ML_ENGINEER)
    plat_eng = User(username="plat_eng", email="plat@test.local", full_name="Plat Eng", role=UserRole.PLATFORM_ENGINEER)
    shared_viewer_user = User(username="shared_viewer", email="sv@test.local", full_name="Shared Viewer", role=UserRole.ML_ENGINEER)
    shared_contrib_user = User(username="shared_contrib", email="sc@test.local", full_name="Shared Contrib", role=UserRole.ML_ENGINEER)
    outside_user = User(username="outsider", email="out@test.local", full_name="Outsider", role=UserRole.ML_ENGINEER)
    inactive_user = User(username="inactive", email="inact@test.local", full_name="Inactive", role=UserRole.ML_ENGINEER, is_active=False)

    test_db.add_all([admin, auditor, ml_eng, plat_eng, shared_viewer_user, shared_contrib_user, outside_user, inactive_user])
    await test_db.flush()

    # 2. Teams
    primary_team = Team(name="Primary ML Team", description="Owner team")
    viewer_team = Team(name="Viewer Collab Team", description="Viewer team")
    contrib_team = Team(name="Contrib Collab Team", description="Contributor team")
    outside_team = Team(name="Outside Team", description="Unrelated team")

    test_db.add_all([primary_team, viewer_team, contrib_team, outside_team])
    await test_db.flush()

    # 3. Memberships
    test_db.add_all([
        TeamMember(team_id=primary_team.id, user_id=ml_eng.id, role="MEMBER"),
        TeamMember(team_id=primary_team.id, user_id=plat_eng.id, role="MEMBER"),
        TeamMember(team_id=viewer_team.id, user_id=shared_viewer_user.id, role="MEMBER"),
        TeamMember(team_id=contrib_team.id, user_id=shared_contrib_user.id, role="MEMBER"),
        TeamMember(team_id=outside_team.id, user_id=outside_user.id, role="MEMBER"),
    ])
    await test_db.flush()

    # 4. Project & Shares
    project = Project(name="Sovereign LLM", team_id=primary_team.id, created_by=ml_eng.id)
    test_db.add(project)
    await test_db.flush()

    share_viewer = ProjectShare(project_id=project.id, team_id=viewer_team.id, permission=ProjectPermission.VIEWER, granted_by=ml_eng.id)
    share_contrib = ProjectShare(project_id=project.id, team_id=contrib_team.id, permission=ProjectPermission.CONTRIBUTOR, granted_by=ml_eng.id)
    test_db.add_all([share_viewer, share_contrib])
    await test_db.flush()

    # 5. Model
    model = Model(name="persian-llama", project_id=project.id, owner_id=ml_eng.id, framework="PyTorch", architecture_family="LLaMA", model_card="# Persian LLaMA")
    test_db.add(model)
    await test_db.flush()

    # 6. Tokens
    tokens = {
        "admin": auth.create_token_for_user(admin),
        "auditor": auth.create_token_for_user(auditor),
        "ml_eng": auth.create_token_for_user(ml_eng),
        "plat_eng": auth.create_token_for_user(plat_eng),
        "shared_viewer": auth.create_token_for_user(shared_viewer_user),
        "shared_contrib": auth.create_token_for_user(shared_contrib_user),
        "outsider": auth.create_token_for_user(outside_user),
        "inactive": auth.create_token_for_user(inactive_user),
    }

    # 7. Personal API Token (active, expired, revoked)
    raw_api_token = "sov_active_test_token_12345"
    token_hash = hashlib.sha256(raw_api_token.encode()).hexdigest()
    api_token_record = ApiToken(
        user_id=ml_eng.id,
        name="Test API Token",
        token_hash=token_hash,
        token_prefix="sov_",
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )

    raw_expired_token = "sov_expired_test_token_12345"
    exp_hash = hashlib.sha256(raw_expired_token.encode()).hexdigest()
    expired_token_record = ApiToken(
        user_id=ml_eng.id,
        name="Expired Token",
        token_hash=exp_hash,
        token_prefix="sov_",
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )

    raw_revoked_token = "sov_revoked_test_token_12345"
    rev_hash = hashlib.sha256(raw_revoked_token.encode()).hexdigest()
    revoked_token_record = ApiToken(
        user_id=ml_eng.id,
        name="Revoked Token",
        token_hash=rev_hash,
        token_prefix="sov_",
        expires_at=datetime.now(UTC) + timedelta(days=7),
        is_revoked=True,
    )
    test_db.add_all([api_token_record, expired_token_record, revoked_token_record])
    await test_db.commit()

    return {
        "model": model,
        "users": {
            "admin": admin,
            "auditor": auditor,
            "ml_eng": ml_eng,
            "plat_eng": plat_eng,
            "shared_viewer": shared_viewer_user,
            "shared_contrib": shared_contrib_user,
            "outsider": outside_user,
            "inactive": inactive_user,
        },
        "tokens": tokens,
        "api_tokens": {
            "active": raw_api_token,
            "expired": raw_expired_token,
            "revoked": raw_revoked_token,
        },
    }


@pytest.mark.asyncio
async def test_strict_auth_rejections(client: AsyncClient, auth_fixture: dict):
    """Verify that requests missing Bearer tokens or using fallbacks are rejected with 401."""
    model = auth_fixture["model"]
    admin = auth_fixture["users"]["admin"]
    url = f"/api/v1/models/{model.id}/card-images/nonexistent.png"

    # 1. No Authorization header at all (dev fallback MUST be rejected)
    res = await client.get(url)
    assert res.status_code == 401

    # 2. X-User-ID header attempt (MUST be rejected)
    res = await client.get(url, headers={"X-User-ID": str(admin.id)})
    assert res.status_code == 401

    # 3. Raw UUID as Authorization header (MUST be rejected)
    res = await client.get(url, headers={"Authorization": str(admin.id)})
    assert res.status_code == 401

    # 4. Bearer with raw UUID (MUST be rejected)
    res = await client.get(url, headers={"Authorization": f"Bearer {admin.id}"})
    assert res.status_code == 401

    # 5. Malformed Bearer token
    res = await client.get(url, headers={"Authorization": "Bearer not.a.valid.jwt"})
    assert res.status_code == 401

    # 6. Inactive user token
    res = await client.get(url, headers={"Authorization": f"Bearer {auth_fixture['tokens']['inactive']}"})
    assert res.status_code == 401

    # 7. Expired API token
    res = await client.get(url, headers={"Authorization": f"Bearer {auth_fixture['api_tokens']['expired']}"})
    assert res.status_code == 401

    # 8. Revoked API token
    res = await client.get(url, headers={"Authorization": f"Bearer {auth_fixture['api_tokens']['revoked']}"})
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_authorization_matrix_for_model_card_access(test_db: AsyncSession, auth_fixture: dict):
    """Verify ModelCardAccessService accurately authorizes roles and project permissions."""
    access_service = ModelCardAccessService(test_db)
    model = auth_fixture["model"]
    users = auth_fixture["users"]

    # 1. ADMIN: can view, can edit
    await access_service.require_view_access(model.id, users["admin"])
    await access_service.require_edit_access(model.id, users["admin"])
    caps_admin = await access_service.compute_capabilities(model, users["admin"])
    assert caps_admin == {"can_view": True, "can_upload": True, "can_delete": True, "can_edit_card": True}

    # 2. AUDITOR: can view, cannot edit (Forbidden)
    await access_service.require_view_access(model.id, users["auditor"])
    with pytest.raises(ForbiddenError) as exc:
        await access_service.require_edit_access(model.id, users["auditor"])
    assert "read-only" in str(exc.value).lower()
    caps_auditor = await access_service.compute_capabilities(model, users["auditor"])
    assert caps_auditor["can_view"] is True
    assert caps_auditor["can_upload"] is False
    assert caps_auditor["can_edit_card"] is False

    # 3. Primary Team ML_ENGINEER: can view, can edit
    await access_service.require_view_access(model.id, users["ml_eng"])
    await access_service.require_edit_access(model.id, users["ml_eng"])
    caps_ml = await access_service.compute_capabilities(model, users["ml_eng"])
    assert caps_ml["can_upload"] is True
    assert caps_ml["can_edit_card"] is True

    # 4. Primary Team PLATFORM_ENGINEER: can view, cannot edit card
    await access_service.require_view_access(model.id, users["plat_eng"])
    with pytest.raises(ForbiddenError):
        await access_service.require_edit_access(model.id, users["plat_eng"])
    caps_plat = await access_service.compute_capabilities(model, users["plat_eng"])
    assert caps_plat["can_view"] is True
    assert caps_plat["can_upload"] is False

    # 5. Shared VIEWER: can view, cannot edit
    await access_service.require_view_access(model.id, users["shared_viewer"])
    with pytest.raises(ForbiddenError):
        await access_service.require_edit_access(model.id, users["shared_viewer"])
    caps_viewer = await access_service.compute_capabilities(model, users["shared_viewer"])
    assert caps_viewer["can_view"] is True
    assert caps_viewer["can_upload"] is False

    # 6. Shared CONTRIBUTOR (with ML_ENGINEER role): can view, can edit
    await access_service.require_view_access(model.id, users["shared_contrib"])
    await access_service.require_edit_access(model.id, users["shared_contrib"])
    caps_contrib = await access_service.compute_capabilities(model, users["shared_contrib"])
    assert caps_contrib["can_upload"] is True
    assert caps_contrib["can_edit_card"] is True

    # 7. OUTSIDE USER: cannot view (404), cannot edit (404)
    with pytest.raises(EntityNotFoundError) as exc_view:
        await access_service.require_view_access(model.id, users["outsider"])
    assert "not exist" in str(exc_view.value).lower()

    caps_out = await access_service.compute_capabilities(model, users["outsider"])
    assert caps_out["can_view"] is False
    assert caps_out["can_upload"] is False


@pytest.mark.asyncio
async def test_storage_browser_blocks_model_media_namespaces(client: AsyncClient, auth_fixture: dict):
    """Verify that generic storage routes prevent access to model card media artifacts."""
    auth_header = {"Authorization": f"Bearer {auth_fixture['tokens']['admin']}"}

    # 1. Direct listing of model-card-media prefix -> 403 Forbidden
    res1 = await client.get(
        "/api/v1/storage/objects",
        params={"bucket": "platform-artifacts", "prefix": "model-card-media/"},
        headers=auth_header,
    )
    assert res1.status_code == 403
    assert "restricted" in res1.json()["detail"].lower()

    # 2. Direct listing of legacy card-images prefix -> 403 Forbidden
    res2 = await client.get(
        "/api/v1/storage/objects",
        params={"bucket": "platform-artifacts", "prefix": "models/1234/card-images/"},
        headers=auth_header,
    )
    assert res2.status_code == 403
    assert "restricted" in res2.json()["detail"].lower()

    # 3. Direct metadata request for a model-card-media object -> 403 Forbidden
    res3 = await client.get(
        "/api/v1/storage/objects/metadata",
        params={"bucket": "platform-artifacts", "key": "model-card-media/test/original.png"},
        headers=auth_header,
    )
    assert res3.status_code == 403
    assert "restricted" in res3.json()["detail"].lower()
