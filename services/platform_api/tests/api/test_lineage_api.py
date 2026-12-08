"""Integration tests for Lineage Service and Reproducibility verification endpoints."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.approval import Approval, Promotion
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    ApprovalDecision,
    DatasetLifecycleState,
    EvaluationStatus,
    ModelLifecycleState,
    RunStatus,
    UserRole,
)
from services.platform_api.src.models.evaluation import Evaluation
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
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
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with overridden database session dependency."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def base_entities(test_db: AsyncSession) -> dict[str, Any]:
    """Seed team, project, user, and experiment."""
    team = Team(name="AI Core Team", description="Core ML team")
    test_db.add(team)
    await test_db.flush()

    user = User(
        username="lead_researcher",
        email="lead@platform.internal",
        full_name="Lead Researcher",
        role=UserRole.ML_ENGINEER,
    )
    approver = User(
        username="lead_approver",
        email="approver@platform.internal",
        full_name="Lead Approver",
        role=UserRole.APPROVER,
    )
    test_db.add_all([user, approver])
    await test_db.flush()

    member = TeamMember(team_id=team.id, user_id=user.id, role="OWNER")
    test_db.add(member)

    project = Project(
        team_id=team.id,
        name="lineage-exploration",
        description="Lineage testing project",
        created_by=user.id,
    )
    test_db.add(project)
    await test_db.flush()

    experiment = Experiment(
        project_id=project.id,
        name="llama-persian-finetuning",
        description="Fine-tuning Llama on Persian corpora",
        created_by=user.id,
    )
    test_db.add(experiment)
    await test_db.commit()

    return {
        "team": team,
        "user": user,
        "approver": approver,
        "project": project,
        "experiment": experiment,
    }


@pytest.mark.asyncio
async def test_trace_model_version_backward_complete_graph(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate full backward lineage graph traversal and reproducibility verification."""
    user = base_entities["user"]
    approver = base_entities["approver"]
    project = base_entities["project"]
    experiment = base_entities["experiment"]

    # 1. Base Model & Version
    base_model = Model(
        project_id=project.id,
        name="base-llama-3",
        framework="PyTorch",
        architecture="LlamaForCausalLM",
        parameter_count=8000000000,
        owner_id=user.id,
    )
    test_db.add(base_model)
    await test_db.flush()

    base_version = ModelVersion(
        model_id=base_model.id,
        version_tag="1.0.0",
        storage_uri="s3://models/base-llama-3/v1.0.0",
        weights_checksum_sha256="a" * 64,
        size_bytes=16000000000,
        lifecycle_state=ModelLifecycleState.RELEASED,
        is_frozen=True,
        metadata_={"is_base_model": True},
        created_by=user.id,
    )
    test_db.add(base_version)
    await test_db.flush()

    # 2. Dataset & DatasetVersion
    dataset = Dataset(
        project_id=project.id,
        name="persian-instructions-v1",
        description="Persian instruction tuning dataset",
        format="parquet",
        created_by=user.id,
    )
    test_db.add(dataset)
    await test_db.flush()

    ds_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="1.2.0",
        lakefs_repo="persian-instructions",
        lakefs_branch="main",
        lakefs_commit_id="c0ffee1234567890abcdef1234567890abcdef12",
        storage_uri="s3://datasets/persian-instructions/1.2.0",
        checksum_sha256="b" * 64,
        size_bytes=52428800,
        record_count=100000,
        lifecycle_state=DatasetLifecycleState.APPROVED,
        is_frozen=True,
        created_by=user.id,
    )
    test_db.add(ds_version)
    await test_db.flush()

    # 3. Training Run
    training_run = TrainingRun(
        experiment_id=experiment.id,
        run_name="finetune-ep3-lr2e-5",
        mlflow_run_id="mlflow-run-abc-123",
        dataset_version_id=ds_version.id,
        base_model_version_id=base_version.id,
        git_repo_url="https://git.internal/ai/persian-llm.git",
        git_commit_hash="deadbeef1234567890abcdef1234567890abcdef",
        git_branch="feature/sft-v1",
        training_config={"optimizer": "AdamW", "lr": 2e-5, "epochs": 3, "batch_size": 32},
        hyperparameters={"lora_r": 16, "lora_alpha": 32, "cutoff_len": 2048},
        metrics={"loss": 0.42, "perplexity": 1.52},
        hardware_info={"gpu": "NVIDIA H100", "count": 8},
        environment_info={"torch": "2.4.0", "transformers": "4.44.0"},
        status=RunStatus.COMPLETED,
        started_at=datetime.now(UTC),
        ended_at=datetime.now(UTC),
        created_by=user.id,
    )
    test_db.add(training_run)
    await test_db.flush()

    # 4. Fine-Tuned Model & ModelVersion
    ft_model = Model(
        project_id=project.id,
        name="persian-llama-3-chat",
        framework="PyTorch",
        architecture="LlamaForCausalLM",
        parameter_count=8000000000,
        owner_id=user.id,
    )
    test_db.add(ft_model)
    await test_db.flush()

    ft_version = ModelVersion(
        model_id=ft_model.id,
        version_tag="1.0.0",
        training_run_id=training_run.id,
        base_model_version_id=base_version.id,
        storage_uri="s3://models/persian-llama-3-chat/v1.0.0",
        weights_checksum_sha256="c" * 64,
        size_bytes=16000000000,
        lifecycle_state=ModelLifecycleState.APPROVED,
        is_frozen=True,
        metadata_={"quantization": "fp16"},
        created_by=user.id,
    )
    test_db.add(ft_version)
    await test_db.flush()

    # 5. Evaluation (with an evaluation dataset)
    eval_dataset = Dataset(
        project_id=project.id,
        name="persian-eval-benchmark",
        format="parquet",
        created_by=user.id,
    )
    test_db.add(eval_dataset)
    await test_db.flush()

    eval_ds_version = DatasetVersion(
        dataset_id=eval_dataset.id,
        version_tag="1.0.0",
        storage_uri="s3://datasets/persian-eval-benchmark/1.0.0",
        checksum_sha256="d" * 64,
        size_bytes=10485760,
        created_by=user.id,
    )
    test_db.add(eval_ds_version)
    await test_db.flush()

    evaluation = Evaluation(
        model_version_id=ft_version.id,
        eval_dataset_version_id=eval_ds_version.id,
        evaluator_id=user.id,
        eval_type="benchmark_accuracy",
        metrics={"accuracy": 0.88, "latency_ms": 42},
        thresholds={"min_accuracy": 0.85},
        status=EvaluationStatus.PASSED,
        report_artifact_uri="s3://eval-reports/persian-llama-3-chat/1.0.0/report.json",
    )
    test_db.add(evaluation)
    await test_db.flush()

    # 6. Approval
    approval = Approval(
        model_version_id=ft_version.id,
        requested_by=user.id,
        approver_id=approver.id,
        decision=ApprovalDecision.APPROVED,
        decision_notes="Passed all quality gates and benchmarks.",
        decided_at=datetime.now(UTC),
    )
    test_db.add(approval)
    await test_db.flush()

    # 7. Promotion / Deployment
    promotion = Promotion(
        model_version_id=ft_version.id,
        from_stage=ModelLifecycleState.APPROVED,
        to_stage=ModelLifecycleState.DEPLOYED,
        promoted_by=approver.id,
        notes="Promoted to production serving cluster.",
    )
    test_db.add(promotion)
    await test_db.commit()

    # Call endpoint: GET /api/v1/lineage/trace-backward/{model_version_id}
    response = await client.get(f"/api/v1/lineage/trace-backward/{ft_version.id}")
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["root_id"] == f"model_version:{ft_version.id}"
    assert data["root_type"] == "MODEL_VERSION"
    assert data["direction"] == "backward"

    # Verify node types in graph
    node_types = {node["type"] for node in data["nodes"]}
    assert "MODEL_VERSION" in node_types
    assert "TRAINING_RUN" in node_types
    assert "SOURCE_CODE" in node_types
    assert "DATASET_VERSION" in node_types
    assert "EVALUATION" in node_types
    assert "APPROVAL" in node_types
    assert "DEPLOYMENT" in node_types

    # Verify edge types in graph
    edge_types = {edge["type"] for edge in data["edges"]}
    assert "CODE_COMMITTED" in edge_types
    assert "CONSUMED_DATASET" in edge_types
    assert "PRODUCED_MODEL" in edge_types
    assert "EVALUATED_BY" in edge_types
    assert "EVALUATED_WITH" in edge_types
    assert "APPROVED_BY" in edge_types
    assert "BASE_MODEL_USED" in edge_types
    assert "PROMOTED_TO" in edge_types

    # Verify reproducibility package (TESTS.md Section 17)
    repro = data["reproducibility"]
    assert repro is not None
    assert repro["is_reproducible"] is True
    assert repro["missing_elements"] == []
    assert repro["artifact_checksum"] == "c" * 64
    assert repro["base_model"]["model_version_id"] == str(base_version.id)
    assert repro["dataset_version"]["dataset_version_id"] == str(ds_version.id)
    assert repro["dataset_commit"] == "c0ffee1234567890abcdef1234567890abcdef12"
    assert repro["git_commit"]["git_commit_hash"] == "deadbeef1234567890abcdef1234567890abcdef"
    assert repro["training_configuration"]["optimizer"] == "AdamW"
    assert repro["training_run"]["training_run_id"] == str(training_run.id)
    assert len(repro["evaluation"]) == 1
    assert repro["evaluation"][0]["status"] == "PASSED"
    assert repro["approval"]["decision"] == "APPROVED"


