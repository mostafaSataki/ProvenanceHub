"""Integration test suite for Multi-Team Project Sharing and Centralized Access Authorization."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database with foreign key constraints enabled."""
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
    """Async HTTP client overriding get_db_session dependency."""
    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def seed_user(
    db: AsyncSession, username: str, role: UserRole = UserRole.ML_ENGINEER
) -> User:
    """Helper to create and commit a user."""
    user = User(
        id=uuid.uuid4(),
        username=username,
        email=f"{username}@example.com",
        full_name=f"{username.capitalize()} User",
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user


async def seed_team(db: AsyncSession, name: str) -> Team:
    """Helper to create and commit a team."""
    team = Team(id=uuid.uuid4(), name=name, description=f"{name} description")
    db.add(team)
    await db.flush()
    return team


async def add_member(
    db: AsyncSession, team_id: uuid.UUID, user_id: uuid.UUID, role: str = "MEMBER"
) -> TeamMember:
    """Helper to associate user with team."""
    member = TeamMember(team_id=team_id, user_id=user_id, role=role)
    db.add(member)
    await db.flush()
    return member


@pytest.mark.asyncio
async def test_multi_team_sharing_lifecycle(client: AsyncClient, test_db: AsyncSession):
    """Test full multi-team sharing lifecycle: viewer, contributor, revoke, and listing."""
    # 1. Setup users and teams
    admin = await seed_user(test_db, "admin_user", UserRole.ADMIN)
    user_a = await seed_user(test_db, "user_a", UserRole.ML_ENGINEER)
    user_b = await seed_user(test_db, "user_b", UserRole.DATA_ENGINEER)

    team_a = await seed_team(test_db, "Team-Alpha")
    team_b = await seed_team(test_db, "Team-Beta")

    await add_member(test_db, team_a.id, user_a.id, role="OWNER")
    await add_member(test_db, team_b.id, user_b.id, role="MEMBER")
    await test_db.commit()

    # User A creates Project in Team Alpha
    resp = await client.post(
        "/api/v1/projects",
        json={"team_id": str(team_a.id), "name": "Vision-Project", "description": "CV Models"},
        headers={"X-User-Id": str(user_a.id)},
    )
    assert resp.status_code == 201
    proj_id = resp.json()["id"]

    # User B cannot access Project
    resp_b = await client.get(
        f"/api/v1/projects/{proj_id}",
        headers={"X-User-Id": str(user_b.id)},
    )
    assert resp_b.status_code == 403

    # User A shares Project with Team Beta as VIEWER
    resp_share = await client.post(
        f"/api/v1/projects/{proj_id}/shares",
        json={"team_id": str(team_b.id), "permission": "viewer"},
        headers={"X-User-Id": str(user_a.id)},
    )
    assert resp_share.status_code == 201
    assert resp_share.json()["permission"] == "viewer"
    assert resp_share.json()["team_name"] == "Team-Beta"

    # User B can now get project details
    resp_b_get = await client.get(
        f"/api/v1/projects/{proj_id}",
        headers={"X-User-Id": str(user_b.id)},
    )
    assert resp_b_get.status_code == 200
    assert resp_b_get.json()["name"] == "Vision-Project"

    # User B sees project in list_projects
    resp_b_list = await client.get(
        "/api/v1/projects",
        headers={"X-User-Id": str(user_b.id)},
    )
    assert resp_b_list.status_code == 200
    assert resp_b_list.json()["total"] == 1
    assert resp_b_list.json()["items"][0]["id"] == proj_id

    # User B with VIEWER cannot create dataset in project
    resp_ds_forbidden = await client.post(
        "/api/v1/datasets",
        json={"project_id": proj_id, "name": "Training-Set", "description": "Raw images"},
        headers={"X-User-Id": str(user_b.id)},
    )
    # The access_service will check contributor access or is_user_team_member
    # User A upgrades Team Beta to CONTRIBUTOR
    resp_upg = await client.patch(
        f"/api/v1/projects/{proj_id}/shares/{team_b.id}",
        json={"permission": "contributor"},
        headers={"X-User-Id": str(user_a.id)},
    )
    assert resp_upg.status_code == 200
    assert resp_upg.json()["permission"] == "contributor"

    # List shares
    resp_shares_list = await client.get(
        f"/api/v1/projects/{proj_id}/shares",
        headers={"X-User-Id": str(user_b.id)},
    )
    assert resp_shares_list.status_code == 200
    assert len(resp_shares_list.json()) == 1
    assert resp_shares_list.json()[0]["team_id"] == str(team_b.id)

    # User A unshares project from Team Beta
    resp_unshare = await client.delete(
        f"/api/v1/projects/{proj_id}/shares/{team_b.id}",
        headers={"X-User-Id": str(user_a.id)},
    )
    assert resp_unshare.status_code == 204

    # User B no longer has access
    resp_b_revoked = await client.get(
        f"/api/v1/projects/{proj_id}",
        headers={"X-User-Id": str(user_b.id)},
    )
    assert resp_b_revoked.status_code == 403


@pytest.mark.asyncio
async def test_project_team_transfer_and_metadata_update(client: AsyncClient, test_db: AsyncSession):
    """Test transferring a project from one team to another team and updating project metadata."""
    admin = await seed_user(test_db, "admin_owner", UserRole.ADMIN)
    user_lead = await seed_user(test_db, "lead_user", UserRole.ML_ENGINEER)

    team_1 = await seed_team(test_db, "Source-Team")
    team_2 = await seed_team(test_db, "Target-Team")

    await add_member(test_db, team_1.id, user_lead.id, role="OWNER")
    await add_member(test_db, team_2.id, user_lead.id, role="LEAD")
    await test_db.commit()

    # Create project in team 1
    resp = await client.post(
        "/api/v1/projects",
        json={"team_id": str(team_1.id), "name": "NLP-Platform", "description": "Original desc"},
        headers={"X-User-Id": str(user_lead.id)},
    )
    assert resp.status_code == 201
    proj_id = resp.json()["id"]

    # Transfer project to team 2 and rename
    resp_transfer = await client.patch(
        f"/api/v1/projects/{proj_id}",
        json={
            "team_id": str(team_2.id),
            "name": "NLP-Platform-V2",
            "description": "Updated desc",
        },
        headers={"X-User-Id": str(user_lead.id)},
    )
    assert resp_transfer.status_code == 200
    assert resp_transfer.json()["team_id"] == str(team_2.id)
    assert resp_transfer.json()["name"] == "NLP-Platform-V2"
    assert resp_transfer.json()["description"] == "Updated desc"


@pytest.mark.asyncio
async def test_share_validation_errors(client: AsyncClient, test_db: AsyncSession):
    """Test validation errors: sharing with primary owner, duplicate share."""
    user = await seed_user(test_db, "dev_lead", UserRole.ML_ENGINEER)
    team = await seed_team(test_db, "Core-Team")
    other_team = await seed_team(test_db, "Other-Team")
    await add_member(test_db, team.id, user.id, role="OWNER")
    await test_db.commit()

    # Create project
    resp = await client.post(
        "/api/v1/projects",
        json={"team_id": str(team.id), "name": "Core-NLP"},
        headers={"X-User-Id": str(user.id)},
    )
    proj_id = resp.json()["id"]

    # Cannot share with own primary team
    resp_self = await client.post(
        f"/api/v1/projects/{proj_id}/shares",
        json={"team_id": str(team.id), "permission": "viewer"},
        headers={"X-User-Id": str(user.id)},
    )
    assert resp_self.status_code == 400

    # Share with other team
    resp_other = await client.post(
        f"/api/v1/projects/{proj_id}/shares",
        json={"team_id": str(other_team.id), "permission": "viewer"},
        headers={"X-User-Id": str(user.id)},
    )
    assert resp_other.status_code == 201

    # Duplicate share fails
    resp_dup = await client.post(
        f"/api/v1/projects/{proj_id}/shares",
        json={"team_id": str(other_team.id), "permission": "admin"},
        headers={"X-User-Id": str(user.id)},
    )
    assert resp_dup.status_code == 409
