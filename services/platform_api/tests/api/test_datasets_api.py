"""Integration and unit tests for Dataset & DatasetVersion FastAPI endpoints."""

import uuid
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.exceptions import ImmutabilityViolationError
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import DatasetVersion
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User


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
async def seed_data(test_db: AsyncSession) -> dict[str, str | uuid.UUID]:
    """Seed teams, users, memberships, and projects for testing."""
    # Teams
    data_team = Team(name="Data Engineering", description="Data prep and ingestion")
    ml_team = Team(name="ML Team", description="Model training")
    test_db.add_all([data_team, ml_team])
    await test_db.flush()

    # Users
    admin_user = User(
        username="admin_sys",
        email="admin@platform.internal",
        full_name="Platform Admin",
        role=UserRole.ADMIN,
    )
    data_engineer = User(
        username="data_dev",
        email="datadev@platform.internal",
        full_name="Data Engineer One",
        role=UserRole.DATA_ENGINEER,
    )
    outsider_user = User(
        username="outsider_dev",
        email="outsider@platform.internal",
        full_name="Outsider Developer",
        role=UserRole.ML_ENGINEER,
    )
    test_db.add_all([admin_user, data_engineer, outsider_user])
    await test_db.flush()

    # Team Memberships
    m_data = TeamMember(team_id=data_team.id, user_id=data_engineer.id, role="MEMBER")
    m_out = TeamMember(team_id=ml_team.id, user_id=outsider_user.id, role="MEMBER")
    test_db.add_all([m_data, m_out])
    await test_db.flush()

    # Projects
    project_data = Project(
        team_id=data_team.id,
        name="data-pipelines",
        description="Core Data Pipelines",
        created_by=data_engineer.id,
    )
    project_ml = Project(
        team_id=ml_team.id,
        name="model-experiments",
        description="Model Experiments",
        created_by=outsider_user.id,
    )
    test_db.add_all([project_data, project_ml])
    await test_db.commit()

    return {
        "data_team_id": data_team.id,
        "ml_team_id": ml_team.id,
        "admin_id": admin_user.id,
        "data_engineer_id": data_engineer.id,
        "outsider_id": outsider_user.id,
        "project_data_id": project_data.id,
        "project_ml_id": project_ml.id,
    }


@pytest_asyncio.fixture
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with overridden database session dependency."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_dataset_success(client: AsyncClient, seed_data: dict):
    """Test successful dataset registration with team ownership."""
    payload = {
        "project_id": str(seed_data["project_data_id"]),
        "name": "persian-it-qa-corpus",
        "description": "Persian IT domain Q&A instruction tuning dataset",
        "format": "parquet",
    }
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}
    res = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "persian-it-qa-corpus"
    assert data["format"] == "parquet"
    assert data["project_id"] == str(seed_data["project_data_id"])
    assert data["created_by"] == str(seed_data["data_engineer_id"])
    assert "id" in data


@pytest.mark.asyncio
async def test_create_dataset_team_ownership_forbidden(client: AsyncClient, seed_data: dict):
    """Test dataset creation rejected (403 RFC 7807) when user is not member of project's team."""
    payload = {
        "project_id": str(seed_data["project_data_id"]),
        "name": "unauthorized-dataset",
        "format": "jsonl",
    }
    headers = {
        "X-User-ID": str(seed_data["outsider_id"]),
        "X-Request-ID": "dataset-trace-403",
    }
    res = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res.status_code == 403
    problem = res.json()
    assert problem["type"] == "https://errors.platform.internal/PERMISSION_DENIED"
    assert problem["status"] == 403
    assert "not a member of the team" in problem["detail"]
    assert problem["request_id"] == "dataset-trace-403"


@pytest.mark.asyncio
async def test_create_dataset_admin_override(client: AsyncClient, seed_data: dict):
    """Test that ADMIN user can create dataset under any project."""
    payload = {
        "project_id": str(seed_data["project_data_id"]),
        "name": "admin-registered-dataset",
        "format": "arrow",
    }
    headers = {"X-User-ID": str(seed_data["admin_id"])}
    res = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res.status_code == 201
    assert res.json()["name"] == "admin-registered-dataset"