@pytest.mark.asyncio
async def test_models_version_lineage_endpoint(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate GET /api/v1/models/{model_id}/versions/{version_id}/lineage."""
    user = base_entities["user"]
    project = base_entities["project"]

    model = Model(
        project_id=project.id,
        name="test-lineage-model",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=user.id,
    )
    test_db.add(model)
    await test_db.flush()

    version = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://models/test/1.0.0",
        weights_checksum_sha256="e" * 64,
        size_bytes=1024,
        created_by=user.id,
    )
    test_db.add(version)
    await test_db.commit()

    url = f"/api/v1/models/{model.id}/versions/{version.id}/lineage"
    resp = await client.get(url)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["root_id"] == f"model_version:{version.id}"
    assert len(data["nodes"]) >= 1


@pytest.mark.asyncio
async def test_models_version_lineage_mismatch_404(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate 404 when version_id does not belong to specified model_id."""
    user = base_entities["user"]
    project = base_entities["project"]

    model_1 = Model(
        project_id=project.id,
        name="model-1",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=user.id,
    )
    model_2 = Model(
        project_id=project.id,
        name="model-2",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=user.id,
    )
    test_db.add_all([model_1, model_2])
    await test_db.flush()

    version = ModelVersion(
        model_id=model_1.id,
        version_tag="1.0.0",
        storage_uri="s3://models/m1/1.0.0",
        weights_checksum_sha256="f" * 64,
        size_bytes=1024,
        created_by=user.id,
    )
    test_db.add(version)
    await test_db.commit()

    # Query with model_2 ID and version of model_1
    url = f"/api/v1/models/{model_2.id}/versions/{version.id}/lineage"
    resp = await client.get(url)
    assert resp.status_code == 404
    err = resp.json()
    assert "does not belong" in err["detail"]


@pytest.mark.asyncio
async def test_reproducibility_package_missing_elements(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate reproducibility failure and missing elements listing per TESTS.md."""
    user = base_entities["user"]
    project = base_entities["project"]

    model = Model(
        project_id=project.id,
        name="incomplete-model",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=user.id,
    )
    test_db.add(model)
    await test_db.flush()

    # Draft version with no training run, no approval, no evaluation, empty checksum
    version = ModelVersion(
        model_id=model.id,
        version_tag="0.1.0",
        storage_uri="s3://models/inc/0.1.0",
        weights_checksum_sha256="",
        size_bytes=1024,
        lifecycle_state=ModelLifecycleState.DRAFT,
        created_by=user.id,
    )
    test_db.add(version)
    await test_db.commit()

    resp = await client.get(f"/api/v1/lineage/trace-backward/{version.id}")
    assert resp.status_code == 200
    data = resp.json()

    repro = data["reproducibility"]
    assert repro["is_reproducible"] is False
    assert "Base Model" in repro["missing_elements"]
    assert "Dataset Version" in repro["missing_elements"]
    assert "Dataset Commit" in repro["missing_elements"]
    assert "Git Commit" in repro["missing_elements"]
    assert "Training Configuration" in repro["missing_elements"]
    assert "Training Run" in repro["missing_elements"]
    assert "Evaluation" in repro["missing_elements"]
    assert "Artifact Checksum" in repro["missing_elements"]
    assert "Approval" in repro["missing_elements"]


@pytest.mark.asyncio
async def test_reproducibility_rejected_approval(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate that rejected approval fails reproducibility."""
    user = base_entities["user"]
    approver = base_entities["approver"]
    project = base_entities["project"]

    model = Model(
        project_id=project.id,
        name="rejected-model",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=user.id,
    )
    test_db.add(model)
    await test_db.flush()

    version = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://models/rej/1.0.0",
        weights_checksum_sha256="2" * 64,
        size_bytes=1024,
        lifecycle_state=ModelLifecycleState.REJECTED,
        metadata_={"from_scratch": True},
        created_by=user.id,
    )
    test_db.add(version)
    await test_db.flush()

    approval = Approval(
        model_version_id=version.id,
        requested_by=user.id,
        approver_id=approver.id,
        decision=ApprovalDecision.REJECTED,
        decision_notes="Failed safety review.",
    )
    test_db.add(approval)
    await test_db.commit()

    resp = await client.get(f"/api/v1/lineage/trace-backward/{version.id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["reproducibility"]["is_reproducible"] is False
    assert "Approval" in data["reproducibility"]["missing_elements"]


@pytest.mark.asyncio
async def test_trace_dataset_version_forward(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate forward lineage from DatasetVersion to downstream runs, models, and child models."""
    user = base_entities["user"]
    approver = base_entities["approver"]
    project = base_entities["project"]
    experiment = base_entities["experiment"]

    # 1. Dataset & DatasetVersion
    dataset = Dataset(
        project_id=project.id,
        name="corpus-v1",
        format="parquet",
        created_by=user.id,
    )
    test_db.add(dataset)
    await test_db.flush()

    ds_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="2.0.0",
        lakefs_repo="corpus",
        lakefs_commit_id="commit-corpus-200",
        storage_uri="s3://datasets/corpus/2.0.0",
        checksum_sha256="3" * 64,
        size_bytes=1000000,
        created_by=user.id,
    )
    test_db.add(ds_version)
    await test_db.flush()

    # 2. Downstream Training Run 1
    run1 = TrainingRun(
        experiment_id=experiment.id,
        run_name="run-model-a",
        dataset_version_id=ds_version.id,
        git_repo_url="https://git.internal/repo.git",
        git_commit_hash="c111111111111111111111111111111111111111",
        training_config={"lr": 1e-4},
        hyperparameters={},
        metrics={},
        hardware_info={},
        environment_info={},
        created_by=user.id,
    )
    test_db.add(run1)
    await test_db.flush()

    # 3. Model produced by Run 1
    model_a = Model(
        project_id=project.id,
        name="model-a",
        framework="PyTorch",
        architecture="GPT",
        owner_id=user.id,
    )
    test_db.add(model_a)
    await test_db.flush()

    model_a_version = ModelVersion(
        model_id=model_a.id,
        version_tag="1.0.0",
        training_run_id=run1.id,
        storage_uri="s3://models/a/1.0.0",
        weights_checksum_sha256="4" * 64,
        size_bytes=5000,
        created_by=user.id,
    )
    test_db.add(model_a_version)
    await test_db.flush()

    # 4. Evaluation and Approval on Model A
    evaluation = Evaluation(
        model_version_id=model_a_version.id,
        eval_dataset_version_id=ds_version.id,
        evaluator_id=user.id,
        eval_type="bench",
        metrics={"score": 0.95},
        thresholds={},
        status=EvaluationStatus.PASSED,
    )
    test_db.add(evaluation)

    approval = Approval(
        model_version_id=model_a_version.id,
        requested_by=user.id,
        approver_id=approver.id,
        decision=ApprovalDecision.APPROVED,
    )
    test_db.add(approval)

    promotion = Promotion(
        model_version_id=model_a_version.id,
        from_stage=ModelLifecycleState.APPROVED,
        to_stage=ModelLifecycleState.DEPLOYED,
        promoted_by=approver.id,
        notes="Promoted to production serving cluster.",
    )
    test_db.add(promotion)
    await test_db.flush()

    # 5. Child model derived from Model A as base
    child_model = Model(
        project_id=project.id,
        name="model-a-quantized",
        framework="PyTorch",
        architecture="GPT",
        owner_id=user.id,
    )
    test_db.add(child_model)
    await test_db.flush()

    child_version = ModelVersion(
        model_id=child_model.id,
        version_tag="1.0.0-int8",
        base_model_version_id=model_a_version.id,
        storage_uri="s3://models/a-int8/1.0.0",
        weights_checksum_sha256="5" * 64,
        size_bytes=2500,
        created_by=user.id,
    )
    test_db.add(child_version)
    await test_db.commit()

    # Call endpoint: GET /api/v1/lineage/trace-forward/{dataset_version_id}
    resp = await client.get(f"/api/v1/lineage/trace-forward/{ds_version.id}")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["root_id"] == f"dataset_version:{ds_version.id}"
    assert data["root_type"] == "DATASET_VERSION"
    assert data["direction"] == "forward"

    node_ids = {node["id"] for node in data["nodes"]}
    assert f"dataset_version:{ds_version.id}" in node_ids
    assert f"training_run:{run1.id}" in node_ids
    assert f"model_version:{model_a_version.id}" in node_ids
    assert f"evaluation:{evaluation.id}" in node_ids
    assert f"approval:{approval.id}" in node_ids
    assert f"model_version:{child_version.id}" in node_ids

    edge_types = {edge["type"] for edge in data["edges"]}
    assert "CONSUMED_DATASET" in edge_types
    assert "PRODUCED_MODEL" in edge_types
    assert "EVALUATED_BY" in edge_types
    assert "APPROVED_BY" in edge_types
    assert "DERIVED_FROM" in edge_types


@pytest.mark.asyncio
async def test_trace_dataset_version_forward_eval_only(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate forward trace when dataset version is used only as evaluation benchmark."""
    user = base_entities["user"]
    project = base_entities["project"]

    # 1. Dataset used only for evaluation
    eval_ds = Dataset(
        project_id=project.id, name="benchmark-dataset", format="parquet", created_by=user.id
    )
    test_db.add(eval_ds)
    await test_db.flush()

    eval_ds_version = DatasetVersion(
        dataset_id=eval_ds.id,
        version_tag="1.0.0",
        storage_uri="s3://datasets/bm/1.0.0",
        checksum_sha256="6" * 64,
        size_bytes=1000,
        created_by=user.id,
    )
    test_db.add(eval_ds_version)
    await test_db.flush()

    # 2. Existing Model evaluated against this dataset
    model = Model(
        project_id=project.id,
        name="model-eval-only",
        framework="PyTorch",
        architecture="BERT",
        owner_id=user.id,
    )
    test_db.add(model)
    await test_db.flush()

    version = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://models/eval-only/1.0.0",
        weights_checksum_sha256="7" * 64,
        size_bytes=1000,
        created_by=user.id,
    )
    test_db.add(version)
    await test_db.flush()

    evaluation = Evaluation(
        model_version_id=version.id,
        eval_dataset_version_id=eval_ds_version.id,
        evaluator_id=user.id,
        eval_type="benchmark_glue",
        metrics={"f1": 0.92},
        thresholds={},
        status=EvaluationStatus.PASSED,
    )
    test_db.add(evaluation)
    await test_db.commit()

    resp = await client.get(f"/api/v1/lineage/trace-forward/{eval_ds_version.id}")
    assert resp.status_code == 200
    data = resp.json()

    node_ids = {node["id"] for node in data["nodes"]}
    assert f"dataset_version:{eval_ds_version.id}" in node_ids
    assert f"evaluation:{evaluation.id}" in node_ids
    assert f"model_version:{version.id}" in node_ids

    edge_types = {edge["type"] for edge in data["edges"]}
    assert "EVALUATED_WITH" in edge_types
    assert "EVALUATED_BY" in edge_types


@pytest.mark.asyncio
async def test_trace_recursive_base_model(
    client: AsyncClient, test_db: AsyncSession, base_entities: dict[str, Any]
) -> None:
    """Validate recursive backward trace traversing upstream through a base model version."""
    user = base_entities["user"]
    project = base_entities["project"]
    experiment = base_entities["experiment"]

    # 1. Foundation Base Dataset
    base_ds = Dataset(
        project_id=project.id, name="foundation-pretrain-data", format="parquet", created_by=user.id
    )
    test_db.add(base_ds)
    await test_db.flush()

    base_ds_ver = DatasetVersion(
        dataset_id=base_ds.id,
        version_tag="1.0.0",
        storage_uri="s3://datasets/pt/1.0.0",
        checksum_sha256="8" * 64,
        size_bytes=100000,
        created_by=user.id,
    )
    test_db.add(base_ds_ver)
    await test_db.flush()

    # 2. Base Model Training Run
    base_run = TrainingRun(
        experiment_id=experiment.id,
        run_name="pretrain-run-1",
        dataset_version_id=base_ds_ver.id,
        git_repo_url="https://git.internal/pretrain.git",
        git_commit_hash="aaaa111122223333444455556666777788889999",
        training_config={"batch_size": 256},
        hyperparameters={},
        metrics={},
        hardware_info={},
        environment_info={},
        created_by=user.id,
    )
    test_db.add(base_run)
    await test_db.flush()

    # 3. Base Model
    base_model = Model(
        project_id=project.id,
        name="base-model-pt",
        framework="PyTorch",
        architecture="Llama",
        owner_id=user.id,
    )
    test_db.add(base_model)
    await test_db.flush()

    base_mv = ModelVersion(
        model_id=base_model.id,
        version_tag="1.0.0",
        training_run_id=base_run.id,
        storage_uri="s3://models/base-pt/1.0.0",
        weights_checksum_sha256="9" * 64,
        size_bytes=5000,
        created_by=user.id,
    )
    test_db.add(base_mv)
    await test_db.flush()

    # 4. Fine-Tuned Model pointing to base_mv
    ft_model = Model(
        project_id=project.id,
        name="ft-model",
        framework="PyTorch",
        architecture="Llama",
        owner_id=user.id,
    )
    test_db.add(ft_model)
    await test_db.flush()

    ft_mv = ModelVersion(
        model_id=ft_model.id,
        version_tag="1.0.0",
        base_model_version_id=base_mv.id,
        storage_uri="s3://models/ft/1.0.0",
        weights_checksum_sha256="0" * 64,
        size_bytes=5000,
        created_by=user.id,
    )
    test_db.add(ft_mv)
    await test_db.commit()

    # Query backward trace of ft_mv
    resp = await client.get(f"/api/v1/lineage/trace-backward/{ft_mv.id}")
    assert resp.status_code == 200
    data = resp.json()

    node_ids = {node["id"] for node in data["nodes"]}
    assert f"model_version:{ft_mv.id}" in node_ids
    assert f"model_version:{base_mv.id}" in node_ids
    assert f"training_run:{base_run.id}" in node_ids
    assert f"dataset_version:{base_ds_ver.id}" in node_ids


@pytest.mark.asyncio
async def test_lineage_not_found_errors(client: AsyncClient) -> None:
    """Validate RFC 7807 404 responses for non-existent entities."""
    random_id = uuid.uuid4()

    resp1 = await client.get(f"/api/v1/lineage/trace-backward/{random_id}")
    assert resp1.status_code == 404
    assert resp1.json()["title"] == "Resource Not Found"

    resp2 = await client.get(f"/api/v1/lineage/trace-forward/{random_id}")
    assert resp2.status_code == 404
    assert resp2.json()["title"] == "Resource Not Found"

    resp3 = await client.get(f"/api/v1/models/{random_id}/versions/{uuid.uuid4()}/lineage")
    assert resp3.status_code == 404
    assert resp3.json()["title"] == "Resource Not Found"
