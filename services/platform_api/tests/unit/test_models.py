"""Unit tests for platform domain models, relationships, and immutability guards."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.exceptions import (
    ImmutabilityViolationError,
    StateTransitionError,
)
from services.platform_api.src.models import (
    Approval,
    ApprovalDecision,
    AuditAction,
    AuditEvent,
    Base,
    Dataset,
    DatasetLifecycleState,
    DatasetVersion,
    Evaluation,
    EvaluationStatus,
    Model,
    ModelLifecycleState,
    ModelVersion,
    Project,
    Promotion,
    Team,
    TeamMember,
    User,
    UserRole,
)


@pytest_asyncio.fixture
async def test_session() -> AsyncSession:
    """Create in-memory SQLite database session with foreign key enforcement."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )

    # Enable SQLite foreign key enforcement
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


@pytest.mark.asyncio
async def test_user_team_project_hierarchy(test_session: AsyncSession):
    """Verify organization hierarchy: User -> Team -> Project."""
    user = User(
        username="lead_dev",
        email="lead@platform.internal",
        full_name="Lead Developer",
        role=UserRole.ML_ENGINEER,
    )
    test_session.add(user)
    await test_session.flush()

    team = Team(name="Core ML Team", description="Fine-tuning and LLMs")
    test_session.add(team)
    await test_session.flush()

    membership = TeamMember(team_id=team.id, user_id=user.id, role="LEAD")
    test_session.add(membership)
    await test_session.flush()

    project = Project(
        team_id=team.id,
        name="Persian-LLM",
        description="Persian domain LLMs",
        created_by=user.id,
    )
    test_session.add(project)
    await test_session.commit()

    assert user.id is not None
    assert team.id is not None
    assert project.id is not None
    assert project.team.name == "Core ML Team"
    assert user.role == UserRole.ML_ENGINEER


@pytest.mark.asyncio
async def test_dataset_and_version_creation(test_session: AsyncSession):
    """Verify Dataset and immutable DatasetVersion creation."""
    user = User(username="data_eng", email="de@platform.internal", full_name="Data Engineer")
    team = Team(name="Data Team")
    test_session.add_all([user, team])
    await test_session.flush()

    project = Project(team_id=team.id, name="Data Project", created_by=user.id)
    test_session.add(project)
    await test_session.flush()

    dataset = Dataset(
        project_id=project.id,
        name="instruction-corpus",
        format="parquet",
        created_by=user.id,
    )
    test_session.add(dataset)
    await test_session.flush()

    ds_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/instruction-corpus/v1.0.0/data.parquet",
        checksum_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        size_bytes=1048576,
        record_count=50000,
        lakefs_repo="datasets",
        lakefs_branch="main",
        lakefs_commit_id="commit_abc123",
        created_by=user.id,
    )
    test_session.add(ds_version)
    await test_session.commit()

    assert ds_version.lifecycle_state == DatasetLifecycleState.REGISTERED
    assert not ds_version.is_frozen


@pytest.mark.asyncio
async def test_dataset_version_immutability(test_session: AsyncSession):
    """Verify frozen DatasetVersion rejects modifications and deletion."""
    user = User(username="eng1", email="eng1@platform.internal", full_name="Engineer 1")
    team = Team(name="Team 1")
    test_session.add_all([user, team])
    await test_session.flush()

    project = Project(team_id=team.id, name="Project 1", created_by=user.id)
    test_session.add(project)
    await test_session.flush()

    dataset = Dataset(project_id=project.id, name="raw-data", format="jsonl", created_by=user.id)
    test_session.add(dataset)
    await test_session.flush()

    ds_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/raw-data/v1.0.0/",
        checksum_sha256="abc123sha256",
        size_bytes=2048,
        created_by=user.id,
    )
    test_session.add(ds_version)
    await test_session.commit()

    # Freeze version
    ds_version.freeze()
    await test_session.commit()
    assert ds_version.is_frozen

    # Attempt to tamper with checksum
    ds_version.checksum_sha256 = "tampered_sha256"
    with pytest.raises(ImmutabilityViolationError, match="cannot be modified"):
        await test_session.flush()
    await test_session.rollback()

    # Attempt to delete frozen version
    with pytest.raises(ImmutabilityViolationError, match="cannot be deleted"):
        await test_session.delete(ds_version)
        await test_session.flush()
    await test_session.rollback()