@pytest.mark.asyncio
async def test_create_dataset_project_not_found(client: AsyncClient, seed_data: dict):
    """Test dataset creation fails with 404 when project does not exist."""
    payload = {
        "project_id": str(uuid.uuid4()),
        "name": "missing-proj-dataset",
        "format": "parquet",
    }
    headers = {"X-User-ID": str(seed_data["admin_id"])}
    res = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res.status_code == 404
    assert res.json()["type"] == "https://errors.platform.internal/RESOURCE_NOT_FOUND"


@pytest.mark.asyncio
async def test_create_dataset_duplicate_name_conflict(client: AsyncClient, seed_data: dict):
    """Test duplicate dataset name in same project rejected with 409 Conflict."""
    payload = {
        "project_id": str(seed_data["project_data_id"]),
        "name": "duplicate-dataset",
        "format": "csv",
    }
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

    res1 = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res1.status_code == 201

    res2 = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res2.status_code == 409
    assert res2.json()["type"] == "https://errors.platform.internal/RESOURCE_CONFLICT"


@pytest.mark.asyncio
async def test_create_dataset_validation_error(client: AsyncClient, seed_data: dict):
    """Test invalid dataset payload rejected with 422 RFC 7807."""
    payload = {
        "project_id": str(seed_data["project_data_id"]),
        "name": "   ",
        "format": "parquet",
    }
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}
    res = await client.post("/api/v1/datasets", json=payload, headers=headers)
    assert res.status_code == 422
    assert res.json()["type"] == "https://errors.platform.internal/VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_list_and_get_datasets(client: AsyncClient, seed_data: dict):
    """Test listing datasets with pagination and retrieving by ID."""
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

    # Create 2 datasets
    for i in range(2):
        await client.post(
            "/api/v1/datasets",
            json={
                "project_id": str(seed_data["project_data_id"]),
                "name": f"list-dataset-{i}",
                "format": "parquet",
            },
            headers=headers,
        )

    res = await client.get("/api/v1/datasets?limit=10&offset=0")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 2
    assert len(data["items"]) >= 2

    first_id = data["items"][0]["id"]
    get_res = await client.get(f"/api/v1/datasets/{first_id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == first_id

    # 404 for missing dataset
    res_404 = await client.get(f"/api/v1/datasets/{uuid.uuid4()}")
    assert res_404.status_code == 404


@pytest.mark.asyncio
async def test_create_dataset_version_and_checksum_validation(client: AsyncClient, seed_data: dict):
    """Test creating dataset version, duplicate tag conflict, and duplicate checksum detection."""
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

    # Create dataset first
    ds_res = await client.post(
        "/api/v1/datasets",
        json={
            "project_id": str(seed_data["project_data_id"]),
            "name": "versioned-dataset",
            "format": "parquet",
        },
        headers=headers,
    )
    dataset_id = ds_res.json()["id"]

    # 1. Invalid semver rejected with 422
    res_bad_tag = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={
            "version_tag": "invalid_tag!",
            "storage_uri": "s3://datasets/data.parquet",
            "checksum_sha256": "a" * 64,
            "size_bytes": 1000,
        },
        headers=headers,
    )
    assert res_bad_tag.status_code == 422

    # 2. Invalid sha256 checksum rejected with 422
    res_bad_sha = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://datasets/data.parquet",
            "checksum_sha256": "not-64-hex",
            "size_bytes": 1000,
        },
        headers=headers,
    )
    assert res_bad_sha.status_code == 422

    # 3. Successful version creation
    valid_payload = {
        "version_tag": "1.0.0",
        "storage_uri": "s3://datasets/persian-it-qa-corpus/v1.0.0/data.parquet",
        "checksum_sha256": "4a5a544c4569082260ff0d4e98f04132439a3f3b9c7c25145ec77ad709a36750",
        "size_bytes": 524288000,
        "record_count": 1250000,
        "lakefs_repo": "datasets",
        "lakefs_branch": "main",
        "lakefs_commit_id": "c1f760e106104180a6e5472e399587a812345678",
        "metadata": {"source_language": "fa", "license": "Internal Enterprise"},
    }
    v1_res = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions", json=valid_payload, headers=headers
    )
    assert v1_res.status_code == 201
    v1_data = v1_res.json()
    assert v1_data["version_tag"] == "1.0.0"
    assert v1_data["lifecycle_state"] == "REGISTERED"
    assert v1_data["is_frozen"] is False
    assert v1_data["metadata"]["source_language"] == "fa"
    v1_id = v1_data["id"]

    # 4. Duplicate version tag rejected with 409
    dup_tag_payload = valid_payload.copy()
    dup_tag_payload["checksum_sha256"] = "b" * 64
    res_dup_tag = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions", json=dup_tag_payload, headers=headers
    )
    assert res_dup_tag.status_code == 409
    assert res_dup_tag.json()["type"] == "https://errors.platform.internal/RESOURCE_CONFLICT"

    # 5. Duplicate checksum rejected with 409 (Criterion 2)
    dup_sha_payload = valid_payload.copy()
    dup_sha_payload["version_tag"] = "1.0.1"
    res_dup_sha = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions", json=dup_sha_payload, headers=headers
    )
    assert res_dup_sha.status_code == 409
    assert "checksum" in res_dup_sha.json()["detail"]

    # 6. Retrieve version by ID
    get_v = await client.get(f"/api/v1/dataset-versions/{v1_id}")
    assert get_v.status_code == 200
    assert get_v.json()["id"] == v1_id

    # 7. List versions of dataset
    list_v = await client.get(f"/api/v1/datasets/{dataset_id}/versions")
    assert list_v.status_code == 200
    assert list_v.json()["total"] == 1
    assert list_v.json()["items"][0]["version_tag"] == "1.0.0"


