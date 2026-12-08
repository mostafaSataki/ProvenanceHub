"""Integration and unit tests for TrainingRun service and MLflow tracking integration."""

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
    get_mlflow_service,
)
from services.platform_api.src.core.exceptions import StorageError
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    DatasetLifecycleState,
    ModelLifecycleState,
    RunStatus,
    UserRole,
)
from services.platform_api.src.models.experiment import Experiment
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.mlflow_service import MLflowService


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
    """Seed users, teams, projects, experiments, datasets, and models."""
    team_a = Team(name="NLP Lab", description="NLP group")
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
        username="lead_engineer",
        email="eng@platform.internal",
        full_name="Lead Engineer",
        role=UserRole.ML_ENGINEER,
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

    project_a = Project(
        team_id=team_a.id,
        name="persian-bert",
        description="Persian BERT experimentations",
        created_by=engineer.id,
    )
    test_db.add(project_a)
    await test_db.flush()

    experiment = Experiment(
        project_id=project_a.id,
        name="pretraining-runs",
        description="Pretraining experiments",
        created_by=engineer.id,
    )
    test_db.add(experiment)
    await test_db.flush()

    # Dataset & Version
    dataset = Dataset(
        project_id=project_a.id,
        name="persian-corpus",
        format="parquet",
        created_by=engineer.id,
    )
    test_db.add(dataset)
    await test_db.flush()

    dataset_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/persian-corpus/v1.0.0.parquet",
        checksum_sha256="a" * 64,
        size_bytes=1048576,
        record_count=10000,
        lifecycle_state=DatasetLifecycleState.APPROVED,
        created_by=engineer.id,
    )
    test_db.add(dataset_version)
    await test_db.flush()

    # Model & Version
    model = Model(
        project_id=project_a.id,
        name="bert-base-fa",
        framework="PyTorch",
        architecture="BERT",
        owner_id=engineer.id,
    )
    test_db.add(model)
    await test_db.flush()

    model_version = ModelVersion(
        model_id=model.id,
        version_tag="v0.1.0",
        storage_uri="s3://models/bert-base-fa/v0.1.0.tar.gz",
        weights_checksum_sha256="b" * 64,
        size_bytes=400000000,
        lifecycle_state=ModelLifecycleState.DRAFT,
        created_by=engineer.id,
    )
    test_db.add(model_version)
    await test_db.commit()

    return {
        "admin": admin,
        "engineer": engineer,
        "outsider": outsider,
        "project": project_a,
        "experiment": experiment,
        "dataset_version": dataset_version,
        "model_version": model_version,
    }


class MockMLflowHandler:
    """In-memory mock tracking MLflow API calls."""

    def __init__(self) -> None:
        self.created_runs: list[dict[str, Any]] = []
        self.logged_params: list[dict[str, Any]] = []
        self.logged_metrics: list[dict[str, Any]] = []
        self.set_tags: list[dict[str, Any]] = []
        self.updated_runs: list[dict[str, Any]] = []
        self.fail_mode: str | None = None

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if self.fail_mode == "500":
            return httpx.Response(500, json={"error": "Internal MLflow Error"})
        if self.fail_mode == "network_error":
            raise httpx.ConnectError("Connection refused to MLflow Tracking Server")

        data = request.read().decode("utf-8")
        import json

        body = json.loads(data) if data else {}

        if path.endswith("/runs/create"):
            run_id = f"mlflow-{uuid.uuid4().hex[:12]}"
            self.created_runs.append({"body": body, "run_id": run_id})
            return httpx.Response(
                200,
                json={
                    "run": {
                        "info": {
                            "run_id": run_id,
                            "run_uuid": run_id,
                            "experiment_id": body.get("experiment_id", "0"),
                            "status": "RUNNING",
                        }
                    }
                },
            )
        elif path.endswith("/runs/log-parameter"):
            self.logged_params.append(body)
            return httpx.Response(200, json={})
        elif path.endswith("/runs/log-metric"):
            self.logged_metrics.append(body)
            return httpx.Response(200, json={})
        elif path.endswith("/runs/set-tag"):
            self.set_tags.append(body)
            return httpx.Response(200, json={})
        elif path.endswith("/runs/update"):
            self.updated_runs.append(body)
            return httpx.Response(
                200,
                json={
                    "run_info": {
                        "run_id": body.get("run_id"),
                        "status": body.get("status"),
                    }
                },
            )

        return httpx.Response(404, json={"error": f"Path not found: {path}"})


