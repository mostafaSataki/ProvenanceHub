"""API integration tests for Storage Browser, Registration flow, and Checksum calculation."""

import asyncio
import hashlib
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.api.deps import get_db_session, get_storage_service
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.model import Model
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.storage_service import StorageService
from services.platform_api.tests.integration.test_storage import MockS3Client


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """Provide clean in-memory SQLite database for testing."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        echo=False,
    )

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
async def mock_storage_service() -> StorageService:
    """Fixture providing StorageService backed by MockS3Client with seed objects."""
    s3_mock = MockS3Client()
    s3_mock.create_bucket("official-models")
    s3_mock.create_bucket("datasets")
    s3_mock.create_bucket("platform-artifacts")
    storage = StorageService(s3_client=s3_mock)

    # Seed mock files
    storage.upload("official-models", "qwen/v1/model.safetensors", b"Qwen weights version 1.0.0")
    storage.upload("official-models", "qwen/v1/tokenizer.json", b'{"tokenizer": "bpe"}')
    storage.upload("official-models", "qwen/v2/model.safetensors", b"Qwen weights version 2.0.0")
    storage.upload("official-models", "llama/v1/model.safetensors", b"LLaMA weights")
    return storage


@pytest_asyncio.fixture
async def client(
    test_db: AsyncSession, mock_storage_service: StorageService
) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with test session and mock storage overrides."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    def override_get_storage() -> StorageService:
        return mock_storage_service

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_storage_service] = override_get_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seeded_user_and_model(test_db: AsyncSession) -> dict[str, Any]:
    """Seed user, team, project, and model."""
    admin = User(
        username="admin_user",
        email="admin@platform.internal",
        full_name="Admin User",
        role=UserRole.ADMIN,
    )
    test_db.add(admin)
    await test_db.flush()

    team = Team(name="Core ML")
    test_db.add(team)
    await test_db.flush()

    member = TeamMember(team_id=team.id, user_id=admin.id, role="ADMIN")
    test_db.add(member)
    await test_db.flush()

    project = Project(team_id=team.id, name="Qwen-Project", created_by=admin.id)
    test_db.add(project)
    await test_db.flush()

    model = Model(
        project_id=project.id,
        name="qwen-2.5-7b",
        framework="PyTorch",
        architecture="Qwen2.5",
        owner_id=admin.id,
    )
    test_db.add(model)
    await test_db.flush()

    return {"user": admin, "model": model, "project": project}


@pytest.mark.asyncio
async def test_storage_browser_endpoints(
    client: AsyncClient, seeded_user_and_model: dict[str, Any]
):
    """Test storage browser buckets, object listing, and metadata endpoints."""
    headers = {"X-User-ID": str(seeded_user_and_model["user"].id)}

    # 1. List buckets
    resp = await client.get("/api/v1/storage/buckets", headers=headers)
    assert resp.status_code == 200
    bucket_names = [b["name"] for b in resp.json()]
    assert "official-models" in bucket_names
    assert "datasets" in bucket_names

    # 2. List objects in root of official-models
    resp_root = await client.get(
        "/api/v1/storage/objects?bucket=official-models&prefix=", headers=headers
    )
    assert resp_root.status_code == 200
    root_items = resp_root.json()
    dir_names = [item["name"] for item in root_items if item["is_directory"]]
    assert "qwen" in dir_names
    assert "llama" in dir_names

    # 3. List objects under prefix "qwen/"
    resp_qwen = await client.get(
        "/api/v1/storage/objects?bucket=official-models&prefix=qwen/", headers=headers
    )
    assert resp_qwen.status_code == 200
    qwen_subdirs = [item["name"] for item in resp_qwen.json() if item["is_directory"]]
    assert "v1" in qwen_subdirs
    assert "v2" in qwen_subdirs

    # 4. List objects under prefix "qwen/v1/"
    resp_v1 = await client.get(
        "/api/v1/storage/objects?bucket=official-models&prefix=qwen/v1/", headers=headers
    )
    assert resp_v1.status_code == 200
    v1_files = {item["name"]: item for item in resp_v1.json() if not item["is_directory"]}
    assert "model.safetensors" in v1_files
    assert "tokenizer.json" in v1_files
    assert v1_files["model.safetensors"]["size_bytes"] == len(b"Qwen weights version 1.0.0")

    # 5. Get object metadata
    resp_meta = await client.get(
        "/api/v1/storage/objects/metadata?bucket=official-models&key=qwen/v1/model.safetensors",
        headers=headers,
    )
    assert resp_meta.status_code == 200
    meta_data = resp_meta.json()
    assert meta_data["bucket"] == "official-models"
    assert meta_data["key"] == "qwen/v1/model.safetensors"
    assert meta_data["size_bytes"] == len(b"Qwen weights version 1.0.0")


@pytest.mark.asyncio
async def test_storage_browser_security_checks(
    client: AsyncClient, seeded_user_and_model: dict[str, Any]
):
    """Test security constraints: unauthorized bucket access and path traversal."""
    headers = {"X-User-ID": str(seeded_user_and_model["user"].id)}

    # Unauthorized bucket
    resp_unauth = await client.get(
        "/api/v1/storage/objects?bucket=unauthorized-secret-bucket", headers=headers
    )
    assert resp_unauth.status_code == 403

    # Path traversal in prefix
    resp_trav_prefix = await client.get(
        "/api/v1/storage/objects?bucket=official-models&prefix=../etc", headers=headers
    )
    assert resp_trav_prefix.status_code == 400

    # Path traversal in key
    resp_trav_key = await client.get(
        "/api/v1/storage/objects/metadata?bucket=official-models&key=../../shadow",
        headers=headers,
    )
    assert resp_trav_key.status_code == 400


@pytest.mark.asyncio
async def test_register_model_version_automated_checksum_flow(
    client: AsyncClient,
    seeded_user_and_model: dict[str, Any],
    mock_storage_service: StorageService,
):
    """Test end-to-end registration flow where user provides only bucket and key."""
    user = seeded_user_and_model["user"]
    model = seeded_user_and_model["model"]
    headers = {"X-User-ID": str(user.id)}

    # 1. Register with bucket and key (no manual S3 URI, size, or checksum)
    payload = {
        "version_tag": "1.0.0",
        "bucket": "official-models",
        "key": "qwen/v1/model.safetensors",
    }
    resp = await client.post(
        f"/api/v1/models/{model.id}/versions", json=payload, headers=headers
    )
    assert resp.status_code == 201
    data = resp.json()
    version_id = data["id"]
    assert data["storage_provider"] == "rustfs"
    assert data["bucket"] == "official-models"
    assert data["object_key"] == "qwen/v1/model.safetensors"
    assert data["storage_uri"] == "s3://official-models/qwen/v1/model.safetensors"

    # Wait a moment for background task to execute
    await asyncio.sleep(0.3)

    # 2. Poll version status to verify transition to READY and persisted SHA-256
    poll_resp = await client.get(f"/api/v1/model-versions/{version_id}", headers=headers)
    assert poll_resp.status_code == 200
    poll_data = poll_resp.json()
    assert poll_data["status"] == "READY"
    assert poll_data["size_bytes"] == len(b"Qwen weights version 1.0.0")
    expected_sha256 = hashlib.sha256(b"Qwen weights version 1.0.0").hexdigest()
    assert poll_data["weights_checksum_sha256"] == expected_sha256
    assert poll_data["checksum_calculated_at"] is not None

    # 3. Duplicate artifact registration rejection
    dup_resp = await client.post(
        f"/api/v1/models/{model.id}/versions",
        json={"version_tag": "1.0.1", "bucket": "official-models", "key": "qwen/v1/model.safetensors"},
        headers=headers,
    )
    assert dup_resp.status_code == 409


@pytest.mark.asyncio
async def test_register_nonexistent_object_rejected(
    client: AsyncClient, seeded_user_and_model: dict[str, Any]
):
    """Test that registering an object that does not exist in storage fails immediately."""
    user = seeded_user_and_model["user"]
    model = seeded_user_and_model["model"]
    headers = {"X-User-ID": str(user.id)}

    payload = {
        "version_tag": "9.9.9",
        "bucket": "official-models",
        "key": "does_not_exist/weights.safetensors",
    }
    resp = await client.post(
        f"/api/v1/models/{model.id}/versions", json=payload, headers=headers
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_recalculate_checksum_endpoint(
    client: AsyncClient,
    seeded_user_and_model: dict[str, Any],
    mock_storage_service: StorageService,
):
    """Test recalculating checksum via POST /api/v1/model-versions/{id}/recalculate-checksum."""
    user = seeded_user_and_model["user"]
    model = seeded_user_and_model["model"]
    headers = {"X-User-ID": str(user.id)}

    # Register version
    reg_resp = await client.post(
        f"/api/v1/models/{model.id}/versions",
        json={
            "version_tag": "2.0.0",
            "bucket": "official-models",
            "key": "qwen/v2/model.safetensors",
        },
        headers=headers,
    )
    assert reg_resp.status_code == 201
    version_id = reg_resp.json()["id"]

    await asyncio.sleep(0.3)

    # Trigger recalculate checksum
    recalc_resp = await client.post(
        f"/api/v1/model-versions/{version_id}/recalculate-checksum", headers=headers
    )
    assert recalc_resp.status_code == 202

    await asyncio.sleep(0.3)

    # Verify ready after recalculation
    get_res = await client.get(f"/api/v1/model-versions/{version_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["status"] == "READY"
    expected_hash = hashlib.sha256(b"Qwen weights version 2.0.0").hexdigest()
    assert get_res.json()["weights_checksum_sha256"] == expected_hash


@pytest.mark.asyncio
async def test_legacy_minio_storage_provider_compatibility(
    client: AsyncClient,
    seeded_user_and_model: dict[str, Any],
    mock_storage_service: StorageService,
) -> None:
    """Verify that legacy records with storage_provider='minio' are correctly preserved and readable."""
    user = seeded_user_and_model["user"]
    model = seeded_user_and_model["model"]
    headers = {"X-User-ID": str(user.id)}

    # Upload mock weights to S3
    mock_storage_service.upload("official-models", "legacy/v0/model.safetensors", b"legacy minio weights")

    # Register with explicit legacy storage_provider="minio"
    payload = {
        "version_tag": "0.9.0-legacy",
        "bucket": "official-models",
        "key": "legacy/v0/model.safetensors",
        "storage_provider": "minio",
    }
    reg_resp = await client.post(
        f"/api/v1/models/{model.id}/versions", json=payload, headers=headers
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    version_id = reg_data["id"]
    assert reg_data["storage_provider"] == "minio"

    # Read back version via API
    get_resp = await client.get(f"/api/v1/model-versions/{version_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["storage_provider"] == "minio"
    assert get_resp.json()["version_tag"] == "0.9.0-legacy"


