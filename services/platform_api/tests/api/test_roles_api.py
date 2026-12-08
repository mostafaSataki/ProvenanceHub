"""API and Integration tests for Dynamic Roles, Custom Roles, and Permission Matrix Management."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.security.rbac import Action, check_role_permission
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database fixture with enforced foreign keys."""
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
    """HTTP client with database session override."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def admin_user(test_db: AsyncSession) -> User:
    """Create platform administrator user fixture."""
    admin = User(
        id=uuid.uuid4(),
        username="role_admin",
        email="role_admin@sovereign.ai",
        full_name="Role Administrator",
        role=UserRole.ADMIN,
        is_active=True,
        status="ACTIVE",
        password_hash=AuthService.hash_password("admin_secret_pwd"),
    )
    test_db.add(admin)
    await test_db.commit()
    await test_db.refresh(admin)
    return admin


@pytest_asyncio.fixture
async def regular_user(test_db: AsyncSession) -> User:
    """Create standard non-admin user fixture."""
    user = User(
        id=uuid.uuid4(),
        username="role_engineer",
        email="role_eng@sovereign.ai",
        full_name="Role Engineer",
        role=UserRole.ML_ENGINEER,
        is_active=True,
        status="ACTIVE",
        password_hash=AuthService.hash_password("ml_secret_pwd"),
    )
    test_db.add(user)
    await test_db.commit()
    await test_db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_admin_list_roles(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator can retrieve all roles with permission sets."""
    response = await client.get(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert response.status_code == 200
    roles = response.json()
    assert len(roles) >= 8  # Default 8 system roles
    role_names = [r["name"] for r in roles]
    assert "ADMIN" in role_names
    assert "ML_ENGINEER" in role_names
    assert "VIEWER" in role_names

    # Check ADMIN permissions include all actions
    admin_role = next(r for r in roles if r["name"] == "ADMIN")
    assert len(admin_role["permissions"]) == len(Action)


@pytest.mark.asyncio
async def test_admin_list_permissions(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator can retrieve the 12 platform action descriptors."""
    response = await client.get(
        "/api/v1/roles/permissions",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert response.status_code == 200
    descriptors = response.json()
    assert len(descriptors) == len(Action)
    actions = [d["action"] for d in descriptors]
    assert Action.CREATE_MODEL.value in actions
    assert Action.CREATE_RUN.value in actions
    assert Action.PROMOTE_MODEL.value in actions


@pytest.mark.asyncio
async def test_non_admin_roles_forbidden(client: AsyncClient, regular_user: User) -> None:
    """Verify non-admin user cannot access role configuration endpoints."""
    response = await client.get(
        "/api/v1/roles",
        headers={"X-User-ID": str(regular_user.id)},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_create_custom_role(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator can create a new custom role with custom permissions."""
    payload = {
        "name": "AI_RESEARCHER",
        "display_name": "AI Researcher",
        "description": "Exploratory foundation model researcher",
        "permissions": ["CREATE_MODEL", "CREATE_RUN", "CREATE_EVALUATION"],
    }
    response = await client.post(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
        json=payload,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "AI_RESEARCHER"
    assert data["display_name"] == "AI Researcher"
    assert data["is_system"] is False
    assert set(data["permissions"]) == {"CREATE_MODEL", "CREATE_RUN", "CREATE_EVALUATION"}


@pytest.mark.asyncio
async def test_admin_create_custom_role_conflict(client: AsyncClient, admin_user: User) -> None:
    """Verify duplicate role name produces 409 Conflict."""
    payload = {
        "name": "ADMIN",
        "display_name": "Duplicate Admin",
        "permissions": [],
    }
    response = await client.post(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
        json=payload,
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_admin_update_role_permissions(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator can update and customize role permissions."""
    # First create a custom role
    create_resp = await client.post(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
        json={
            "name": "DATA_STEWARD",
            "display_name": "Data Steward",
            "permissions": ["CREATE_DATASET"],
        },
    )
    assert create_resp.status_code == 201
    role_id = create_resp.json()["id"]

    # Update role permissions to add CREATE_DATASET_VERSION
    update_resp = await client.put(
        f"/api/v1/roles/{role_id}",
        headers={"X-User-ID": str(admin_user.id)},
        json={
            "display_name": "Chief Data Steward",
            "permissions": ["CREATE_DATASET", "CREATE_DATASET_VERSION", "CREATE_PROJECT"],
        },
    )
    assert update_resp.status_code == 200
    updated_data = update_resp.json()
    assert updated_data["display_name"] == "Chief Data Steward"
    assert set(updated_data["permissions"]) == {
        "CREATE_DATASET",
        "CREATE_DATASET_VERSION",
        "CREATE_PROJECT",
    }


@pytest.mark.asyncio
async def test_admin_delete_custom_role(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator can delete a custom role without assigned users."""
    create_resp = await client.post(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
        json={
            "name": "TEMP_TEST_ROLE",
            "display_name": "Temporary Role",
            "permissions": ["CREATE_RUN"],
        },
    )
    role_id = create_resp.json()["id"]

    delete_resp = await client.delete(
        f"/api/v1/roles/{role_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert delete_resp.status_code == 200


@pytest.mark.asyncio
async def test_admin_cannot_delete_system_role(client: AsyncClient, admin_user: User) -> None:
    """Verify deleting system protected roles is prohibited (409 Conflict)."""
    roles_resp = await client.get(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
    )
    ml_role = next(r for r in roles_resp.json() if r["name"] == "ML_ENGINEER")

    delete_resp = await client.delete(
        f"/api/v1/roles/{ml_role['id']}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert delete_resp.status_code == 409


@pytest.mark.asyncio
async def test_dynamic_permission_enforcement(
    client: AsyncClient, admin_user: User, regular_user: User
) -> None:
    """Verify that dynamic custom role permissions are enforced in authorization checks."""
    # Create AI_RESEARCHER role with only CREATE_MODEL and CREATE_RUN
    await client.post(
        "/api/v1/roles",
        headers={"X-User-ID": str(admin_user.id)},
        json={
            "name": "AI_RESEARCHER",
            "display_name": "AI Researcher",
            "permissions": ["CREATE_MODEL", "CREATE_RUN"],
        },
    )

    # Assign regular user the AI_RESEARCHER role
    regular_user.role = "AI_RESEARCHER"  # type: ignore[assignment]

    # Verify granted actions permit execution
    assert check_role_permission(regular_user.role, Action.CREATE_MODEL) is True
    assert check_role_permission(regular_user.role, Action.CREATE_RUN) is True

    # Verify ungranted action is denied
    assert check_role_permission(regular_user.role, Action.MANAGE_TEAM) is False
    assert check_role_permission(regular_user.role, Action.DECIDE_APPROVAL) is False
