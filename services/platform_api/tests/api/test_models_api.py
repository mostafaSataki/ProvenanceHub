"""Integration and unit tests for Model & ModelVersion FastAPI endpoints."""

import io
import uuid
import zipfile
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.experiment import Experiment
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService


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
    """Seed teams, users, team memberships, and projects for testing."""
    # 1. Teams
    team_a = Team(name="NLP Research", description="Team working on LLMs")
    team_b = Team(name="Vision Team", description="Team working on CV")
    test_db.add_all([team_a, team_b])
    await test_db.flush()

    # 2. Users
    admin_user = User(
        username="admin_sys",
        email="admin@platform.internal",
        full_name="Platform Admin",
        role=UserRole.ADMIN,
    )
    ml_engineer = User(
        username="ml_dev",
        email="mldev@platform.internal",
        full_name="ML Engineer One",
        role=UserRole.ML_ENGINEER,
    )
    outsider_user = User(
        username="outsider_dev",
        email="outsider@platform.internal",
        full_name="Outsider Developer",
        role=UserRole.ML_ENGINEER,
    )
    test_db.add_all([admin_user, ml_engineer, outsider_user])
    await test_db.flush()

    # 3. Team Memberships
    # ml_engineer is in team_a
    mem_a = TeamMember(team_id=team_a.id, user_id=ml_engineer.id, role="MEMBER")
    # outsider_user is in team_b
    mem_b = TeamMember(team_id=team_b.id, user_id=outsider_user.id, role="MEMBER")
    test_db.add_all([mem_a, mem_b])
    await test_db.flush()

    # 4. Projects
    project_a = Project(
        team_id=team_a.id,
        name="persian-nlp",
        description="Persian LLM Project",
        created_by=ml_engineer.id,
    )
    project_b = Project(
        team_id=team_b.id,
        name="persian-ocr",
        description="Persian OCR Project",
        created_by=outsider_user.id,
    )
    test_db.add_all([project_a, project_b])
    await test_db.commit()

    auth_service = AuthService(test_db)
    engineer_token = auth_service.create_token_for_user(ml_engineer)
    admin_token = auth_service.create_token_for_user(admin_user)
    outsider_token = auth_service.create_token_for_user(outsider_user)

    return {
        "team_a_id": team_a.id,
        "team_b_id": team_b.id,
        "admin_id": admin_user.id,
        "engineer_id": ml_engineer.id,
        "outsider_id": outsider_user.id,
        "project_a_id": project_a.id,
        "project_b_id": project_b.id,
        "engineer_token": engineer_token,
        "admin_token": admin_token,
        "outsider_token": outsider_token,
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
async def test_health_check_and_request_id(client: AsyncClient):
    """Verify health endpoint and X-Request-ID propagation."""
    custom_req_id = "req-12345-abcde"
    res = await client.get("/healthz", headers={"X-Request-ID": custom_req_id})
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.json()["environment"] in ("development", "test")
    assert res.headers.get("X-Request-ID") == custom_req_id


@pytest.mark.asyncio
async def test_create_model_success(client: AsyncClient, seed_data: dict):
    """Test successful model creation by team member."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "qwen2.5-coder-persian",
        "description": "Persian fine-tuned coding LLM",
        "framework": "PyTorch",
        "architecture": "Qwen2ForCausalLM",
        "parameter_count": 7000000000,
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "qwen2.5-coder-persian"
    assert data["project_id"] == str(seed_data["project_a_id"])
    assert data["owner_id"] == str(seed_data["engineer_id"])
    assert data["parameter_count"] == 7000000000
    assert "id" in data
    assert "created_at" in data


@pytest.mark.asyncio
async def test_create_model_team_ownership_forbidden(client: AsyncClient, seed_data: dict):
    """Test model creation rejected (403 RFC 7807) when user is not member of project's team."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "unauthorized-model",
        "framework": "PyTorch",
        "architecture": "LLaMA-3",
    }
    # outsider_id belongs to team_b, project_a belongs to team_a
    headers = {
        "X-User-ID": str(seed_data["outsider_id"]),
        "X-Request-ID": "test-trace-id-403",
    }
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 403
    problem = res.json()
    assert problem["type"] == "https://errors.platform.internal/PERMISSION_DENIED"
    assert problem["status"] == 403
    assert problem["title"] == "Permission Denied"
    assert "not a member of the team" in problem["detail"]
    assert problem["request_id"] == "test-trace-id-403"
    assert problem["instance"] == "/api/v1/models"