@pytest.mark.asyncio
async def test_dataset_version_state_transition_and_immutability(
    client: AsyncClient, seed_data: dict, test_db: AsyncSession
):
    """Test state transition, freeze at VALIDATED/APPROVED, and immutability violation on updates."""
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

    ds_res = await client.post(
        "/api/v1/datasets",
        json={
            "project_id": str(seed_data["project_data_id"]),
            "name": "state-test-dataset",
            "format": "parquet",
        },
        headers=headers,
    )
    dataset_id = ds_res.json()["id"]

    v_res = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://datasets/state-test/v1.0.0/data.parquet",
            "checksum_sha256": "c" * 64,
            "size_bytes": 1000,
        },
        headers=headers,
    )
    version_id = v_res.json()["id"]
    assert v_res.json()["lifecycle_state"] == "REGISTERED"

    # 1. Invalid transition directly to APPROVED (rejected with 400 Bad Request RFC 7807)
    bad_res = await client.patch(
        f"/api/v1/dataset-versions/{version_id}/state",
        json={"target_state": "APPROVED", "reason": "Illegal jump"},
        headers=headers,
    )
    assert bad_res.status_code == 400
    assert bad_res.json()["type"] == "https://errors.platform.internal/INVALID_STATE_TRANSITION"

    # 2. Valid transition: REGISTERED -> VERSIONED
    t1 = await client.patch(
        f"/api/v1/dataset-versions/{version_id}/state",
        json={"target_state": "VERSIONED", "reason": "versioned"},
        headers=headers,
    )
    assert t1.status_code == 200
    assert t1.json()["lifecycle_state"] == "VERSIONED"
    assert t1.json()["is_frozen"] is False

    # 3. Valid transition: VERSIONED -> VALIDATED (Enforces immutability lock: is_frozen = True)
    t2 = await client.patch(
        f"/api/v1/dataset-versions/{version_id}/state",
        json={"target_state": "VALIDATED", "reason": "data quality tests passed"},
        headers=headers,
    )
    assert t2.status_code == 200
    assert t2.json()["lifecycle_state"] == "VALIDATED"
    assert t2.json()["is_frozen"] is True

    # 4. Valid transition: VALIDATED -> APPROVED
    t3 = await client.patch(
        f"/api/v1/dataset-versions/{version_id}/state",
        json={"target_state": "APPROVED", "reason": "Governance approval"},
        headers=headers,
    )
    assert t3.status_code == 200
    assert t3.json()["lifecycle_state"] == "APPROVED"
    assert t3.json()["is_frozen"] is True

    # 5. Immutability check: modifying immutable fields on frozen DatasetVersion must fail
    v_entity = await test_db.get(DatasetVersion, uuid.UUID(version_id))
    assert v_entity is not None
    assert v_entity.is_frozen is True

    with pytest.raises(ImmutabilityViolationError):
        v_entity.checksum_sha256 = "d" * 64
        await test_db.flush()

    # Rollback dirty session state
    await test_db.rollback()


