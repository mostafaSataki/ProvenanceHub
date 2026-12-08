"""Unit tests for EvaluationService and ApprovalService logic."""

import uuid
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.exceptions import (
    AuthorizationError,
    EntityNotFoundError,
    StateTransitionError,
)
from services.platform_api.src.models.approval import Approval
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    ApprovalDecision,
    EvaluationStatus,
    ModelLifecycleState,
    UserRole,
)
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.approval import (
    ApprovalDecisionCreate,
    ApprovalRequestCreate,
    PromotionCreate,
)
from services.platform_api.src.schemas.evaluation import EvaluationCreate
from services.platform_api.src.services.approval_service import ApprovalService
from services.platform_api.src.services.evaluation_service import EvaluationService


@pytest_asyncio.fixture
async def test_session() -> AsyncSession:
    """Create in-memory SQLite database session with foreign key enforcement."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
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


def test_check_thresholds_logic():
    """Unit tests for static threshold evaluation engine."""
    # 1. Empty thresholds -> PASSED
    assert EvaluationService.check_thresholds({"acc": 0.9}, {}) == EvaluationStatus.PASSED

    # 2. Missing metric -> FAILED
    assert EvaluationService.check_thresholds({"acc": 0.9}, {"f1": 0.8}) == EvaluationStatus.FAILED

    # 3. Dict thresholds with min/max
    bounds = {"acc": {"min": 0.8, "max": 1.0}}
    assert EvaluationService.check_thresholds({"acc": 0.85}, bounds) == EvaluationStatus.PASSED
    assert EvaluationService.check_thresholds({"acc": 0.75}, bounds) == EvaluationStatus.FAILED
    assert EvaluationService.check_thresholds({"acc": 1.05}, bounds) == EvaluationStatus.FAILED

    # 4. Standard quality metrics (higher is better)
    assert (
        EvaluationService.check_thresholds({"accuracy": 0.95}, {"accuracy": 0.90})
        == EvaluationStatus.PASSED
    )
    assert (
        EvaluationService.check_thresholds({"accuracy": 0.85}, {"accuracy": 0.90})
        == EvaluationStatus.FAILED
    )

    # 5. Loss/error/latency metrics (lower is better)
    assert (
        EvaluationService.check_thresholds({"loss": 0.08}, {"loss": 0.10})
        == EvaluationStatus.PASSED
    )
    assert (
        EvaluationService.check_thresholds({"loss": 0.15}, {"loss": 0.10})
        == EvaluationStatus.FAILED
    )
    assert (
        EvaluationService.check_thresholds({"error_rate": 0.02}, {"error_rate": 0.05})
        == EvaluationStatus.PASSED
    )
    assert (
        EvaluationService.check_thresholds({"latency_ms": 40.0}, {"latency_ms": 50.0})
        == EvaluationStatus.PASSED
    )
    assert (
        EvaluationService.check_thresholds({"latency_ms": 60.0}, {"latency_ms": 50.0})
        == EvaluationStatus.FAILED
    )


@pytest.mark.asyncio
async def test_evaluation_service_unit_workflow(test_session: AsyncSession):
    """Unit workflow testing EvaluationService database interactions."""
    user = User(
        username="eval_lead",
        email="eval@org.ai",
        full_name="Eval Lead",
        role=UserRole.ML_ENGINEER,
    )
    team = Team(name="Eval Team")
    test_session.add_all([user, team])
    await test_session.flush()

    member = TeamMember(team_id=team.id, user_id=user.id, role="MEMBER")
    test_session.add(member)
    await test_session.flush()

    project = Project(team_id=team.id, name="NLP", created_by=user.id)
    test_session.add(project)
    await test_session.flush()

    ds = Dataset(project_id=project.id, name="benchmark", format="jsonl", created_by=user.id)
    test_session.add(ds)
    await test_session.flush()

    dv = DatasetVersion(
        dataset_id=ds.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/b/1.0.0/",
        checksum_sha256="c" * 64,
        size_bytes=1000,
        created_by=user.id,
    )
    test_session.add(dv)
    await test_session.flush()

    model = Model(
        project_id=project.id,
        name="qwen",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=user.id,
    )
    test_session.add(model)
    await test_session.flush()

    mv = ModelVersion(
        model_id=model.id,
        version_tag="0.1.0",
        storage_uri="s3://models/q/0.1.0/",
        weights_checksum_sha256="d" * 64,
        size_bytes=2000,
        lifecycle_state=ModelLifecycleState.TRAINED,
        created_by=user.id,
    )
    test_session.add(mv)
    await test_session.flush()

    service = EvaluationService(test_session)

    # 1. Missing model version -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError, match="ModelVersion with ID"):
        await service.create_evaluation(
            EvaluationCreate(
                model_version_id=uuid.uuid4(),
                eval_dataset_version_id=dv.id,
                eval_type="accuracy",
                metrics={"accuracy": 0.95},
                thresholds={"accuracy": 0.90},
            ),
            user,
        )

    # 2. Missing dataset version -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError, match="DatasetVersion with ID"):
        await service.create_evaluation(
            EvaluationCreate(
                model_version_id=mv.id,
                eval_dataset_version_id=uuid.uuid4(),
                eval_type="accuracy",
                metrics={"accuracy": 0.95},
                thresholds={"accuracy": 0.90},
            ),
            user,
        )

    # 3. Successful evaluation creation
    ev = await service.create_evaluation(
        EvaluationCreate(
            model_version_id=mv.id,
            eval_dataset_version_id=dv.id,
            eval_type="accuracy",
            metrics={"accuracy": 0.96},
            thresholds={"accuracy": 0.90},
        ),
        user,
    )
    assert ev.status == EvaluationStatus.PASSED
    assert mv.lifecycle_state == ModelLifecycleState.EVALUATED

    # 4. Get by ID & List
    fetched = await service.get_evaluation(ev.id)
    assert fetched.id == ev.id

    items, total = await service.list_evaluations(mv.id)
    assert total == 1
    assert len(items) == 1


@pytest.mark.asyncio
async def test_approval_service_unit_workflow(test_session: AsyncSession):
    """Unit workflow testing ApprovalService RBAC and transition guards."""
    admin = User(username="admin", email="a@o.ai", full_name="A", role=UserRole.ADMIN)
    approver = User(username="appr", email="app@o.ai", full_name="App", role=UserRole.APPROVER)
    eng = User(username="eng", email="e@o.ai", full_name="E", role=UserRole.ML_ENGINEER)
    team = Team(name="Lab")
    test_session.add_all([admin, approver, eng, team])
    await test_session.flush()

    m_eng = TeamMember(team_id=team.id, user_id=eng.id, role="MEMBER")
    m_app = TeamMember(team_id=team.id, user_id=approver.id, role="MEMBER")
    test_session.add_all([m_eng, m_app])
    await test_session.flush()

    project = Project(team_id=team.id, name="Vision", created_by=admin.id)
    test_session.add(project)
    await test_session.flush()

    model = Model(
        project_id=project.id,
        name="vit",
        framework="PyTorch",
        architecture="ViT",
        owner_id=eng.id,
    )
    test_session.add(model)
    await test_session.flush()

    mv = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://m/vit/1.0.0/",
        weights_checksum_sha256="e" * 64,
        size_bytes=3000,
        lifecycle_state=ModelLifecycleState.DRAFT,
        created_by=eng.id,
    )
    test_session.add(mv)
    await test_session.flush()

    service = ApprovalService(test_session)

    # 1. Request approval on non-existent model
    with pytest.raises(EntityNotFoundError, match="ModelVersion with ID"):
        await service.request_approval(
            ApprovalRequestCreate(model_version_id=uuid.uuid4()),
            eng,
        )

    # 2. Request approval on model without evaluations -> StateTransitionError
    with pytest.raises(StateTransitionError, match="No evaluations found"):
        await service.request_approval(
            ApprovalRequestCreate(model_version_id=mv.id),
            eng,
        )

    # 3. Request approval on non-existent approval ID -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError, match="Approval with ID"):
        await service.decide_approval(
            uuid.uuid4(),
            ApprovalDecisionCreate(decision=ApprovalDecision.APPROVED),
            approver,
        )

    # 4. Unauthorized user decide -> AuthorizationError
    approval = Approval(
        model_version_id=mv.id,
        requested_by=eng.id,
        decision=ApprovalDecision.PENDING,
    )
    test_session.add(approval)
    await test_session.flush()

    with pytest.raises(AuthorizationError, match="is unauthorized to approve or reject"):
        await service.decide_approval(
            approval.id,
            ApprovalDecisionCreate(decision=ApprovalDecision.APPROVED),
            eng,
        )

    # 5. Promote model not in APPROVED state -> StateTransitionError
    with pytest.raises(StateTransitionError, match="must be in APPROVED state before promotion"):
        await service.promote_model(
            mv.id,
            PromotionCreate(to_stage=ModelLifecycleState.RELEASED),
            admin,
        )