@pytest.mark.asyncio
async def test_create_model_admin_override(client: AsyncClient, seed_data: dict):
    """Test that ADMIN user can create a model under any project regardless of team membership."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "admin-registered-model",
        "framework": "vLLM",
        "architecture": "DeepSeek-V3",
    }
    headers = {"X-User-ID": str(seed_data["admin_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    assert res.json()["name"] == "admin-registered-model"


@pytest.mark.asyncio
async def test_create_model_project_not_found(client: AsyncClient, seed_data: dict):
    """Test model creation fails with 404 when project does not exist."""
    random_id = str(uuid.uuid4())
    payload = {
        "project_id": random_id,
        "name": "orphan-model",
        "framework": "PyTorch",
        "architecture": "BERT",
    }
    headers = {"X-User-ID": str(seed_data["admin_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 404
    problem = res.json()
    assert problem["type"] == "https://errors.platform.internal/RESOURCE_NOT_FOUND"
    assert "does not exist" in problem["detail"]


@pytest.mark.asyncio
async def test_create_model_duplicate_name_conflict(client: AsyncClient, seed_data: dict):
    """Test model creation fails with 409 Conflict on duplicate name in same project."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "duplicate-test-model",
        "framework": "PyTorch",
        "architecture": "Qwen2",
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    res1 = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res1.status_code == 201

    res2 = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res2.status_code == 409
    problem = res2.json()
    assert problem["type"] == "https://errors.platform.internal/RESOURCE_CONFLICT"
    assert "already exists" in problem["detail"]


@pytest.mark.asyncio
async def test_create_model_validation_error(client: AsyncClient, seed_data: dict):
    """Test model creation validation error (422 RFC 7807)."""
    # Empty name violates validation
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "",
        "framework": "PyTorch",
        "architecture": "Qwen2",
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 422
    problem = res.json()
    assert problem["type"] == "https://errors.platform.internal/VALIDATION_ERROR"
    assert len(problem["invalid_params"]) > 0


@pytest.mark.asyncio
async def test_list_and_get_models(client: AsyncClient, seed_data: dict):
    """Test listing models with pagination and retrieving by ID."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # Create 2 models in project A
    for i in range(2):
        await client.post(
            "/api/v1/models",
            json={
                "project_id": str(seed_data["project_a_id"]),
                "name": f"model-list-test-{i}",
                "framework": "PyTorch",
                "architecture": "Architecture-A",
            },
            headers=headers,
        )

    # List all models
    res = await client.get("/api/v1/models?limit=10&offset=0")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 2
    assert len(data["items"]) >= 2
    assert data["limit"] == 10
    assert data["offset"] == 0

    first_model_id = data["items"][0]["id"]

    # Get single model by ID
    get_res = await client.get(f"/api/v1/models/{first_model_id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == first_model_id

    # Get non-existent model (404)
    missing_res = await client.get(f"/api/v1/models/{uuid.uuid4()}")
    assert missing_res.status_code == 404
    assert missing_res.json()["type"] == "https://errors.platform.internal/RESOURCE_NOT_FOUND"


@pytest.mark.asyncio
async def test_create_model_version_success_and_validation(client: AsyncClient, seed_data: dict):
    """Test creating model versions with semver validation and checksum check."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # Create model first
    model_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "model-versioned-test",
            "framework": "PyTorch",
            "architecture": "Qwen2",
        },
        headers=headers,
    )
    model_id = model_res.json()["id"]

    # 1. Invalid semver tag rejected with 422
    invalid_ver_payload = {
        "version_tag": "version_invalid_tag",
        "storage_uri": "s3://models/test/weights",
        "weights_checksum_sha256": "a" * 64,
        "size_bytes": 1024,
    }
    res_inv = await client.post(
        f"/api/v1/models/{model_id}/versions", json=invalid_ver_payload, headers=headers
    )
    assert res_inv.status_code == 422
    assert res_inv.json()["type"] == "https://errors.platform.internal/VALIDATION_ERROR"

    # 2. Invalid SHA-256 checksum rejected with 422
    invalid_sha_payload = {
        "version_tag": "1.0.0",
        "storage_uri": "s3://models/test/weights",
        "weights_checksum_sha256": "bad-hash",
        "size_bytes": 1024,
    }
    res_sha = await client.post(
        f"/api/v1/models/{model_id}/versions", json=invalid_sha_payload, headers=headers
    )
    assert res_sha.status_code == 422

    # 3. Successful version creation
    valid_payload = {
        "version_tag": "1.0.0",
        "quantization": "none",
        "storage_uri": "s3://official-models/qwen2.5/v1.0.0/",
        "weights_checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "size_bytes": 14500000000,
        "metadata": {"context_window": 32768},
    }
    res_valid = await client.post(
        f"/api/v1/models/{model_id}/versions", json=valid_payload, headers=headers
    )
    assert res_valid.status_code == 201
    v_data = res_valid.json()
    assert v_data["model_id"] == model_id
    assert v_data["version_tag"] == "1.0.0"
    assert v_data["lifecycle_state"] == "DRAFT"
    assert v_data["is_frozen"] is False
    assert v_data["metadata"]["context_window"] == 32768
    version_id = v_data["id"]

    # 4. Duplicate version tag rejected with 409
    res_dup = await client.post(
        f"/api/v1/models/{model_id}/versions", json=valid_payload, headers=headers
    )
    assert res_dup.status_code == 409
    assert res_dup.json()["type"] == "https://errors.platform.internal/RESOURCE_CONFLICT"

    # 5. Get model version by ID
    get_v = await client.get(f"/api/v1/model-versions/{version_id}")
    assert get_v.status_code == 200
    assert get_v.json()["id"] == version_id

    # 6. List versions of model
    list_v = await client.get(f"/api/v1/models/{model_id}/versions")
    assert list_v.status_code == 200
    assert list_v.json()["total"] == 1
    assert list_v.json()["items"][0]["version_tag"] == "1.0.0"


