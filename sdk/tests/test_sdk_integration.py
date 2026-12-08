"""End-to-end integration tests connecting ProvenanceHub SDK to Platform API."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
import provenance_hub
from provenance_hub.client import ProvenanceHubClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.testclient import TestClient

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.experiment import Experiment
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
async def seeded_context(test_db: AsyncSession) -> dict[str, Any]:
    """Seed base entities: team, user, project, experiment, dataset, dataset version."""
    user = User(
        username="sdk_ml_dev",
        email="mldev@platform.internal",
        full_name="ML Developer",
        role=UserRole.ML_ENGINEER,
    )
    approver = User(
        username="sdk_approver",
        email="approver@platform.internal",
        full_name="Model Approver",
        role=UserRole.APPROVER,
    )
    test_db.add_all([user, approver])
    await test_db.flush()

    team = Team(name="NLP Research", description="Research team")
    test_db.add(team)
    await test_db.flush()

    membership = TeamMember(team_id=team.id, user_id=user.id, role="OWNER")
    mem_appr = TeamMember(team_id=team.id, user_id=approver.id, role="MEMBER")
    test_db.add_all([membership, mem_appr])

    project = Project(
        team_id=team.id,
        name="persian-nlp-project",
        created_by=user.id,
    )
    test_db.add(project)
    await test_db.flush()

    experiment = Experiment(
        project_id=project.id,
        name="llama-sft-experiments",
        created_by=user.id,
    )
    test_db.add(experiment)
    await test_db.flush()

    dataset = Dataset(
        project_id=project.id,
        name="persian-instructions",
        format="parquet",
        created_by=user.id,
    )
    test_db.add(dataset)
    await test_db.flush()

    dataset_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="1.0.0",
        lakefs_repo="instructions",
        lakefs_commit_id="commit1234567890abcdef1234567890abcdef12",
        storage_uri="s3://datasets/instructions/1.0.0",
        checksum_sha256="a" * 64,
        size_bytes=10240,
        created_by=user.id,
    )
    test_db.add(dataset_version)
    await test_db.commit()

    return {
        "user": user,
        "approver": approver,
        "project": project,
        "experiment": experiment,
        "dataset_version": dataset_version,
    }


@pytest.fixture
def sdk_client(test_db: AsyncSession, seeded_context: dict[str, Any]) -> ProvenanceHubClient:
    """Synchronous ProvenanceHubClient connected to FastAPI test transport."""
    from unittest.mock import AsyncMock, MagicMock

    from services.platform_api.src.api.deps import get_mlflow_service
    from services.platform_api.src.services.mlflow_service import MLflowService

    user = seeded_context["user"]

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    mock_mlflow = MagicMock(spec=MLflowService)
    mock_mlflow.create_run = AsyncMock(return_value="mock-mlflow-run-sdk-123")
    mock_mlflow.log_parameter = AsyncMock()
    mock_mlflow.log_metric = AsyncMock()
    mock_mlflow.update_run_status = AsyncMock()
    mock_mlflow.set_tag = AsyncMock()

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_mlflow_service] = lambda: mock_mlflow
    http_client = TestClient(app=app, base_url="http://testserver")

    client = ProvenanceHubClient(
        api_url="http://testserver",
        user_id=user.id,
        http_client=http_client,
    )
    yield client
    client.close()
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_sdk_e2e_training_lifecycle(
    sdk_client: ProvenanceHubClient,
    seeded_context: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Execute complete end-to-end training and logging workflow using the SDK."""
    project = seeded_context["project"]
    experiment = seeded_context["experiment"]
    dataset_version = seeded_context["dataset_version"]

    git_hash = "abcdef1234567890abcdef1234567890abcdef12"

    # 1. Practitioner workflow with context manager
    with provenance_hub.start_run(
        run_name="sdk-e2e-run-001",
        experiment_id=experiment.id,
        project_id=project.id,
        dataset_version_id=dataset_version.id,
        git_repo_url="https://git.internal/ai/persian-nlp.git",
        git_commit_hash=git_hash,
        git_branch="feature/sft-v1",
        training_config={"optimizer": "AdamW", "lr": 2e-5},
        hyperparameters={"epochs": 3, "batch_size": 32},
        client=sdk_client,
    ) as run:
        assert run.status == "RUNNING"
        run_id = run.run_id

        # Log parameters and metrics
        provenance_hub.log_params({"warmup_steps": 100})
        m1 = provenance_hub.log_metrics({"train_loss": 0.85, "val_loss": 0.90}, step=1)
        assert m1["status"] == "RUNNING"
        assert m1["metrics"]["train_loss"] == 0.85
        m2 = provenance_hub.log_metrics({"train_loss": 0.42, "val_loss": 0.51}, step=2)
        assert m2["status"] == "RUNNING"
        assert m2["metrics"]["train_loss"] == 0.42

        # Log artifact
        checkpoint_file = tmp_path / "model_weights.bin"
        checkpoint_file.write_bytes(b"provenance_hub_mock_weights_checkpoint_payload")
        art_res = provenance_hub.log_artifact(checkpoint_file, "checkpoints/weights.bin")
        assert art_res["id"] == run_id

        # Log model
        mv_res = provenance_hub.log_model(
            model_name="persian-llama-sdk",
            version_tag="1.0.0",
            storage_uri="s3://official-models/persian-llama/1.0.0",
            weights_path=checkpoint_file,
            framework="PyTorch",
            architecture="LlamaForCausalLM",
            parameter_count=7000000000,
        )
        assert mv_res["version_tag"] == "1.0.0"
        model_version_id = mv_res["id"]

        # Transition model from DRAFT -> TRAINED
        t1 = provenance_hub.promote_model(
            model_version_id, to_stage="TRAINED", reason="Training completed."
        )
        assert t1["lifecycle_state"] == "TRAINED"

        # Log evaluation quality gate (transitions model to EVALUATED)
        eval_res = provenance_hub.log_evaluation(
            model_version_id=model_version_id,
            eval_dataset_version_id=dataset_version.id,
            eval_type="benchmark_accuracy",
            metrics={"accuracy": 0.94, "loss": 0.15},
            thresholds={"accuracy": 0.90, "loss": 0.20},
        )
        assert eval_res["status"] == "PASSED"

        # Request approval transition (enforces evaluation gate)
        appr_res = provenance_hub.request_approval(
            model_version_id, notes="Ready for approval review."
        )
        assert appr_res["lifecycle_state"] == "PENDING_APPROVAL"

        # Transition model to APPROVED by authorized approver
        approver = seeded_context["approver"]
        approver_client = ProvenanceHubClient(
            api_url=sdk_client.api_url,
            user_id=str(approver.id),
            http_client=sdk_client._client,
        )
        approver_client.transition_model_state(
            model_version_id,
            target_state="APPROVED",
            reason="Approved by governance lead",
        )

        # Publish model to official catalog via SDK (promotes to RELEASED)
        pub_res = approver_client.publish_model(
            model_version_id=model_version_id,
            notes="SDK integration test model release",
        )
        assert pub_res["to_stage"] == "RELEASED"

    # 2. Verify run status was automatically finalized to COMPLETED
    run_details = sdk_client.get_run(run_id)
    assert run_details["status"] == "COMPLETED"
    assert run_details["git_commit_hash"] == git_hash
    assert run_details["dataset_version_id"] == str(dataset_version.id)

    # 3. Verify backward lineage query through the SDK client
    lineage = sdk_client.get_lineage_trace_backward(model_version_id)
    assert lineage["root_id"] == f"model_version:{model_version_id}"

    node_types = {node["type"] for node in lineage["nodes"]}
    assert "MODEL_VERSION" in node_types
    assert "TRAINING_RUN" in node_types
    assert "DATASET_VERSION" in node_types
    assert "SOURCE_CODE" in node_types

    # Verify model properties present in lineage graph
    mv_node = next(n for n in lineage["nodes"] if n["id"] == f"model_version:{model_version_id}")
    assert mv_node["properties"]["lifecycle_state"] == "RELEASED"

    edge_types = {edge["type"] for edge in lineage["edges"]}
    assert "PRODUCED_MODEL" in edge_types
    assert "CONSUMED_DATASET" in edge_types
    assert "CODE_COMMITTED" in edge_types