@pytest_asyncio.fixture
def mock_mlflow() -> MockMLflowHandler:
    return MockMLflowHandler()


@pytest_asyncio.fixture
def mlflow_service(mock_mlflow: MockMLflowHandler) -> MLflowService:
    transport = httpx.MockTransport(mock_mlflow.handle_request)
    client = httpx.AsyncClient(transport=transport, base_url="http://mock-mlflow:5000")
    return MLflowService(tracking_uri="http://mock-mlflow:5000", http_client=client)


@pytest_asyncio.fixture
async def client(
    test_db: AsyncSession, mlflow_service: MLflowService
) -> AsyncGenerator[AsyncClient, None]:
    """Test client with test DB and mock MLflow service."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    def override_mlflow() -> MLflowService:
        return mlflow_service

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_mlflow_service] = override_mlflow

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

    app.dependency_overrides.clear()


# ==============================================================================
# MLflowService Unit Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_mlflow_service_direct_create_and_log(
    mlflow_service: MLflowService, mock_mlflow: MockMLflowHandler
):
    """Directly test MLflowService client wrapper operations."""
    run_id = await mlflow_service.create_run(
        experiment_name="test-exp",
        run_name="run-01",
        tags={"source": "cli"},
    )
    assert run_id.startswith("mlflow-")
    assert len(mock_mlflow.created_runs) == 1
    assert mock_mlflow.created_runs[0]["body"]["run_name"] == "run-01"

    # Log params
    await mlflow_service.log_params(
        run_id, {"lr": 0.001, "optimizer": {"type": "adamw", "weight_decay": 0.01}}
    )
    assert len(mock_mlflow.logged_params) == 3
    param_keys = {p["key"] for p in mock_mlflow.logged_params}
    assert param_keys == {"lr", "optimizer.type", "optimizer.weight_decay"}

    # Log metric
    await mlflow_service.log_metrics(run_id, {"train_loss": 0.45, "eval_loss": 0.52}, step=1)
    assert len(mock_mlflow.logged_metrics) == 2

    # Set status
    await mlflow_service.set_terminated(run_id, RunStatus.COMPLETED)
    assert len(mock_mlflow.updated_runs) == 1
    assert mock_mlflow.updated_runs[0]["status"] == "FINISHED"

    # Artifact reference
    await mlflow_service.log_artifact_reference(
        run_id, "weights/model.bin", "s3://models/weights.bin", "abc" * 21 + "a"
    )
    assert len(mock_mlflow.set_tags) >= 2


@pytest.mark.asyncio
async def test_mlflow_service_errors(mock_mlflow: MockMLflowHandler):
    """Test error handling when MLflow returns 500 or network fails."""
    mock_mlflow.fail_mode = "500"
    transport = httpx.MockTransport(mock_mlflow.handle_request)
    client = httpx.AsyncClient(transport=transport, base_url="http://mock-mlflow:5000")
    service = MLflowService(tracking_uri="http://mock-mlflow:5000", http_client=client)

    with pytest.raises(StorageError) as exc_info:
        await service.create_run("exp", "run")
    assert "MLflow run creation failed" in str(exc_info.value)

    mock_mlflow.fail_mode = "network_error"
    with pytest.raises(StorageError) as exc_info:
        await service.log_param("run_id", "key", "val")
    assert "MLflow server error logging param" in str(exc_info.value)


# ==============================================================================
# FastAPI TrainingRun Endpoints Integration Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_create_training_run_auto_mlflow_id(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Register training run without mlflow_run_id, ensuring automatic generation."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]
    dv: DatasetVersion = seed_data["dataset_version"]
    mv: ModelVersion = seed_data["model_version"]

    payload = {
        "experiment_id": str(exp.id),
        "run_name": "bert-fa-epoch-1",
        "dataset_version_id": str(dv.id),
        "base_model_version_id": str(mv.id),
        "git_repo_url": "https://git.internal/nlp/persian-bert.git",
        "git_commit_hash": "a1b2c3d4e5f678901234567890abcdef12345678",
        "git_branch": "main",
        "training_config": {"batch_size": 32, "max_seq_len": 512},
        "hyperparameters": {"learning_rate": 2e-5, "epochs": 3},
        "hardware_info": {"gpu_model": "NVIDIA A100 80GB", "gpu_count": 4},
        "environment_info": {"cuda_version": "12.2", "python_version": "3.12"},
    }

    res = await client.post(
        "/api/v1/runs",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["run_name"] == "bert-fa-epoch-1"
    assert data["status"] == "PENDING"
    assert data["mlflow_run_id"] is not None
    assert data["mlflow_run_id"].startswith("mlflow-")
    assert data["git_commit_hash"] == "a1b2c3d4e5f678901234567890abcdef12345678"

    # Verify MLflow tracking server received create and params
    assert len(mock_mlflow.created_runs) == 1
    assert mock_mlflow.created_runs[0]["body"]["run_name"] == "bert-fa-epoch-1"
    assert len(mock_mlflow.logged_params) >= 4  # hyperparameters + training_config


@pytest.mark.asyncio
async def test_create_training_run_explicit_mlflow_id(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Register training run with caller-supplied mlflow_run_id."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    custom_mlflow_id = "external-mlflow-run-999"
    payload = {
        "experiment_id": str(exp.id),
        "run_name": "bert-fa-resumed",
        "mlflow_run_id": custom_mlflow_id,
        "git_repo_url": "https://git.internal/nlp/persian-bert.git",
        "git_commit_hash": "b2c3d4e5f678901234567890abcdef1234567890",
        "hyperparameters": {"lr": 1e-4},
    }

    res = await client.post(
        "/api/v1/runs",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["mlflow_run_id"] == custom_mlflow_id
    # MLflow create_run was not called since id was provided
    assert len(mock_mlflow.created_runs) == 0

    # Attempting to register another run with the same mlflow_run_id returns 409 Conflict
    payload_conflict = dict(payload)
    payload_conflict["run_name"] = "bert-fa-conflict"
    res_conflict = await client.post(
        "/api/v1/runs",
        json=payload_conflict,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_conflict.status_code == 409
    problem = res_conflict.json()
    assert problem["title"] == "Resource Conflict"


@pytest.mark.asyncio
async def test_create_training_run_validations_and_auth(
    client: AsyncClient, seed_data: dict[str, Any]
):
    """Validate 422 for bad commit, 404 for missing entities, and 403 for unauthorized user."""
    exp: Experiment = seed_data["experiment"]
    outsider: User = seed_data["outsider"]
    admin: User = seed_data["admin"]

    base_payload = {
        "experiment_id": str(exp.id),
        "run_name": "run-validation",
        "git_repo_url": "https://git.internal/repo.git",
        "git_commit_hash": "a" * 40,
    }

    # 1. Invalid commit hash (not 40 chars hex)
    bad_commit_payload = dict(base_payload)
    bad_commit_payload["git_commit_hash"] = "short-hash"
    res = await client.post(
        "/api/v1/runs",
        json=bad_commit_payload,
        headers={"X-User-ID": str(admin.id)},
    )
    assert res.status_code == 422
    assert res.json()["title"] == "Validation Error"

    # 2. Non-existent experiment
    bad_exp_payload = dict(base_payload)
    bad_exp_payload["experiment_id"] = str(uuid.uuid4())
    res = await client.post(
        "/api/v1/runs",
        json=bad_exp_payload,
        headers={"X-User-ID": str(admin.id)},
    )
    assert res.status_code == 404
    assert res.json()["title"] == "Resource Not Found"

    # 3. Non-existent dataset version
    bad_dv_payload = dict(base_payload)
    bad_dv_payload["dataset_version_id"] = str(uuid.uuid4())
    res = await client.post(
        "/api/v1/runs",
        json=bad_dv_payload,
        headers={"X-User-ID": str(admin.id)},
    )
    assert res.status_code == 404

    # 4. Non-existent base model version
    bad_mv_payload = dict(base_payload)
    bad_mv_payload["base_model_version_id"] = str(uuid.uuid4())
    res = await client.post(
        "/api/v1/runs",
        json=bad_mv_payload,
        headers={"X-User-ID": str(admin.id)},
    )
    assert res.status_code == 404

    # 5. Outsider user denied (403)
    res = await client.post(
        "/api/v1/runs",
        json=base_payload,
        headers={"X-User-ID": str(outsider.id)},
    )
    assert res.status_code == 403
    assert res.json()["title"] == "Permission Denied"

    # 6. Admin user override succeeds (201)
    res = await client.post(
        "/api/v1/runs",
        json=base_payload,
        headers={"X-User-ID": str(admin.id)},
    )
    assert res.status_code == 201


@pytest.mark.asyncio
async def test_get_and_list_runs(client: AsyncClient, seed_data: dict[str, Any]):
    """Test getting single run and paginated listing of runs."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    # Create run
    payload = {
        "experiment_id": str(exp.id),
        "run_name": "list-test-run",
        "git_repo_url": "https://git.internal/repo.git",
        "git_commit_hash": "f" * 40,
    }
    res_create = await client.post(
        "/api/v1/runs",
        json=payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_create.status_code == 201
    run_id = res_create.json()["id"]

    # Get run by ID
    res_get = await client.get(
        f"/api/v1/runs/{run_id}",
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_get.status_code == 200
    assert res_get.json()["id"] == run_id

    # 404 for non-existent run
    res_not_found = await client.get(
        f"/api/v1/runs/{uuid.uuid4()}",
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_not_found.status_code == 404

    # List runs for experiment
    res_list = await client.get(
        f"/api/v1/experiments/{exp.id}/runs",
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_list.status_code == 200
    list_data = res_list.json()
    assert list_data["total"] >= 1
    assert any(r["id"] == run_id for r in list_data["items"])


@pytest.mark.asyncio
async def test_log_metrics_and_lifecycle_transitions(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Test logging metrics automatically transitions PENDING to RUNNING and records metrics."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    res_create = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "metrics-test-run",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "1" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_id = res_create.json()["id"]
    assert res_create.json()["status"] == "PENDING"
    assert res_create.json()["started_at"] is None

    # Log metrics step 1
    metric_payload_1 = {
        "metrics": {"loss": 0.82, "accuracy": 0.71},
        "step": 100,
        "timestamp": 1700000000000,
    }
    res_metric_1 = await client.post(
        f"/api/v1/runs/{run_id}/metrics",
        json=metric_payload_1,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_metric_1.status_code == 200, res_metric_1.text
    data_1 = res_metric_1.json()
    assert data_1["status"] == "RUNNING"
    assert data_1["started_at"] is not None
    assert data_1["metrics"]["loss"] == 0.82
    assert data_1["metrics"]["accuracy"] == 0.71

    # Log metrics step 2 (merges with existing)
    metric_payload_2 = {
        "metrics": {"loss": 0.42, "val_loss": 0.49},
        "step": 200,
    }
    res_metric_2 = await client.post(
        f"/api/v1/runs/{run_id}/metrics",
        json=metric_payload_2,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_metric_2.status_code == 200
    data_2 = res_metric_2.json()
    assert data_2["metrics"]["loss"] == 0.42
    assert data_2["metrics"]["accuracy"] == 0.71
    assert data_2["metrics"]["val_loss"] == 0.49
    assert len(mock_mlflow.logged_metrics) == 4


@pytest.mark.asyncio
async def test_log_artifact_reference(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Test logging artifact storage reference to MLflow and TrainingRun."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    res_create = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "artifact-test-run",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "2" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_id = res_create.json()["id"]

    artifact_payload = {
        "artifact_path": "checkpoints/epoch_1.pt",
        "storage_uri": "s3://artifacts/checkpoints/epoch_1.pt",
        "checksum_sha256": "c" * 64,
        "size_bytes": 1024000,
    }
    res = await client.post(
        f"/api/v1/runs/{run_id}/artifacts",
        json=artifact_payload,
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    logged = data["training_config"].get("logged_artifacts", [])
    assert len(logged) == 1
    assert logged[0]["artifact_path"] == "checkpoints/epoch_1.pt"
    assert logged[0]["checksum_sha256"] == "c" * 64

    # MLflow tag set
    assert len(mock_mlflow.set_tags) >= 2


@pytest.mark.asyncio
async def test_run_status_updates_and_preservation(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Test updating status, syncing to MLflow, and ensuring terminal states are preserved."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    # 1. Test COMPLETED run preservation
    res_1 = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "run-to-complete",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "3" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_1_id = res_1.json()["id"]

    # Transition to COMPLETED
    res_comp = await client.patch(
        f"/api/v1/runs/{run_1_id}/status",
        json={"status": "COMPLETED"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_comp.status_code == 200
    assert res_comp.json()["status"] == "COMPLETED"
    assert res_comp.json()["ended_at"] is not None
    assert mock_mlflow.updated_runs[-1]["status"] == "FINISHED"

    # Attempt to change COMPLETED run back to RUNNING or FAILED (must fail 400)
    res_revert = await client.patch(
        f"/api/v1/runs/{run_1_id}/status",
        json={"status": "RUNNING"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_revert.status_code == 400
    assert res_revert.json()["title"] == "Invalid State Transition"

    # Attempt to log metrics to COMPLETED run (must fail 400)
    res_metrics_on_completed = await client.post(
        f"/api/v1/runs/{run_1_id}/metrics",
        json={"metrics": {"loss": 0.1}},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_metrics_on_completed.status_code == 400

    # 2. Test FAILED run preservation with error message
    res_2 = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "run-to-fail",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "4" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_2_id = res_2.json()["id"]

    res_fail = await client.patch(
        f"/api/v1/runs/{run_2_id}/status",
        json={"status": "FAILED", "error_message": "CUDA out of memory"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_fail.status_code == 200
    assert res_fail.json()["status"] == "FAILED"
    assert res_fail.json()["environment_info"].get("error_message") == "CUDA out of memory"
    assert mock_mlflow.updated_runs[-1]["status"] == "FAILED"

    # Cannot alter FAILED run
    res_fail_revert = await client.patch(
        f"/api/v1/runs/{run_2_id}/status",
        json={"status": "COMPLETED"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_fail_revert.status_code == 400

    # 3. Test KILLED run preservation
    res_3 = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "run-to-kill",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "5" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_3_id = res_3.json()["id"]

    res_kill = await client.patch(
        f"/api/v1/runs/{run_3_id}/status",
        json={"status": "KILLED"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_kill.status_code == 200
    assert res_kill.json()["status"] == "KILLED"
    assert mock_mlflow.updated_runs[-1]["status"] == "KILLED"

    # Cannot alter KILLED run
    res_kill_revert = await client.patch(
        f"/api/v1/runs/{run_3_id}/status",
        json={"status": "RUNNING"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_kill_revert.status_code == 400


@pytest.mark.asyncio
async def test_run_mutations_auth_and_not_found(client: AsyncClient, seed_data: dict[str, Any]):
    """Ensure non-existent run operations return 404 and unauthorized users return 403."""
    eng: User = seed_data["engineer"]
    outsider: User = seed_data["outsider"]
    exp: Experiment = seed_data["experiment"]

    # Create a valid run by engineer
    res_create = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "auth-test-run",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "9" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_id = res_create.json()["id"]

    random_id = str(uuid.uuid4())

    # 404 on non-existent runs
    res_404_metric = await client.post(
        f"/api/v1/runs/{random_id}/metrics",
        json={"metrics": {"accuracy": 0.9}},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_404_metric.status_code == 404

    res_404_artifact = await client.post(
        f"/api/v1/runs/{random_id}/artifacts",
        json={"artifact_path": "a.txt", "storage_uri": "s3://b/a.txt"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_404_artifact.status_code == 404

    res_404_status = await client.patch(
        f"/api/v1/runs/{random_id}/status",
        json={"status": "RUNNING"},
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_404_status.status_code == 404

    # 403 on outsider attempts
    res_403_metric = await client.post(
        f"/api/v1/runs/{run_id}/metrics",
        json={"metrics": {"accuracy": 0.9}},
        headers={"X-User-ID": str(outsider.id)},
    )
    assert res_403_metric.status_code == 403

    res_403_artifact = await client.post(
        f"/api/v1/runs/{run_id}/artifacts",
        json={"artifact_path": "a.txt", "storage_uri": "s3://b/a.txt"},
        headers={"X-User-ID": str(outsider.id)},
    )
    assert res_403_artifact.status_code == 403

    res_403_status = await client.patch(
        f"/api/v1/runs/{run_id}/status",
        json={"status": "COMPLETED"},
        headers={"X-User-ID": str(outsider.id)},
    )
    assert res_403_status.status_code == 403


@pytest.mark.asyncio
async def test_mlflow_failure_propagation(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Verify that MLflow service communication failures return RFC 7807 STORAGE_ERROR (500)."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    mock_mlflow.fail_mode = "500"

    res = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "fail-mlflow-run",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "8" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    assert res.status_code == 500
    problem = res.json()
    assert problem["title"] == "Storage Operation Error"
    assert "MLflow" in problem["detail"]


@pytest.mark.asyncio
async def test_list_runs_filter_by_status(client: AsyncClient, seed_data: dict[str, Any]):
    """Test filtering runs by status query param in GET /experiments/{id}/runs."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    # Create run 1 (remains PENDING)
    await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "run-pending",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "7" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )

    # Create run 2 and set to COMPLETED
    res_2 = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "run-completed",
            "git_repo_url": "https://git.internal/repo.git",
            "git_commit_hash": "6" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    run_2_id = res_2.json()["id"]
    await client.patch(
        f"/api/v1/runs/{run_2_id}/status",
        json={"status": "COMPLETED"},
        headers={"X-User-ID": str(eng.id)},
    )

    # Query status=PENDING
    res_pending = await client.get(
        f"/api/v1/experiments/{exp.id}/runs?status=PENDING",
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_pending.status_code == 200
    items_pending = res_pending.json()["items"]
    assert len(items_pending) >= 1
    assert all(r["status"] == "PENDING" for r in items_pending)

    # Query status=COMPLETED
    res_comp = await client.get(
        f"/api/v1/experiments/{exp.id}/runs?status=COMPLETED",
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_comp.status_code == 200
    items_comp = res_comp.json()["items"]
    assert len(items_comp) >= 1
    assert all(r["status"] == "COMPLETED" for r in items_comp)


@pytest.mark.asyncio
async def test_external_training_telemetry_accuracy_history(
    client: AsyncClient, seed_data: dict[str, Any], mock_mlflow: MockMLflowHandler
):
    """Test external training streaming multi-step loss, accuracy, and history tracking."""
    eng: User = seed_data["engineer"]
    exp: Experiment = seed_data["experiment"]

    res_create = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "remote-worker-streaming-test",
            "git_repo_url": "https://git.internal/remote-nlp.git",
            "git_commit_hash": "a" * 40,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_create.status_code == 201
    run_id = res_create.json()["id"]

    # Stream step 1
    await client.post(
        f"/api/v1/runs/{run_id}/metrics",
        json={
            "metrics": {"loss": 2.45, "accuracy": 0.48, "val_loss": 2.60, "val_accuracy": 0.44},
            "step": 1,
            "timestamp": 1710000001000,
        },
        headers={"X-User-ID": str(eng.id)},
    )

    # Stream step 2
    res_step2 = await client.post(
        f"/api/v1/runs/{run_id}/metrics",
        json={
            "metrics": {"loss": 1.15, "accuracy": 0.76, "val_loss": 1.30, "val_accuracy": 0.72},
            "step": 2,
            "timestamp": 1710000002000,
        },
        headers={"X-User-ID": str(eng.id)},
    )
    assert res_step2.status_code == 200
    metrics = res_step2.json()["metrics"]

    assert metrics["current_loss"] == 1.15
    assert metrics["best_loss"] == 1.15
    assert metrics["current_accuracy"] == 0.76
    assert metrics["best_accuracy"] == 0.76
    assert metrics["current_step"] == 2
    assert "history" in metrics
    assert len(metrics["history"]) == 2
    assert metrics["history"][0]["step"] == 1
    assert metrics["history"][0]["accuracy"] == 0.48
    assert metrics["history"][1]["step"] == 2
    assert metrics["history"][1]["loss"] == 1.15