@pytest.mark.asyncio
async def test_model_version_lifecycle_state_transitions(client: AsyncClient, seed_data: dict):
    """Test valid and invalid state transitions on ModelVersion and freezing once released."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # Create model and version
    model_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "state-transition-model",
            "framework": "PyTorch",
            "architecture": "LLaMA-3",
        },
        headers=headers,
    )
    model_id = model_res.json()["id"]

    ver_res = await client.post(
        f"/api/v1/models/{model_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://official-models/state-test/v1.0.0/model.safetensors",
            "weights_checksum_sha256": "1234567890abcdef" * 4,
            "size_bytes": 5000000,
        },
        headers=headers,
    )
    version_id = ver_res.json()["id"]
    assert ver_res.json()["lifecycle_state"] == "DRAFT"

    # 1. Invalid jump directly to RELEASED (rejected with 400 Bad Request RFC 7807)
    bad_transition = await client.patch(
        f"/api/v1/model-versions/{version_id}/state",
        json={"target_state": "RELEASED", "reason": "Attempting illegal jump"},
        headers=headers,
    )
    assert bad_transition.status_code == 400
    prob = bad_transition.json()
    assert prob["type"] == "https://errors.platform.internal/INVALID_STATE_TRANSITION"
    assert "Invalid transition" in prob["detail"]

    # 2. Valid transition: DRAFT -> TRAINED
    t1 = await client.patch(
        f"/api/v1/model-versions/{version_id}/state",
        json={"target_state": "TRAINED", "reason": "Training checkpoint saved"},
        headers=headers,
    )
    assert t1.status_code == 200
    assert t1.json()["lifecycle_state"] == "TRAINED"
    assert t1.json()["is_frozen"] is False

    # 3. Valid transition: TRAINED -> EVALUATED
    t2 = await client.patch(
        f"/api/v1/model-versions/{version_id}/state",
        json={"target_state": "EVALUATED", "reason": "Eval suite passed"},
        headers=headers,
    )
    assert t2.status_code == 200
    assert t2.json()["lifecycle_state"] == "EVALUATED"

    # Attach passed evaluation before requesting approval
    ds_res = await client.post(
        "/api/v1/datasets",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "eval-benchmark-ds",
            "format": "parquet",
        },
        headers=headers,
    )
    ds_id = ds_res.json()["id"]
    dsv_res = await client.post(
        f"/api/v1/datasets/{ds_id}/versions",
        json={
            "version_tag": "v1.0.0",
            "storage_uri": "s3://datasets/eval/v1.0.0/",
            "checksum_sha256": "e" * 64,
            "size_bytes": 1000,
        },
        headers=headers,
    )
    dsv_id = dsv_res.json()["id"]

    eval_res = await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(version_id),
            "eval_dataset_version_id": str(dsv_id),
            "eval_type": "benchmark",
            "metrics": {"acc": 0.95},
            "thresholds": {"acc": 0.90},
        },
        headers=headers,
    )
    assert eval_res.status_code == 201

    admin_headers = {"X-User-ID": str(seed_data["admin_id"])}

    # 4. Valid transition: EVALUATED -> PENDING_APPROVAL
    t3 = await client.patch(
        f"/api/v1/model-versions/{version_id}/state",
        json={"target_state": "PENDING_APPROVAL", "reason": "Submitted for signoff"},
        headers=headers,
    )
    assert t3.status_code == 200
    assert t3.json()["lifecycle_state"] == "PENDING_APPROVAL"

    # 5. Valid transition: PENDING_APPROVAL -> APPROVED
    t4 = await client.patch(
        f"/api/v1/model-versions/{version_id}/state",
        json={"target_state": "APPROVED", "reason": "Signoff complete"},
        headers=admin_headers,
    )
    assert t4.status_code == 200
    assert t4.json()["lifecycle_state"] == "APPROVED"

    # 6. Valid transition: APPROVED -> RELEASED (locks immutability)
    t5 = await client.patch(
        f"/api/v1/model-versions/{version_id}/state",
        json={"target_state": "RELEASED", "reason": "Official release to registry"},
        headers=admin_headers,
    )
    assert t5.status_code == 200
    assert t5.json()["lifecycle_state"] == "RELEASED"
    assert t5.json()["is_frozen"] is True

    # 7. Check that get_model_version reflects the frozen state
    get_frozen = await client.get(f"/api/v1/model-versions/{version_id}")
    assert get_frozen.status_code == 200
    assert get_frozen.json()["lifecycle_state"] == "RELEASED"
    assert get_frozen.json()["is_frozen"] is True


@pytest.mark.asyncio
async def test_create_version_with_base_model(client: AsyncClient, seed_data: dict):
    """Test creating fine-tuned version with base model reference and 404 on invalid base."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    model_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "base-model-test",
            "framework": "PyTorch",
            "architecture": "LLaMA-3",
        },
        headers=headers,
    )
    model_id = model_res.json()["id"]

    v1_res = await client.post(
        f"/api/v1/models/{model_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://models/base/v1.0.0/",
            "weights_checksum_sha256": "f" * 64,
            "size_bytes": 1000,
        },
        headers=headers,
    )
    assert v1_res.status_code == 201
    v1_id = v1_res.json()["id"]

    # Valid base model version reference
    v2_res = await client.post(
        f"/api/v1/models/{model_id}/versions",
        json={
            "version_tag": "1.1.0",
            "base_model_version_id": v1_id,
            "storage_uri": "s3://models/base/v1.1.0/",
            "weights_checksum_sha256": "e" * 64,
            "size_bytes": 1000,
        },
        headers=headers,
    )
    assert v2_res.status_code == 201
    assert v2_res.json()["base_model_version_id"] == v1_id

    # Invalid base model version reference -> 404
    v3_res = await client.post(
        f"/api/v1/models/{model_id}/versions",
        json={
            "version_tag": "1.2.0",
            "base_model_version_id": str(uuid.uuid4()),
            "storage_uri": "s3://models/base/v1.2.0/",
            "weights_checksum_sha256": "d" * 64,
            "size_bytes": 1000,
        },
        headers=headers,
    )
    assert v3_res.status_code == 404
    assert "Base ModelVersion" in v3_res.json()["detail"]