@pytest.mark.asyncio
async def test_dataset_filter_and_not_found_errors(client: AsyncClient, seed_data: dict):
    """Test filtering datasets by project and 404 responses on missing resources."""
    fake_id = str(uuid.uuid4())
    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

    # List versions of nonexistent dataset -> 404
    res1 = await client.get(f"/api/v1/datasets/{fake_id}/versions")
    assert res1.status_code == 404

    # Post version to nonexistent dataset -> 404
    res2 = await client.post(
        f"/api/v1/datasets/{fake_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://datasets/missing/v1.0.0/data.parquet",
            "checksum_sha256": "e" * 64,
            "size_bytes": 100,
        },
        headers=headers,
    )
    assert res2.status_code == 404

    # Get nonexistent version -> 404
    res3 = await client.get(f"/api/v1/dataset-versions/{fake_id}")
    assert res3.status_code == 404

    # Transition nonexistent version -> 404
    res4 = await client.patch(
        f"/api/v1/dataset-versions/{fake_id}/state",
        json={"target_state": "VERSIONED", "reason": "missing"},
        headers=headers,
    )
    assert res4.status_code == 404


@pytest.mark.asyncio
async def test_dataset_upload_url_and_download_url(client: AsyncClient, seed_data: dict):
    """Test generating presigned upload and download URLs."""
    from services.platform_api.src.api.deps import get_storage_service
    from services.platform_api.src.services.storage_service import StorageService
    from services.platform_api.tests.integration.test_storage import MockS3Client

    mock_s3 = MockS3Client()
    mock_s3.create_bucket(Bucket="datasets")
    svc = StorageService(s3_client=mock_s3)
    app.dependency_overrides[get_storage_service] = lambda: svc

    try:
        headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

        # Create dataset
        res_ds = await client.post(
            "/api/v1/datasets",
            json={
                "project_id": str(seed_data["project_data_id"]),
                "name": "ds-presigned-test",
                "format": "parquet",
            },
            headers=headers,
        )
        assert res_ds.status_code == 201
        dataset_id = res_ds.json()["id"]

        # 1. Request presigned upload URL
        res_upload = await client.post(
            f"/api/v1/datasets/{dataset_id}/versions/upload-url",
            json={
                "filename": "synthetic_conversations.parquet",
                "version_tag": "2.0.0",
                "content_type": "application/octet-stream",
            },
            headers=headers,
        )
        assert res_upload.status_code == 200
        data_up = res_upload.json()
        assert "upload_url" in data_up
        assert data_up["bucket"] == "datasets"
        assert "synthetic_conversations.parquet" in data_up["storage_uri"]

        # 2. Register version with the storage URI
        res_ver = await client.post(
            f"/api/v1/datasets/{dataset_id}/versions",
            json={
                "version_tag": "2.0.0",
                "storage_uri": data_up["storage_uri"],
                "checksum_sha256": "f" * 64,
                "size_bytes": 2048,
                "record_count": 100,
            },
            headers=headers,
        )
        assert res_ver.status_code == 201
        ver_id = res_ver.json()["id"]

        # 3. Request presigned download URL
        res_down = await client.get(
            f"/api/v1/dataset-versions/{ver_id}/download-url",
            headers=headers,
        )
        assert res_down.status_code == 200
        data_down = res_down.json()
        assert "download_url" in data_down
        assert data_down["filename"] == "synthetic_conversations.parquet"
    finally:
        app.dependency_overrides.pop(get_storage_service, None)