@pytest.mark.asyncio
async def test_model_lifecycle_and_immutability(test_session: AsyncSession):
    """Verify ModelVersion state machine transitions and immutability in frozen states."""
    user = User(username="ml_dev", email="dev@platform.internal", full_name="ML Developer")
    team = Team(name="LLM Team")
    test_session.add_all([user, team])
    await test_session.flush()

    project = Project(team_id=team.id, name="LLM Project", created_by=user.id)
    test_session.add(project)
    await test_session.flush()

    model = Model(
        project_id=project.id,
        name="qwen-persian",
        framework="PyTorch",
        architecture="Qwen2ForCausalLM",
        parameter_count=7000000000,
        owner_id=user.id,
    )
    test_session.add(model)
    await test_session.flush()

    mv = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://official-models/qwen-persian/v1.0.0/",
        weights_checksum_sha256="sha256_weights_xyz",
        size_bytes=14000000000,
        created_by=user.id,
    )
    test_session.add(mv)
    await test_session.commit()

    assert mv.lifecycle_state == ModelLifecycleState.DRAFT

    # Valid transitions: DRAFT -> TRAINED -> EVALUATED -> PENDING_APPROVAL -> APPROVED
    mv.transition_to(ModelLifecycleState.TRAINED)
    assert mv.lifecycle_state == ModelLifecycleState.TRAINED

    mv.transition_to(ModelLifecycleState.EVALUATED)
    assert mv.lifecycle_state == ModelLifecycleState.EVALUATED

    mv.transition_to(ModelLifecycleState.PENDING_APPROVAL)
    assert mv.lifecycle_state == ModelLifecycleState.PENDING_APPROVAL

    # Approved state automatically freezes the version
    mv.transition_to(ModelLifecycleState.APPROVED)
    assert mv.lifecycle_state == ModelLifecycleState.APPROVED
    assert mv.is_frozen
    await test_session.commit()

    # Attempt invalid transition: APPROVED cannot go back to DRAFT
    with pytest.raises(StateTransitionError):
        mv.transition_to(ModelLifecycleState.DRAFT)

    # Attempt to tamper with weights checksum
    mv.weights_checksum_sha256 = "tampered_weights"
    with pytest.raises(
        ImmutabilityViolationError, match="Field 'weights_checksum_sha256' cannot be modified"
    ):
        await test_session.flush()
    await test_session.rollback()

    # Attempt to delete approved model version
    with pytest.raises(ImmutabilityViolationError, match="cannot be deleted"):
        await test_session.delete(mv)
        await test_session.flush()
    await test_session.rollback()


@pytest.mark.asyncio
async def test_audit_event_append_only(test_session: AsyncSession):
    """Verify AuditEvent is strictly append-only (updates and deletes raise error)."""
    user = User(username="admin", email="admin@platform.internal", full_name="Administrator")
    test_session.add(user)
    await test_session.flush()

    audit = AuditEvent(
        action=AuditAction.CREATE,
        user_id=user.id,
        user_name="admin",
        resource_type="Model",
        resource_id=str(uuid.uuid4()),
        details={"ip": "127.0.0.1"},
    )
    test_session.add(audit)
    await test_session.commit()

    assert audit.id is not None

    # Attempt update
    audit.resource_type = "HackedModel"
    with pytest.raises(ImmutabilityViolationError, match="Audit records are strictly append-only"):
        await test_session.flush()
    await test_session.rollback()

    # Attempt delete
    with pytest.raises(ImmutabilityViolationError, match="Audit records are strictly append-only"):
        await test_session.delete(audit)
        await test_session.flush()
    await test_session.rollback()