@pytest.mark.asyncio
async def test_list_filter_by_project_and_state(client: AsyncClient, seed_data: dict):
    """Test filtering models by project and versions by lifecycle state."""
    headers_eng = {"X-User-ID": str(seed_data["engineer_id"])}
    headers_admin = {"X-User-ID": str(seed_data["admin_id"])}

    # Model in Project A
    m_a_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "project-a-filter-model",
            "framework": "PyTorch",
            "architecture": "Architecture",
        },
        headers=headers_eng,
    )
    m_a_id = m_a_res.json()["id"]

    # Model in Project B
    await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_b_id"]),
            "name": "project-b-filter-model",
            "framework": "PyTorch",
            "architecture": "Architecture",
        },
        headers=headers_admin,
    )

    # Filter by project_a
    res_proj_a = await client.get(f"/api/v1/models?project_id={seed_data['project_a_id']}")
    assert res_proj_a.status_code == 200
    for item in res_proj_a.json()["items"]:
        assert item["project_id"] == str(seed_data["project_a_id"])

    # Create two versions: one DRAFT, one TRAINED
    v1_res = await client.post(
        f"/api/v1/models/{m_a_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://models/filter/v1.0.0/",
            "weights_checksum_sha256": "1" * 64,
            "size_bytes": 100,
        },
        headers=headers_eng,
    )
    v1_id = v1_res.json()["id"]

    await client.post(
        f"/api/v1/models/{m_a_id}/versions",
        json={
            "version_tag": "2.0.0",
            "storage_uri": "s3://models/filter/v2.0.0/",
            "weights_checksum_sha256": "2" * 64,
            "size_bytes": 200,
        },
        headers=headers_eng,
    )

    # Transition v1 to TRAINED
    await client.patch(
        f"/api/v1/model-versions/{v1_id}/state",
        json={"target_state": "TRAINED", "reason": "trained"},
        headers=headers_eng,
    )

    # Filter versions by state=TRAINED
    trained_res = await client.get(f"/api/v1/models/{m_a_id}/versions?state=TRAINED")
    assert trained_res.status_code == 200
    assert trained_res.json()["total"] == 1
    assert trained_res.json()["items"][0]["lifecycle_state"] == "TRAINED"

    # Filter versions by state=DRAFT
    draft_res = await client.get(f"/api/v1/models/{m_a_id}/versions?state=DRAFT")
    assert draft_res.status_code == 200
    assert draft_res.json()["total"] == 1
    assert draft_res.json()["items"][0]["lifecycle_state"] == "DRAFT"


@pytest.mark.asyncio
async def test_model_and_version_not_found_errors(client: AsyncClient, seed_data: dict):
    """Test 404 responses for missing model and version IDs."""
    fake_id = str(uuid.uuid4())
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # List versions of nonexistent model -> 404
    res1 = await client.get(f"/api/v1/models/{fake_id}/versions")
    assert res1.status_code == 404

    # Post version to nonexistent model -> 404
    res2 = await client.post(
        f"/api/v1/models/{fake_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://models/missing/v1.0.0/",
            "weights_checksum_sha256": "a" * 64,
            "size_bytes": 100,
        },
        headers=headers,
    )
    assert res2.status_code == 404

    # Get nonexistent version -> 404
    res3 = await client.get(f"/api/v1/model-versions/{fake_id}")
    assert res3.status_code == 404

    # Transition nonexistent version -> 404
    res4 = await client.patch(
        f"/api/v1/model-versions/{fake_id}/state",
        json={"target_state": "TRAINED", "reason": "does not exist"},
        headers=headers,
    )
    assert res4.status_code == 404


