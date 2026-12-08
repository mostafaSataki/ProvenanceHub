"""Unit and API tests for model version comparison and evaluation diff."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.exceptions import EntityNotFoundError
from services.platform_api.src.main import app
from services.platform_api.src.models.approval import Approval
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
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.model_service import ModelService


@pytest_asyncio.fixture
async def comparison_env() -> AsyncGenerator[dict[str, object], None]:
    """Seed two versions of a model with distinct metrics, hyperparams, and provenance."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        team = Team(name="Compare Team")
        user = User(
            username="comparer",
            email="comparer@provenancehub.local",
            full_name="Comparer",
            role=UserRole.ML_ENGINEER,
        )
        approver = User(
            username="cmp_approver",
            email="cmp_approver@provenancehub.local",
            full_name="Approver",
            role=UserRole.APPROVER,
        )
        session.add_all([team, user, approver])
        await session.flush()

        session.add(TeamMember(team_id=team.id, user_id=user.id, role="OWNER"))
        project = Project(team_id=team.id, name="cmp-proj", created_by=user.id)
        session.add(project)
        await session.flush()

        exp = Experiment(project_id=project.id, name="cmp-exp", created_by=user.id)
        ds = Dataset(project_id=project.id, name="cmp-ds", format="jsonl", created_by=user.id)
        session.add_all([exp, ds])
        await session.flush()

        dv1 = DatasetVersion(
            dataset_id=ds.id,
            version_tag="1.0.0",
            storage_uri="s3://datasets/cmp/v1",
            checksum_sha256="1" * 64,
            size_bytes=512,
            lakefs_commit_id="a" * 40,
            lifecycle_state=DatasetLifecycleState.VALIDATED,
            created_by=user.id,
        )
        dv2 = DatasetVersion(
            dataset_id=ds.id,
            version_tag="2.0.0",
            storage_uri="s3://datasets/cmp/v2",
            checksum_sha256="2" * 64,
            size_bytes=1024,
            lakefs_commit_id="b" * 40,
            lifecycle_state=DatasetLifecycleState.VALIDATED,
            created_by=user.id,
        )
        session.add_all([dv1, dv2])
        await session.flush()

        model = Model(
            project_id=project.id,
            name="cmp-model",
            framework="PyTorch",
            architecture="Qwen2",
            owner_id=user.id,
        )
        other_model = Model(
            project_id=project.id,
            name="other-model",
            framework="PyTorch",
            architecture="Qwen2",
            owner_id=user.id,
        )
        session.add_all([model, other_model])
        await session.flush()

        tr1 = TrainingRun(
            experiment_id=exp.id,
            run_name="run-v1",
            git_repo_url="https://git.internal/m.git",
            git_commit_hash="1" * 40,
            dataset_version_id=dv1.id,
            hyperparameters={"lr": 1e-4, "batch_size": 16},
            metrics={"train_loss": 0.45},
            status=RunStatus.COMPLETED,
            created_by=user.id,
        )
        tr2 = TrainingRun(
            experiment_id=exp.id,
            run_name="run-v2",
            git_repo_url="https://git.internal/m.git",
            git_commit_hash="2" * 40,
            dataset_version_id=dv2.id,
            hyperparameters={"lr": 5e-5, "batch_size": 16},
            metrics={"train_loss": 0.31},
            status=RunStatus.COMPLETED,
            created_by=user.id,
        )
        session.add_all([tr1, tr2])
        await session.flush()

        mv1 = ModelVersion(
            model_id=model.id,
            version_tag="1.0.0",
            training_run_id=tr1.id,
            quantization="none",
            storage_uri="s3://models/cmp/v1",
            weights_checksum_sha256="a" * 64,
            size_bytes=1000,
            lifecycle_state=ModelLifecycleState.RELEASED,
            created_by=user.id,
        )
        mv2 = ModelVersion(
            model_id=model.id,
            version_tag="1.1.0",
            training_run_id=tr2.id,
            quantization="FP8",
            storage_uri="s3://models/cmp/v2",
            weights_checksum_sha256="b" * 64,
            size_bytes=550,
            lifecycle_state=ModelLifecycleState.APPROVED,
            created_by=user.id,
        )
        other_mv = ModelVersion(
            model_id=other_model.id,
            version_tag="1.0.0",
            storage_uri="s3://models/other/v1",
            weights_checksum_sha256="c" * 64,
            lifecycle_state=ModelLifecycleState.DRAFT,
            created_by=user.id,
        )
        session.add_all([mv1, mv2, other_mv])
        await session.flush()

        ev1 = Evaluation(
            model_version_id=mv1.id,
            eval_dataset_version_id=dv1.id,
            eval_type="benchmark",
            metrics={"accuracy": 0.80},
            thresholds={"accuracy": 0.75},
            status=EvaluationStatus.PASSED,
            evaluator_id=user.id,
        )
        ev2 = Evaluation(
            model_version_id=mv2.id,
            eval_dataset_version_id=dv2.id,
            eval_type="benchmark",
            metrics={"accuracy": 0.885},
            thresholds={"accuracy": 0.75},
            status=EvaluationStatus.PASSED,
            evaluator_id=user.id,
        )
        app2 = Approval(
            model_version_id=mv2.id,
            requested_by=user.id,
            decision=ApprovalDecision.APPROVED,
            approver_id=approver.id,
            decided_at=datetime.now(UTC),
        )
        session.add_all([ev1, ev2, app2])
        await session.commit()

        token = AuthService(session).create_token_for_user(user)
        yield {
            "session": session,
            "user": user,
            "model_id": model.id,
            "mv1_id": mv1.id,
            "mv2_id": mv2.id,
            "other_mv_id": other_mv.id,
            "token": token,
        }

    await engine.dispose()


