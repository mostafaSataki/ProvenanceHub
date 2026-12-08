"""API and Integration tests for administrative User management and RBAC security."""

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
from services.platform_api.src.models.user import User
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
        username="admin_mostafa",
        email="admin@sovereign.ai",
        full_name="Mostafa Admin",
        role=UserRole.ADMIN,
        is_active=True,
        status="ACTIVE",
        password_hash=AuthService.hash_password("admin_pass_1234"),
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
        username="regular_engineer",
        email="regular@sovereign.ai",
        full_name="Regular Engineer",
        role=UserRole.ML_ENGINEER,
        is_active=True,
        status="ACTIVE",
        password_hash=AuthService.hash_password("ml_pass_1234"),
    )
    test_db.add(user)
    await test_db.commit()
    await test_db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_admin_list_users(client: AsyncClient, admin_user: User, regular_user: User) -> None:
    """Verify administrator can retrieve paginated list of users."""
    response = await client.get(
        "/api/v1/users",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    usernames = [u["username"] for u in data["items"]]
    assert admin_user.username in usernames
    assert regular_user.username in usernames


@pytest.mark.asyncio
async def test_admin_list_users_search_and_filter(
    client: AsyncClient, admin_user: User, regular_user: User
) -> None:
    """Verify search and role filtering work correctly."""
    # Search by username
    search_resp = await client.get(
        f"/api/v1/users?search={regular_user.username}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert search_resp.status_code == 200
    search_data = search_resp.json()
    assert len(search_data["items"]) == 1
    assert search_data["items"][0]["username"] == regular_user.username

    # Filter by role
    role_resp = await client.get(
        "/api/v1/users?role=ADMIN",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert role_resp.status_code == 200
    role_data = role_resp.json()
    assert all(u["role"] == "ADMIN" for u in role_data["items"])


@pytest.mark.asyncio
async def test_non_admin_forbidden(client: AsyncClient, regular_user: User) -> None:
    """Verify non-admin user receives 403 Forbidden when accessing users API."""
    response = await client.get(
        "/api/v1/users",
        headers={"X-User-ID": str(regular_user.id)},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_create_user(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator can create a new user with custom role."""
    payload = {
        "username": "sara_data_eng",
        "email": "sara.de@sovereign.ai",
        "full_name": "Sara Data Engineer",
        "password": "SecurePassword123!",
        "role": "DATA_ENGINEER",
        "status": "ACTIVE",
        "is_active": True,
    }
    response = await client.post(
        "/api/v1/users",
        headers={"X-User-ID": str(admin_user.id)},
        json=payload,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == "sara_data_eng"
    assert data["email"] == "sara.de@sovereign.ai"
    assert data["role"] == "DATA_ENGINEER"
    assert data["status"] == "ACTIVE"


@pytest.mark.asyncio
async def test_admin_create_user_conflict(
    client: AsyncClient, admin_user: User, regular_user: User
) -> None:
    """Verify duplicate username or email produces 409 Conflict."""
    payload = {
        "username": regular_user.username,
        "email": "unique.email@sovereign.ai",
        "full_name": "Conflict User",
        "password": "Password123!",
        "role": "ML_ENGINEER",
    }
    response = await client.post(
        "/api/v1/users",
        headers={"X-User-ID": str(admin_user.id)},
        json=payload,
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_admin_get_user_by_id(
    client: AsyncClient, admin_user: User, regular_user: User
) -> None:
    """Verify retrieving specific user details and 404 handling."""
    response = await client.get(
        f"/api/v1/users/{regular_user.id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert response.status_code == 200
    assert response.json()["id"] == str(regular_user.id)

    non_existent = uuid.uuid4()
    not_found = await client.get(
        f"/api/v1/users/{non_existent}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert not_found.status_code == 404


@pytest.mark.asyncio
async def test_admin_update_user(
    client: AsyncClient, admin_user: User, regular_user: User
) -> None:
    """Verify administrator can update role and status of a user."""
    update_payload = {
        "role": "PLATFORM_ENGINEER",
        "status": "SUSPENDED",
        "is_active": False,
        "full_name": "Updated Engineer",
    }
    response = await client.patch(
        f"/api/v1/users/{regular_user.id}",
        headers={"X-User-ID": str(admin_user.id)},
        json=update_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "PLATFORM_ENGINEER"
    assert data["status"] == "SUSPENDED"
    assert data["is_active"] is False
    assert data["full_name"] == "Updated Engineer"


@pytest.mark.asyncio
async def test_admin_cannot_self_deactivate(client: AsyncClient, admin_user: User) -> None:
    """Verify administrator cannot deactivate or suspend their own account."""
    response = await client.patch(
        f"/api/v1/users/{admin_user.id}",
        headers={"X-User-ID": str(admin_user.id)},
        json={"is_active": False},
    )
    assert response.status_code == 409

    delete_resp = await client.delete(
        f"/api/v1/users/{admin_user.id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert delete_resp.status_code == 409


@pytest.mark.asyncio
async def test_admin_delete_user(
    client: AsyncClient, admin_user: User, regular_user: User
) -> None:
    """Verify administrator can deactivate another user."""
    response = await client.delete(
        f"/api/v1/users/{regular_user.id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is False
    assert data["status"] == "SUSPENDED"