@pytest.mark.asyncio
async def test_update_model_version_training_run_linkage(client: AsyncClient, seed_data: dict, test_db: AsyncSession):
    """Test updating model version with linked training run for provenance."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # Create model
    m_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "model-linkage-test",
            "framework": "PyTorch",
            "architecture": "TrOCR",
        },
        headers=headers,
    )
    model_id = m_res.json()["id"]

    # Create model version without training run
    v_res = await client.post(
        f"/api/v1/models/{model_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://official-models/test/1.0.0",
            "weights_checksum_sha256": "c" * 64,
            "size_bytes": 1024,
        },
        headers=headers,
    )
    assert v_res.status_code == 201
    ver_id = v_res.json()["id"]
    assert v_res.json()["training_run_id"] is None

    # Create experiment and training run
    exp = Experiment(
        project_id=seed_data["project_a_id"],
        name="test-exp-lineage",
        created_by=seed_data["engineer_id"],
    )
    test_db.add(exp)
    await test_db.flush()

    run_res = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "test-provenance-run",
            "git_repo_url": "https://git.provenancehub.local/test/repo.git",
            "git_commit_hash": "a" * 40,
            "git_branch": "main",
        },
        headers=headers,
    )
    assert run_res.status_code == 201
    tr_id = run_res.json()["id"]

    patch_res = await client.patch(
        f"/api/v1/model-versions/{ver_id}",
        json={"training_run_id": tr_id},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["training_run_id"] == tr_id

    # Verify query returns updated training_run_id
    get_res = await client.get(f"/api/v1/model-versions/{ver_id}")
    assert get_res.status_code == 200
    assert get_res.json()["training_run_id"] == tr_id


@pytest.mark.asyncio
async def test_upload_model_direct(client: AsyncClient, seed_data: dict):
    """Test direct multipart model file upload with checksum calculation and optional provenance."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # 1. Create model
    model_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": f"Direct-Upload-Model-{uuid.uuid4().hex[:6]}",
            "framework": "PyTorch",
            "architecture": "VisionEncoderDecoderModel",
            "parameter_count": 350000000,
        },
        headers=headers,
    )
    assert model_res.status_code == 201
    model_id = model_res.json()["id"]

    # 2. Upload model file stream directly
    dummy_weights = b"SAFENSOR_DUMMY_MODEL_WEIGHTS_CONTENT_12345"
    files = {"file": ("model.safetensors", dummy_weights, "application/octet-stream")}
    data = {
        "version_tag": "1.0.0",
        "parameters_count": "350000000",
        "description": "Directly uploaded Safetensors weights",
        "git_repo_url": "https://github.com/my-org/ocr-model",
        "git_commit_hash": "a" * 40,
        "git_branch": "main",
        "run_name": "direct-upload-run-1",
    }

    upload_res = await client.post(
        f"/api/v1/models/{model_id}/versions/upload",
        data=data,
        files=files,
        headers=headers,
    )
    assert upload_res.status_code == 201
    ver_json = upload_res.json()
    assert ver_json["version_tag"] == "1.0.0"
    assert ver_json["storage_uri"].startswith("s3://platform-artifacts/models/staging/")
    assert ver_json["storage_uri"].endswith("model.safetensors")
    assert ver_json["size_bytes"] == len(dummy_weights)
    assert ver_json["weights_checksum_sha256"] is not None
    assert len(ver_json["weights_checksum_sha256"]) == 64
    assert ver_json["training_run_id"] is not None


@pytest.mark.asyncio
async def test_upload_model_multi_file(client: AsyncClient, seed_data: dict):
    """Test direct multi-file model upload (e.g. weights + config + tokenizer)."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # 1. Create model entity
    model_payload = {
        "name": f"Persian-MultiFile-Model-{uuid.uuid4().hex[:6]}",
        "description": "Multi-file transformer model",
        "architecture": "VisionEncoderDecoderModel",
        "framework": "PyTorch",
        "task_type": "ocr",
        "parameter_count": 350000000,
        "project_id": str(seed_data["project_a_id"]),
    }
    model_res = await client.post("/api/v1/models", json=model_payload, headers=headers)
    assert model_res.status_code == 201
    model_id = model_res.json()["id"]

    # 2. Upload multiple files
    weights_data = b"MULTI_FILE_WEIGHTS_CONTENT"
    config_data = b'{"architectures": ["VisionEncoderDecoderModel"], "hidden_size": 768}'
    tokenizer_data = b'{"version": "1.0", "model": {"vocab": {"[PAD]": 0, "[UNK]": 1}}}'

    files = [
        ("files", ("model.safetensors", weights_data, "application/octet-stream")),
        ("files", ("config.json", config_data, "application/json")),
        ("files", ("tokenizer.json", tokenizer_data, "application/json")),
    ]
    data = {
        "version_tag": "1.0.0",
        "parameters_count": "350000000",
        "description": "Directly uploaded multi-file model",
        "git_repo_url": "https://github.com/my-org/ocr-model",
        "git_commit_hash": "b" * 40,
        "git_branch": "main",
        "run_name": "multi-file-upload-run",
    }

    upload_res = await client.post(
        f"/api/v1/models/{model_id}/versions/upload",
        data=data,
        files=files,
        headers=headers,
    )
    assert upload_res.status_code == 201
    ver_json = upload_res.json()
    assert ver_json["version_tag"] == "1.0.0"
    assert ver_json["storage_uri"].startswith("s3://platform-artifacts/models/staging/")
    assert ver_json["storage_uri"].endswith("/")
    expected_total_size = len(weights_data) + len(config_data) + len(tokenizer_data)
    assert ver_json["size_bytes"] == expected_total_size
    assert ver_json["metadata"]["file_count"] == 3
    assert len(ver_json["metadata"]["files"]) == 3
    assert ver_json["weights_checksum_sha256"] is not None
    assert ver_json["training_run_id"] is not None


@pytest.mark.asyncio
async def test_upload_model_zip_archive(client: AsyncClient, seed_data: dict):
    """Test direct zip archive upload with automatic folder extraction into sovereign storage."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    model_payload = {
        "name": f"Persian-Zip-Model-{uuid.uuid4().hex[:6]}",
        "description": "Zipped transformer model archive",
        "architecture": "VisionEncoderDecoderModel",
        "framework": "PyTorch",
        "task_type": "ocr",
        "parameter_count": 350000000,
        "project_id": str(seed_data["project_a_id"]),
    }
    model_res = await client.post("/api/v1/models", json=model_payload, headers=headers)
    assert model_res.status_code == 201
    model_id = model_res.json()["id"]

    # Build an in-memory zip archive containing multiple model files
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("model/model.safetensors", b"ZIP_EXTRACTED_WEIGHTS_BINARY_PAYLOAD")
        zf.writestr("model/config.json", b'{"vocab_size": 50000}')
        zf.writestr("model/preprocessor_config.json", b'{"do_resize": true}')

    zip_bytes = zip_buffer.getvalue()

    files = {"file": ("trocr_persian.zip", zip_bytes, "application/zip")}
    data = {
        "version_tag": "1.0.0",
        "parameters_count": "350000000",
        "description": "Zipped model upload with auto extraction",
    }

    upload_res = await client.post(
        f"/api/v1/models/{model_id}/versions/upload",
        data=data,
        files=files,
        headers=headers,
    )
    assert upload_res.status_code == 201
    ver_json = upload_res.json()
    assert ver_json["version_tag"] == "1.0.0"
    assert ver_json["storage_uri"].startswith("s3://platform-artifacts/models/staging/")
    assert ver_json["storage_uri"].endswith("/")
    assert ver_json["metadata"]["file_count"] == 3
    assert ver_json["metadata"]["is_directory"] is True
    file_paths = [f["path"] for f in ver_json["metadata"]["files"]]
    assert "model.safetensors" in file_paths
    assert "config.json" in file_paths
    assert "preprocessor_config.json" in file_paths


