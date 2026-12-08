"""Integration and unit tests for lakeFS service and DatasetVersion lakefs-commit endpoint."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.api.deps import (
    get_db_session,
    get_lakefs_service,
)
from services.platform_api.src.core.exceptions import EntityNotFoundError, StorageError
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.lakefs_service import LakeFSService

VALID_COMMIT_ID = "abc123def456789012345678901234567890abcd"
VALID_COMMIT_RESPONSE = {
    "id": VALID_COMMIT_ID,
    "committer": "data_engineer",
    "message": "Add persian corpus v1",
    "creation_date": 1700000000,
    "metadata": {"source": "upload"},
    "parents": ["0" * 40],
}

VALID_BRANCH_RESPONSE = {
    "commit_id": VALID_COMMIT_ID,
    "id": "main",
}


# ==============================================================================
# Database Fixtures
# ==============================================================================


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite test database with foreign key support."""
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
async def seed_data(test_db: AsyncSession) -> dict[str, Any]:
    """Seed users, teams, projects, and a dataset for lakeFS integration tests."""
    team_a = Team(name="Data Lab", description="Data engineering group")
    team_b = Team(name="Robotics Lab", description="Robotics group")
    test_db.add_all([team_a, team_b])
    await test_db.flush()

    admin = User(
        username="admin_user",
        email="admin@platform.internal",
        full_name="Platform Admin",
        role=UserRole.ADMIN,
    )
    engineer = User(
        username="data_engineer",
        email="eng@platform.internal",
        full_name="Data Engineer",
        role=UserRole.DATA_ENGINEER,
    )
    outsider = User(
        username="outsider_user",
        email="outsider@platform.internal",
        full_name="Outsider User",
        role=UserRole.ML_ENGINEER,
    )
    test_db.add_all([admin, engineer, outsider])
    await test_db.flush()

    mem_a = TeamMember(team_id=team_a.id, user_id=engineer.id, role="MEMBER")
    mem_b = TeamMember(team_id=team_b.id, user_id=outsider.id, role="MEMBER")
    test_db.add_all([mem_a, mem_b])
    await test_db.flush()

    project = Project(
        team_id=team_a.id,
        name="persian-nlp-data",
        description="Persian NLP datasets",
        created_by=engineer.id,
    )
    test_db.add(project)
    await test_db.flush()

    dataset = Dataset(
        project_id=project.id,
        name="persian-corpus",
        format="parquet",
        created_by=engineer.id,
    )
    test_db.add(dataset)
    await test_db.commit()

    return {
        "admin": admin,
        "engineer": engineer,
        "outsider": outsider,
        "project": project,
        "dataset": dataset,
    }


# ==============================================================================
# Mock lakeFS Handler
# ==============================================================================