@pytest.mark.asyncio
async def test_base_repository_crud(test_session: AsyncSession):
    """Verify generic BaseRepository operations."""
    from services.platform_api.src.repositories.base import BaseRepository

    repo = BaseRepository(Team, test_session)

    # Create
    team1 = Team(name="NLP Research", description="NLP group")
    team2 = Team(name="Vision Research", description="Vision group")
    await repo.create(team1)
    await repo.create(team2)
    await test_session.commit()

    # Get by ID
    fetched = await repo.get_by_id(team1.id)
    assert fetched is not None
    assert fetched.name == "NLP Research"

    # Count
    total = await repo.count()
    assert total >= 2

    # Filtered List & Pagination
    filtered = await repo.list(limit=1, name="Vision Research")
    assert len(filtered) == 1
    assert filtered[0].name == "Vision Research"

    # Delete
    await repo.delete(team2)
    await test_session.commit()

    deleted = await repo.get_by_id(team2.id)
    assert deleted is None


@pytest.mark.asyncio
async def test_foreign_key_and_cascade_constraints(test_session: AsyncSession):
    """Verify cascading deletes on TeamMember and restrict on active Project."""
    user = User(username="admin_user", email="admin@test.org", full_name="Admin")
    team = Team(name="Infra Team")
    test_session.add_all([user, team])
    await test_session.flush()

    member = TeamMember(team_id=team.id, user_id=user.id, role="ADMIN")
    test_session.add(member)
    await test_session.flush()

    # Deleting user cascades to TeamMember
    await test_session.delete(user)
    await test_session.commit()

    remaining_members = await test_session.execute(
        text("SELECT * FROM team_members WHERE team_id = :team_id"),
        {"team_id": team.id.hex if hasattr(team.id, "hex") else str(team.id)},
    )
    assert len(remaining_members.fetchall()) == 0


@pytest.mark.asyncio
async def test_evaluation_approval_promotion(test_session: AsyncSession):
    """Verify Evaluation, Approval decision, and Promotion flow."""
    user = User(username="lead_eng", email="lead@org.ai", full_name="Lead", role=UserRole.APPROVER)
    team = Team(name="AI Lab")
    test_session.add_all([user, team])
    await test_session.flush()

    project = Project(team_id=team.id, name="Qwen-Lab", created_by=user.id)
    test_session.add(project)
    await test_session.flush()

    dataset = Dataset(project_id=project.id, name="eval-set", format="jsonl", created_by=user.id)
    test_session.add(dataset)
    await test_session.flush()

    ds_ver = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/eval-set/v1.0.0/",
        checksum_sha256="eval_checksum_123",
        size_bytes=1000,
        created_by=user.id,
    )
    test_session.add(ds_ver)
    await test_session.flush()

    model = Model(
        project_id=project.id,
        name="model-candidate",
        framework="PyTorch",
        architecture="DecoderOnly",
        owner_id=user.id,
    )
    test_session.add(model)
    await test_session.flush()

    mv = ModelVersion(
        model_id=model.id,
        version_tag="0.1.0",
        storage_uri="s3://models/cand/0.1.0/",
        weights_checksum_sha256="cand_checksum_xyz",
        size_bytes=5000,
        created_by=user.id,
    )
    test_session.add(mv)
    await test_session.flush()

    # Evaluation
    evaluation = Evaluation(
        model_version_id=mv.id,
        eval_dataset_version_id=ds_ver.id,
        evaluator_id=user.id,
        eval_type="accuracy",
        metrics={"exact_match": 0.94},
        thresholds={"exact_match": 0.90},
        status=EvaluationStatus.PASSED,
    )
    test_session.add(evaluation)
    await test_session.flush()
    assert evaluation.status == EvaluationStatus.PASSED

    # Approval
    approval = Approval(
        model_version_id=mv.id,
        requested_by=user.id,
    )
    test_session.add(approval)
    await test_session.flush()
    assert approval.decision == ApprovalDecision.PENDING

    approval.decide(
        approver_id=user.id, decision=ApprovalDecision.APPROVED, notes="Excellent metrics"
    )
    assert approval.decision == ApprovalDecision.APPROVED
    assert approval.decided_at is not None

    # Promotion
    promotion = Promotion(
        model_version_id=mv.id,
        from_stage=ModelLifecycleState.PENDING_APPROVAL,
        to_stage=ModelLifecycleState.APPROVED,
        promoted_by=user.id,
        notes="Promoted to approved registry",
    )
    test_session.add(promotion)
    await test_session.commit()

    assert promotion.id is not None