@pytest.mark.asyncio
async def test_upload_model_gitlab_integration(client: AsyncClient, seed_data: dict):
    """Test model version registration integrated with local GitLab CE provenance and lineage."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # 1. Create model
    model_res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": f"GitLab-OCR-Model-{uuid.uuid4().hex[:6]}",
            "framework": "PyTorch",
            "architecture": "VisionEncoderDecoderModel",
            "parameter_count": 350000000,
        },
        headers=headers,
    )
    assert model_res.status_code == 201
    model_id = model_res.json()["id"]

    # 2. Upload with GitLab repository provenance
    gitlab_repo = "http://localhost:8929/root/persian-ocr-training.git"
    gitlab_commit = "edb29f57dcc0f000df77f088afa3f247359930e3"
    files = {"file": ("pytorch_model.bin", b"DUMMY_PYTORCH_BIN_WEIGHTS", "application/octet-stream")}
    data = {
        "version_tag": "1.0.0",
        "parameters_count": "350000000",
        "description": "Integrated with local GitLab repository",
        "git_repo_url": gitlab_repo,
        "git_commit_hash": gitlab_commit,
        "git_branch": "main",
        "run_name": "gitlab-pipeline-run-001",
    }

    upload_res = await client.post(
        f"/api/v1/models/{model_id}/versions/upload",
        data=data,
        files=files,
        headers=headers,
    )
    assert upload_res.status_code == 201
    ver = upload_res.json()
    ver_id = ver["id"]
    tr_id = ver["training_run_id"]
    assert tr_id is not None

    # 3. Verify TrainingRun record has exact GitLab provenance
    run_res = await client.get(f"/api/v1/runs/{tr_id}", headers=headers)
    assert run_res.status_code == 200
    run_data = run_res.json()
    assert run_data["git_repo_url"] == gitlab_repo
    assert run_data["git_commit_hash"] == gitlab_commit
    assert run_data["git_branch"] == "main"

    # 4. Verify Lineage graph includes GitLab source code node
    lineage_res = await client.get(f"/api/v1/models/{model_id}/versions/{ver_id}/lineage", headers=headers)
    assert lineage_res.status_code == 200
    graph = lineage_res.json()
    node_ids = [n["id"] for n in graph["nodes"]]
    expected_node = f"source_code:{gitlab_repo}#{gitlab_commit}"
    assert expected_node in node_ids


@pytest.mark.asyncio
async def test_create_model_with_architecture_family_and_no_class(client: AsyncClient, seed_data: dict):
    """Registration succeeds with architecture_family and architecture_class as None."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "yolo-doclayout-v1",
        "framework": "PyTorch",
        "architecture_family": "YOLO",
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "yolo-doclayout-v1"
    assert data["architecture_family"] == "YOLO"
    assert data["architecture_class"] is None
    assert data["model_variant"] is None
    assert data["runtime_engine"] is None
    assert data["model_format"] is None
    assert data["architecture"] == "YOLO"