@pytest.mark.asyncio
async def test_dataset_direct_multipart_upload_and_preview(client: AsyncClient, seed_data: dict):
    """Test direct multipart file upload with server-side SHA256 computation and preview."""
    from services.platform_api.src.api.deps import get_storage_service
    from services.platform_api.src.services.storage_service import StorageService
    from services.platform_api.tests.integration.test_storage import MockS3Client

    mock_s3 = MockS3Client()
    mock_s3.create_bucket(Bucket="datasets")
    svc = StorageService(s3_client=mock_s3)
    app.dependency_overrides[get_storage_service] = lambda: svc

    try:
        headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

        # Create dataset
        res_ds = await client.post(
            "/api/v1/datasets",
            json={
                "project_id": str(seed_data["project_data_id"]),
                "name": "ds-multipart-test",
                "format": "jsonl",
            },
            headers=headers,
        )
        assert res_ds.status_code == 201
        dataset_id = res_ds.json()["id"]

        jsonl_content = (
            b'{"instruction": "q1", "output": "a1"}\n'
            b'{"instruction": "q2", "output": "a2"}\n'
        )

        # Direct upload
        files = {"file": ("data.jsonl", jsonl_content, "application/jsonlines")}
        data = {"version_tag": "3.0.0", "record_count": "2"}

        res_upload = await client.post(
            f"/api/v1/datasets/{dataset_id}/versions/upload",
            data=data,
            files=files,
            headers=headers,
        )
        assert res_upload.status_code == 201
        ver = res_upload.json()
        assert ver["version_tag"] == "3.0.0"
        assert len(ver["checksum_sha256"]) == 64
        assert ver["size_bytes"] == len(jsonl_content)
        ver_id = ver["id"]

        # Preview
        res_prev = await client.get(
            f"/api/v1/dataset-versions/{ver_id}/preview",
            headers=headers,
        )
        assert res_prev.status_code == 200
        prev = res_prev.json()
        assert prev["row_count_previewed"] == 2
        assert "instruction" in prev["columns"]
        assert prev["sample_records"][0]["output"] == "a1"
    finally:
        app.dependency_overrides.pop(get_storage_service, None)


@pytest.mark.asyncio
async def test_synthetic_dataset_with_generator_model_lineage(client: AsyncClient, seed_data: dict, test_db: AsyncSession):
    """Test linking a generator ModelVersion to a synthetic DatasetVersion and verifying lineage."""
    from services.platform_api.src.models.enums import ModelLifecycleState
    from services.platform_api.src.models.model import Model, ModelVersion

    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}
    project_id = seed_data["project_data_id"]

    # 1. Create a generator model
    gen_model = Model(
        project_id=project_id,
        name="synthetic-generator-llm",
        framework="vLLM",
        architecture="Qwen2.5",
        owner_id=seed_data["data_engineer_id"],
    )
    test_db.add(gen_model)
    await test_db.flush()

    gen_mv = ModelVersion(
        model_id=gen_model.id,
        version_tag="1.0.0",
        storage_uri="s3://models/gen/v1.0.0/model.safetensors",
        weights_checksum_sha256="1" * 64,
        size_bytes=4096,
        lifecycle_state=ModelLifecycleState.RELEASED,
        created_by=seed_data["data_engineer_id"],
    )
    test_db.add(gen_mv)
    await test_db.flush()

    # 2. Register synthetic dataset
    res_ds = await client.post(
        "/api/v1/datasets",
        json={
            "project_id": str(project_id),
            "name": "ds-synthetic-lineage-test",
            "format": "parquet",
        },
        headers=headers,
    )
    assert res_ds.status_code == 201
    dataset_id = res_ds.json()["id"]

    # 3. Register synthetic dataset version linked to generator model
    res_ver = await client.post(
        f"/api/v1/datasets/{dataset_id}/versions",
        json={
            "version_tag": "4.0.0",
            "storage_uri": "s3://datasets/syn/v4.0.0/synthetic.parquet",
            "checksum_sha256": "4" * 64,
            "size_bytes": 8192,
            "record_count": 500,
            "source_model_version_id": str(gen_mv.id),
            "metadata": {"generator_model": "Qwen2.5", "temperature": 0.7},
        },
        headers=headers,
    )
    assert res_ver.status_code == 201
    ver = res_ver.json()
    assert ver["source_model_version_id"] == str(gen_mv.id)
    ver_id = ver["id"]

    # 4. Verify lineage trace forward includes generator model with PRODUCES_DATASET edge
    res_lineage = await client.get(
        f"/api/v1/lineage/trace-forward/{ver_id}",
        headers=headers,
    )
    assert res_lineage.status_code == 200
    graph = res_lineage.json()

    # Check node exists
    node_ids = [n["id"] for n in graph["nodes"]]
    assert f"model_version:{gen_mv.id}" in node_ids
    assert f"dataset_version:{ver_id}" in node_ids

    # Check edge exists
    edge_types = [e["type"] for e in graph["edges"]]
    assert "PRODUCES_DATASET" in edge_types