class MockLakeFSHandler:
    """In-memory mock for lakeFS REST API v1."""

    def __init__(self) -> None:
        self.commits: dict[str, dict[str, Any]] = {
            VALID_COMMIT_ID: VALID_COMMIT_RESPONSE,
        }
        self.branches: dict[str, dict[str, Any]] = {
            "main": VALID_BRANCH_RESPONSE,
        }
        self.fail_mode: str | None = None
        self.request_log: list[dict[str, Any]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.request_log.append({"method": str(request.method), "path": path})

        if self.fail_mode == "500":
            return httpx.Response(500, json={"message": "Internal lakeFS Error"})
        if self.fail_mode == "network_error":
            raise httpx.ConnectError("Connection refused to lakeFS server")
        if self.fail_mode == "401":
            return httpx.Response(401, json={"message": "Unauthorized"})
        if self.fail_mode == "403":
            return httpx.Response(403, json={"message": "Forbidden"})

        # Route: GET /api/v1/repositories/{repo}/commits/{commit_id}
        if "/commits/" in path and request.method == "GET":
            commit_id = path.split("/commits/")[-1]
            if commit_id in self.commits:
                return httpx.Response(200, json=self.commits[commit_id])
            return httpx.Response(404, json={"message": f"commit {commit_id} not found"})

        # Route: GET /api/v1/repositories/{repo}/branches/{branch}
        if "/branches/" in path and request.method == "GET":
            branch = path.split("/branches/")[-1]
            if branch in self.branches:
                return httpx.Response(200, json=self.branches[branch])
            return httpx.Response(404, json={"message": f"branch {branch} not found"})

        return httpx.Response(404, json={"message": f"Path not found: {path}"})


@pytest_asyncio.fixture
def mock_lakefs() -> MockLakeFSHandler:
    return MockLakeFSHandler()


@pytest_asyncio.fixture
def lakefs_service(mock_lakefs: MockLakeFSHandler) -> LakeFSService:
    transport = httpx.MockTransport(mock_lakefs.handle_request)
    client = httpx.AsyncClient(transport=transport, base_url="http://mock-lakefs:8005")
    return LakeFSService(
        endpoint_url="http://mock-lakefs:8005",
        access_key_id="test_key",
        secret_access_key="test_secret",
        http_client=client,
    )


@pytest_asyncio.fixture
async def client(
    test_db: AsyncSession, lakefs_service: LakeFSService
) -> AsyncGenerator[AsyncClient, None]:
    """Test client with test DB and mock lakeFS service."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    def override_lakefs() -> LakeFSService:
        return lakefs_service

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_lakefs_service] = override_lakefs

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

    app.dependency_overrides.clear()


# ==============================================================================
# LakeFSService Unit Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_lakefs_get_commit_success(
    lakefs_service: LakeFSService, mock_lakefs: MockLakeFSHandler
):
    """Successfully retrieve commit details from lakeFS."""
    result = await lakefs_service.get_commit("my-repo", VALID_COMMIT_ID)
    assert result["id"] == VALID_COMMIT_ID
    assert result["committer"] == "data_engineer"
    assert len(mock_lakefs.request_log) == 1
    assert "/commits/" in mock_lakefs.request_log[0]["path"]


@pytest.mark.asyncio
async def test_lakefs_get_commit_not_found(
    lakefs_service: LakeFSService,
):
    """404 commit raises EntityNotFoundError."""
    with pytest.raises(EntityNotFoundError) as exc_info:
        await lakefs_service.get_commit("my-repo", "nonexistent_commit_id")
    assert "not found" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_lakefs_get_branch_success(
    lakefs_service: LakeFSService,
):
    """Successfully retrieve branch details."""
    result = await lakefs_service.get_branch("my-repo", "main")
    assert result["commit_id"] == VALID_COMMIT_ID


@pytest.mark.asyncio
async def test_lakefs_get_branch_not_found(
    lakefs_service: LakeFSService,
):
    """404 branch raises EntityNotFoundError."""
    with pytest.raises(EntityNotFoundError) as exc_info:
        await lakefs_service.get_branch("my-repo", "nonexistent-branch")
    assert "not found" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_lakefs_validate_commit_immutability(
    lakefs_service: LakeFSService,
):
    """validate_commit_immutability returns commit metadata for existing commit."""
    result = await lakefs_service.validate_commit_immutability("my-repo", VALID_COMMIT_ID)
    assert result["id"] == VALID_COMMIT_ID
    assert result["committer"] == "data_engineer"


@pytest.mark.asyncio
async def test_lakefs_auth_failure(
    mock_lakefs: MockLakeFSHandler,
):
    """401/403 lakeFS auth failure raises StorageError."""
    for code in ("401", "403"):
        mock_lakefs.fail_mode = code
        transport = httpx.MockTransport(mock_lakefs.handle_request)
        client = httpx.AsyncClient(transport=transport, base_url="http://mock-lakefs:8005")
        service = LakeFSService(
            endpoint_url="http://mock-lakefs:8005",
            http_client=client,
        )
        with pytest.raises(StorageError) as exc_info:
            await service.get_commit("repo", "commit")
        assert "authentication failed" in str(exc_info.value).lower()
        mock_lakefs.fail_mode = None


@pytest.mark.asyncio
async def test_lakefs_server_error(
    mock_lakefs: MockLakeFSHandler,
):
    """500 server error raises StorageError."""
    mock_lakefs.fail_mode = "500"
    transport = httpx.MockTransport(mock_lakefs.handle_request)
    client = httpx.AsyncClient(transport=transport, base_url="http://mock-lakefs:8005")
    service = LakeFSService(
        endpoint_url="http://mock-lakefs:8005",
        http_client=client,
    )
    with pytest.raises(StorageError) as exc_info:
        await service.get_commit("repo", "commit")
    assert "500" in str(exc_info.value)


@pytest.mark.asyncio
async def test_lakefs_connection_failure(
    mock_lakefs: MockLakeFSHandler,
):
    """Network connection failure raises StorageError."""
    mock_lakefs.fail_mode = "network_error"
    transport = httpx.MockTransport(mock_lakefs.handle_request)
    client = httpx.AsyncClient(transport=transport, base_url="http://mock-lakefs:8005")
    service = LakeFSService(
        endpoint_url="http://mock-lakefs:8005",
        http_client=client,
    )
    with pytest.raises(StorageError) as exc_info:
        await service.get_commit("repo", "commit")
    assert "communication failed" in str(exc_info.value).lower()


# ==============================================================================
# POST /api/v1/datasets/{id}/versions/lakefs-commit Integration Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_create_version_from_lakefs_commit_success(
    client: AsyncClient, seed_data: dict[str, Any], mock_lakefs: MockLakeFSHandler
):
    """Successfully create a DatasetVersion from a valid lakeFS commit."""
    eng: User = seed_data["engineer"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v1.0.0",
        "lakefs_repo": "persian-corpus-repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 2048000,
        "checksum_sha256": "f" * 64,
        "record_count": 50000,
        "metadata": {"source": "upload", "format_version": "2.0"},
    }

    res = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 201, res.text
    data = res.json()

    # Verify response fields
    assert data["version_tag"] == "v1.0.0"
    assert data["lakefs_repo"] == "persian-corpus-repo"
    assert data["lakefs_branch"] == "main"
    assert data["lakefs_commit_id"] == VALID_COMMIT_ID
    assert data["storage_uri"] == f"lakefs://persian-corpus-repo/{VALID_COMMIT_ID}"
    assert data["checksum_sha256"] == "f" * 64
    assert data["size_bytes"] == 2048000
    assert data["record_count"] == 50000
    assert data["lifecycle_state"] == "VERSIONED"
    assert data["is_frozen"] is True
    assert data["metadata"]["source"] == "upload"

    # Verify lakeFS was called to validate commit
    assert any("/commits/" in r["path"] for r in mock_lakefs.request_log)


@pytest.mark.asyncio
async def test_create_version_lakefs_without_checksum(
    client: AsyncClient,
    seed_data: dict[str, Any],
):
    """When checksum_sha256 is omitted, commit_id is used as the checksum."""
    eng: User = seed_data["engineer"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v2.0.0",
        "lakefs_repo": "persian-corpus-repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 1024,
    }

    res = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["checksum_sha256"] == VALID_COMMIT_ID


@pytest.mark.asyncio
async def test_create_version_lakefs_duplicate_tag_conflict(
    client: AsyncClient,
    seed_data: dict[str, Any],
):
    """Duplicate version_tag returns 409 Conflict."""
    eng: User = seed_data["engineer"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v3.0.0",
        "lakefs_repo": "persian-corpus-repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 1024,
    }

    # First creation succeeds
    res1 = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res1.status_code == 201

    # Duplicate tag fails
    res2 = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res2.status_code == 409
    assert res2.json()["title"] == "Resource Conflict"


@pytest.mark.asyncio
async def test_create_version_lakefs_dataset_not_found(
    client: AsyncClient,
    seed_data: dict[str, Any],
):
    """Non-existent dataset ID returns 404."""
    eng: User = seed_data["engineer"]

    payload = {
        "version_tag": "v1.0.0",
        "lakefs_repo": "repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 1024,
    }

    res = await client.post(
        f"/api/v1/datasets/{uuid.uuid4()}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 404
    assert res.json()["title"] == "Resource Not Found"


@pytest.mark.asyncio
async def test_create_version_lakefs_commit_not_found(
    client: AsyncClient,
    seed_data: dict[str, Any],
):
    """lakeFS commit not found returns 404."""
    eng: User = seed_data["engineer"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v1.0.0",
        "lakefs_repo": "repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": "nonexistent_commit_000000000000000000000",
        "size_bytes": 1024,
    }

    res = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_create_version_lakefs_outsider_forbidden(
    client: AsyncClient,
    seed_data: dict[str, Any],
):
    """Non-team-member user gets 403 Forbidden."""
    outsider: User = seed_data["outsider"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v1.0.0",
        "lakefs_repo": "repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 1024,
    }

    res = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(outsider.id)},
    )
    assert res.status_code == 403
    assert res.json()["title"] == "Permission Denied"


@pytest.mark.asyncio
async def test_create_version_lakefs_admin_override(
    client: AsyncClient,
    seed_data: dict[str, Any],
):
    """Admin user bypasses team membership check."""
    admin: User = seed_data["admin"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v4.0.0",
        "lakefs_repo": "persian-corpus-repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 512,
    }

    res = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(admin.id)},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["lifecycle_state"] == "VERSIONED"
    assert data["is_frozen"] is True


@pytest.mark.asyncio
async def test_created_lakefs_version_is_immutable(
    client: AsyncClient,
    seed_data: dict[str, Any],
    test_db: AsyncSession,
):
    """Verify that a version created from lakeFS commit cannot have its core fields modified."""
    eng: User = seed_data["engineer"]
    dataset: Dataset = seed_data["dataset"]

    payload = {
        "version_tag": "v5.0.0",
        "lakefs_repo": "persian-corpus-repo",
        "lakefs_branch": "main",
        "lakefs_commit_id": VALID_COMMIT_ID,
        "size_bytes": 4096,
        "checksum_sha256": "e" * 64,
    }

    res = await client.post(
        f"/api/v1/datasets/{dataset.id}/versions/lakefs-commit",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 201
    data = res.json()
    version_id = data["id"]

    # The version is frozen (VERSIONED state, is_frozen=True)
    assert data["is_frozen"] is True
    assert data["lifecycle_state"] == "VERSIONED"

    # Retrieve the version to confirm it's persisted correctly
    res_get = await client.get(f"/api/v1/dataset-versions/{version_id}")
    assert res_get.status_code == 200
    get_data = res_get.json()
    assert get_data["lakefs_repo"] == "persian-corpus-repo"
    assert get_data["lakefs_commit_id"] == VALID_COMMIT_ID
    assert get_data["storage_uri"] == f"lakefs://persian-corpus-repo/{VALID_COMMIT_ID}"