@pytest.mark.asyncio
async def test_create_model_architecture_family_is_required(client: AsyncClient, seed_data: dict):
    """Verify that architecture_family is required and cannot be empty whitespace."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}

    # Case 1: Missing architecture_family and architecture
    res = await client.post(
        "/api/v1/models",
        json={"project_id": str(seed_data["project_a_id"]), "name": "bad-arch-1", "framework": "PyTorch"},
        headers=headers,
    )
    assert res.status_code == 422

    # Case 2: Empty string
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "bad-arch-2",
            "framework": "PyTorch",
            "architecture_family": "",
        },
        headers=headers,
    )
    assert res.status_code == 422

    # Case 3: Whitespace only
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(seed_data["project_a_id"]),
            "name": "bad-arch-3",
            "framework": "PyTorch",
            "architecture_family": "    ",
        },
        headers=headers,
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_create_model_optional_empty_strings_become_null(client: AsyncClient, seed_data: dict):
    """Verify that optional empty/whitespace strings are sanitized to null."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "layoutlm-empty-strings",
        "framework": "PyTorch",
        "architecture_family": "LayoutLM",
        "architecture_class": "   ",
        "model_variant": "",
        "runtime_engine": "  ",
        "model_format": "",
        "description": "  ",
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["architecture_family"] == "LayoutLM"
    assert data["architecture_class"] is None
    assert data["model_variant"] is None
    assert data["runtime_engine"] is None
    assert data["model_format"] is None
    assert data["description"] is None


@pytest.mark.asyncio
async def test_create_model_full_metadata_persists_and_reads(client: AsyncClient, seed_data: dict):
    """Verify that model_variant, runtime_engine, and model_format persist and read correctly."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "doclayout-yolo11-persian",
        "description": "Persian document layout analysis detector",
        "framework": "PyTorch",
        "architecture_family": "YOLO",
        "architecture_class": "YOLO11ForObjectDetection",
        "model_variant": "DocLayout-YOLO",
        "runtime_engine": "TensorRT",
        "model_format": "TensorRT Engine",
        "parameter_count": 25000000,
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    created = res.json()
    assert created["architecture_family"] == "YOLO"
    assert created["architecture_class"] == "YOLO11ForObjectDetection"
    assert created["model_variant"] == "DocLayout-YOLO"
    assert created["runtime_engine"] == "TensorRT"
    assert created["model_format"] == "TensorRT Engine"
    assert created["architecture"] == "YOLO11ForObjectDetection"

    model_id = created["id"]
    get_res = await client.get(f"/api/v1/models/{model_id}", headers=headers)
    assert get_res.status_code == 200
    fetched = get_res.json()
    assert fetched["architecture_family"] == "YOLO"
    assert fetched["architecture_class"] == "YOLO11ForObjectDetection"
    assert fetched["model_variant"] == "DocLayout-YOLO"
    assert fetched["runtime_engine"] == "TensorRT"
    assert fetched["model_format"] == "TensorRT Engine"


@pytest.mark.asyncio
async def test_update_model_metadata(client: AsyncClient, seed_data: dict):
    """Verify that PATCH /api/v1/models/{id} updates metadata fields and synchronizes architecture."""
    # 1. Create base model
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "patch-test-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    model_id = res.json()["id"]

    # 2. Patch model
    patch_payload = {
        "architecture_family": "LayoutLM",
        "architecture_class": "LayoutLMv3ForTokenClassification",
        "model_variant": "LayoutLMv3-base",
        "runtime_engine": "vLLM",
        "model_format": "Safetensors",
    }
    patch_res = await client.patch(f"/api/v1/models/{model_id}", json=patch_payload, headers=headers)
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["architecture_family"] == "LayoutLM"
    assert patched["architecture_class"] == "LayoutLMv3ForTokenClassification"
    assert patched["model_variant"] == "LayoutLMv3-base"
    assert patched["runtime_engine"] == "vLLM"
    assert patched["model_format"] == "Safetensors"
    assert patched["architecture"] == "LayoutLMv3ForTokenClassification"


@pytest.mark.asyncio
async def test_legacy_architecture_field_fallback(client: AsyncClient, seed_data: dict):
    """Verify backward-compatibility when client submits legacy 'architecture' field."""
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "legacy-client-model",
        "framework": "PyTorch",
        "architecture": "Transformer",
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["architecture_family"] == "Transformer"
    assert data["architecture"] == "Transformer"


@pytest.mark.asyncio
async def test_create_and_update_model_card(client: AsyncClient, seed_data: dict):
    """Verify that model_card markdown content can be registered and updated via PATCH."""
    card_content = "# Laya Model\n\nMultilingual decision model.\n\n```python\nimport provenance_hub\n```"
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "laya-decision-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
        "model_card": card_content,
    }
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    created = res.json()
    assert created["model_card"] == card_content
    model_id = created["id"]

    # Verify GET retrieves the model_card
    get_res = await client.get(f"/api/v1/models/{model_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["model_card"] == card_content

    # Update model_card via PATCH
    updated_card = "# Laya v2\n\nUpdated model card with benchmark chart."
    patch_res = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": updated_card, "updated_at": get_res.json()["updated_at"]},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["model_card"] == updated_card

    # Verify update persisted
    get_res2 = await client.get(f"/api/v1/models/{model_id}", headers=headers)
    assert get_res2.status_code == 200
    assert get_res2.json()["model_card"] == updated_card


@pytest.mark.asyncio
async def test_model_card_size_limit_rejection(client: AsyncClient, seed_data: dict):
    """Verify that model_card exceeding 256,000 characters is rejected with 422."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    oversized_card = "A" * 256001

    # In ModelCreate
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "oversized-card-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
        "model_card": oversized_card,
    }
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 422

    # In ModelUpdate
    normal_payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "normal-card-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
        "model_card": "Valid card",
    }
    create_res = await client.post("/api/v1/models", json=normal_payload, headers=headers)
    assert create_res.status_code == 201
    model_id = create_res.json()["id"]

    patch_res = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": oversized_card, "updated_at": create_res.json()["updated_at"]},
        headers=headers,
    )
    assert patch_res.status_code == 422