@pytest.mark.asyncio
async def test_dataset_lakefs_proxy_endpoints(client: AsyncClient, seed_data: dict):
    """Test lakeFS listing, diff, direct upload, and commit-and-version proxy endpoints."""
    from unittest.mock import AsyncMock

    from services.platform_api.src.api.deps import get_lakefs_service

    # Create mock lakefs service
    mock_lakefs = AsyncMock()
    mock_lakefs.list_repositories.return_value = [{"id": "datasets-test"}]
    mock_lakefs.list_objects.return_value = [
        {"path": "train.parquet", "size_bytes": 1024, "checksum": "abc123", "mtime": 1700000000}
    ]
    mock_lakefs.get_diff.return_value = [{"path": "train.parquet", "type": "added"}]
    mock_lakefs.upload_object.return_value = {
        "path": "train.parquet",
        "size_bytes": 1024,
        "checksum": "abc123",
        "mtime": 1700000000,
    }
    mock_lakefs.commit.return_value = {"id": "1234567890abcdef1234567890abcdef12345678"}
    mock_lakefs.validate_commit_immutability.return_value = {
        "id": "1234567890abcdef1234567890abcdef12345678"
    }

    app.dependency_overrides[get_lakefs_service] = lambda: mock_lakefs

    headers = {"X-User-ID": str(seed_data["data_engineer_id"])}

    # Create dataset first
    res = await client.post(
        "/api/v1/datasets",
        json={
            "project_id": str(seed_data["project_data_id"]),
            "name": "Persian LakeFS Test",
            "format": "parquet",
        },
        headers=headers,
    )
    assert res.status_code == 201
    dataset_id = res.json()["id"]

    # 1. Test list objects
    res_objs = await client.get(
        f"/api/v1/datasets/{dataset_id}/lakefs/objects?branch=main", headers=headers
    )
    assert res_objs.status_code == 200
    assert len(res_objs.json()) == 1
    assert res_objs.json()[0]["path"] == "train.parquet"

    # 2. Test get diff
    res_diff = await client.get(
        f"/api/v1/datasets/{dataset_id}/lakefs/diff?branch=main", headers=headers
    )
    assert res_diff.status_code == 200
    assert res_diff.json()[0]["type"] == "added"

    # 3. Test direct upload
    res_upload = await client.post(
        f"/api/v1/datasets/{dataset_id}/lakefs/upload",
        data={"path": "train.parquet", "branch": "main"},
        files={"file": ("train.parquet", b"dummy parquet content", "application/octet-stream")},
        headers=headers,
    )
    assert res_upload.status_code == 200
    assert res_upload.json()["path"] == "train.parquet"

    # 4. Test commit-and-version
    res_commit = await client.post(
        f"/api/v1/datasets/{dataset_id}/lakefs/commit-and-version",
        json={
            "branch": "main",
            "commit_message": "Automated commit via web UI",
            "version_tag": "1.0.0",
            "record_count": 500,
        },
        headers=headers,
    )
    assert res_commit.status_code == 201
    ver_data = res_commit.json()
    assert ver_data["version_tag"] == "1.0.0"
    assert ver_data["lakefs_commit_id"] == "1234567890abcdef1234567890abcdef12345678"
    assert ver_data["is_frozen"] is True

    app.dependency_overrides.pop(get_lakefs_service, None)