@pytest.mark.asyncio
async def test_compare_model_versions_service(comparison_env: dict[str, object]) -> None:
    """Verify metric deltas, hyperparameter diffs, and cross-model rejection."""
    session = comparison_env["session"]
    user = comparison_env["user"]
    model_id = comparison_env["model_id"]
    mv1_id = comparison_env["mv1_id"]
    mv2_id = comparison_env["mv2_id"]
    other_mv_id = comparison_env["other_mv_id"]

    assert isinstance(session, AsyncSession)
    assert isinstance(user, User)
    assert isinstance(model_id, uuid.UUID)
    assert isinstance(mv1_id, uuid.UUID)
    assert isinstance(mv2_id, uuid.UUID)
    assert isinstance(other_mv_id, uuid.UUID)

    service = ModelService(session)
    cmp_res = await service.compare_model_versions(model_id, mv1_id, mv2_id, user)

    assert cmp_res.model_name == "cmp-model"
    assert cmp_res.base.version_tag == "1.0.0"
    assert cmp_res.target.version_tag == "1.1.0"
    assert cmp_res.target.approval_decision == "APPROVED"

    deltas = {d.metric: d for d in cmp_res.metric_deltas}
    assert deltas["accuracy"].delta == pytest.approx(0.085)
    assert deltas["train_loss"].delta == pytest.approx(-0.14)

    assert cmp_res.provenance_diff.git_commit_changed is True
    assert cmp_res.provenance_diff.dataset_version_changed is True
    assert cmp_res.provenance_diff.quantization_changed is True
    assert "lr" in cmp_res.provenance_diff.hyperparameter_diffs
    assert "batch_size" not in cmp_res.provenance_diff.hyperparameter_diffs

    with pytest.raises(EntityNotFoundError):
        await service.compare_model_versions(model_id, mv1_id, other_mv_id, user)


@pytest.mark.asyncio
async def test_compare_model_versions_api_endpoint(comparison_env: dict[str, object]) -> None:
    """Verify GET /api/v1/models/{id}/compare HTTP response."""
    session = comparison_env["session"]
    model_id = comparison_env["model_id"]
    mv1_id = comparison_env["mv1_id"]
    mv2_id = comparison_env["mv2_id"]
    token = comparison_env["token"]

    assert isinstance(session, AsyncSession)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            resp = await client.get(
                f"/api/v1/models/{model_id}/compare",
                params={"base_version_id": str(mv1_id), "target_version_id": str(mv2_id)},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["model_name"] == "cmp-model"
            assert data["provenance_diff"]["checksum_changed"] is True
    finally:
        app.dependency_overrides.clear()