@pytest.mark.asyncio
async def test_clear_model_card(client: AsyncClient, seed_data: dict):
    """Verify that sending empty string or None in PATCH clears the model card."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "clearable-card-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
        "model_card": "# Initial card content",
    }
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    model_id = res.json()["id"]

    # Clear with empty string
    patch_res = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": "", "updated_at": res.json()["updated_at"]},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["model_card"] is None

    # Verify persisted in database
    get_res = await client.get(f"/api/v1/models/{model_id}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["model_card"] is None

    # Reset card
    patch_res2 = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": "# Restored card", "updated_at": get_res.json()["updated_at"]},
        headers=headers,
    )
    assert patch_res2.status_code == 200
    assert patch_res2.json()["model_card"] == "# Restored card"

    # Clear with None
    patch_res3 = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": None, "updated_at": patch_res2.json()["updated_at"]},
        headers=headers,
    )
    assert patch_res3.status_code == 200
    assert patch_res3.json()["model_card"] is None


@pytest.mark.asyncio
async def test_model_list_item_excludes_model_card(client: AsyncClient, seed_data: dict):
    """Verify that listing models does not include heavy model_card in ModelListItem."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "list-check-card-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
        "model_card": "# Very heavy content",
    }
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201

    list_res = await client.get(
        f"/api/v1/models?project_id={seed_data['project_a_id']}",
        headers=headers,
    )
    assert list_res.status_code == 200
    items = list_res.json()["items"]
    assert len(items) > 0
    for item in items:
        assert "model_card" not in item


@pytest.mark.asyncio
async def test_update_model_concurrency_conflict(client: AsyncClient, seed_data: dict):
    """Verify optimistic concurrency control when updated_at is stale."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": "concurrency-test-model",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
        "model_card": "# Original Card",
    }
    res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert res.status_code == 201
    model_data = res.json()
    model_id = model_data["id"]
    initial_updated_at = model_data["updated_at"]

    # First update succeeds with matching updated_at
    update1 = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": "# First Update", "updated_at": initial_updated_at},
        headers=headers,
    )
    assert update1.status_code == 200
    new_updated_at = update1.json()["updated_at"]
    assert new_updated_at != initial_updated_at

    # Second update using the old stale updated_at fails with 409 Conflict
    conflict_res = await client.patch(
        f"/api/v1/models/{model_id}",
        json={"model_card": "# Stale Overwrite", "updated_at": initial_updated_at},
        headers=headers,
    )
    assert conflict_res.status_code == 409
    assert "modified" in conflict_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_upload_and_get_model_card_image(client: AsyncClient, seed_data: dict):
    """Verify uploading an image for a model card and retrieving it."""
    headers = {"X-User-ID": str(seed_data["engineer_id"])}
    payload = {
        "project_id": str(seed_data["project_a_id"]),
        "name": f"image-test-model-{uuid.uuid4().hex[:6]}",
        "framework": "PyTorch",
        "architecture_family": "Transformer",
    }
    create_res = await client.post("/api/v1/models", json=payload, headers=headers)
    assert create_res.status_code == 201
    model_id = create_res.json()["id"]

    # Upload valid PNG image
    img_buf = io.BytesIO()
    Image.new("RGBA", (100, 100), color="blue").save(img_buf, format="PNG")
    valid_png_data = img_buf.getvalue()
    files = {"file": ("architecture_plot.png", io.BytesIO(valid_png_data), "image/png")}

    auth_headers = {"Authorization": f"Bearer {seed_data['engineer_token']}"}
    upload_res = await client.post(
        f"/api/v1/models/{model_id}/card-images",
        files=files,
        headers=auth_headers,
    )
    assert upload_res.status_code == 201
    data = upload_res.json()
    assert "filename" in data
    assert "url" in data
    assert f"/api/v1/models/{model_id}/card-images/" in data["url"]
    filename = data["filename"]

    # Retrieve uploaded image with strict auth
    get_res = await client.get(
        f"/api/v1/models/{model_id}/card-images/{filename}",
        headers=auth_headers,
    )
    assert get_res.status_code == 200
    assert "image/" in get_res.headers.get("content-type", "")
    assert get_res.headers.get("cache-control") == "private, no-store"
    assert get_res.headers.get("x-content-type-options") == "nosniff"
    assert get_res.content == valid_png_data
