"""Unit tests for TrainingRunService and ExperimentRepository isolated operations."""

import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.exceptions import (
    AuthorizationError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    StateTransitionError,
)
from services.platform_api.src.models import (
    Base,
    Dataset,
    DatasetLifecycleState,
    DatasetVersion,
    Experiment,
    Model,
    ModelLifecycleState,
    ModelVersion,
    Project,
    RunStatus,
    Team,
    TeamMember,
    User,
    UserRole,
)
from services.platform_api.src.repositories.experiment_repository import (
    ExperimentRepository,
    TrainingRunRepository,
)
from services.platform_api.src.schemas.run import (
    RunArtifactLog,
    RunMetricLog,
    RunStatusUpdate,
    TrainingRunCreate,
)
from services.platform_api.src.services.mlflow_service import MLflowService
from services.platform_api.src.services.training_run_service import TrainingRunService


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    """Create in-memory SQLite database session."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as s:
        yield s

    await engine.dispose()


class MockMLflowHandler:
    def __init__(self) -> None:
        self.run_counter = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/runs/create"):
            self.run_counter += 1
            return httpx.Response(
                200,
                json={"run": {"info": {"run_id": f"mock-run-{self.run_counter}"}}},
            )
        return httpx.Response(200, json={})


@pytest.mark.asyncio
async def test_training_run_service_unit_workflow(session: AsyncSession):
    """Test TrainingRunService business methods directly."""
    # 1. Seed teams and users
    team = Team(name="NLP Research")
    session.add(team)
    await session.flush()

    engineer = User(
        username="lead_eng",
        email="eng@internal",
        full_name="Lead Engineer",
        role=UserRole.ML_ENGINEER,
    )
    outsider = User(
        username="outsider",
        email="outsider@internal",
        full_name="Outsider",
        role=UserRole.ML_ENGINEER,
    )
    admin = User(
        username="admin",
        email="admin@internal",
        full_name="Admin",
        role=UserRole.ADMIN,
    )
    session.add_all([engineer, outsider, admin])
    await session.flush()

    membership = TeamMember(team_id=team.id, user_id=engineer.id, role="MEMBER")
    session.add(membership)
    await session.flush()

    project = Project(
        team_id=team.id,
        name="llm-project",
        created_by=engineer.id,
    )
    session.add(project)
    await session.flush()

    experiment = Experiment(
        project_id=project.id,
        name="exp-1",
        created_by=engineer.id,
    )
    session.add(experiment)
    await session.flush()

    dataset = Dataset(
        project_id=project.id,
        name="corpus",
        format="parquet",
        created_by=engineer.id,
    )
    session.add(dataset)
    await session.flush()

    dataset_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0",
        storage_uri="s3://datasets/v1.0.parquet",
        checksum_sha256="c" * 64,
        size_bytes=1000,
        record_count=10,
        lifecycle_state=DatasetLifecycleState.APPROVED,
        created_by=engineer.id,
    )
    session.add(dataset_version)
    await session.flush()

    model = Model(
        project_id=project.id,
        name="llama-persian",
        framework="PyTorch",
        architecture="LLaMA",
        owner_id=engineer.id,
    )
    session.add(model)
    await session.flush()

    model_version = ModelVersion(
        model_id=model.id,
        version_tag="v1.0.0",
        storage_uri="s3://models/llama.tar.gz",
        weights_checksum_sha256="d" * 64,
        size_bytes=2000,
        lifecycle_state=ModelLifecycleState.DRAFT,
        created_by=engineer.id,
    )
    session.add(model_version)
    await session.commit()

    # Repositories & Service setup
    exp_repo = ExperimentRepository(session)
    run_repo = TrainingRunRepository(session)

    # Test repository helper methods
    fetched_proj = await exp_repo.get_project(project.id)
    assert fetched_proj is not None and fetched_proj.id == project.id

    is_eng_member = await exp_repo.is_user_team_member(project.id, engineer.id)
    assert is_eng_member is True

    is_outsider_member = await exp_repo.is_user_team_member(project.id, outsider.id)
    assert is_outsider_member is False

    by_name = await exp_repo.get_by_project_and_name(project.id, "exp-1")
    assert by_name is not None and by_name.id == experiment.id

    handler = MockMLflowHandler()
    transport = httpx.MockTransport(handler.handle_request)
    mock_client = httpx.AsyncClient(transport=transport, base_url="http://mock-mlflow:5000")
    mlflow_service = MLflowService("http://mock-mlflow:5000", http_client=mock_client)

    service = TrainingRunService(
        session=session,
        mlflow_service=mlflow_service,
        run_repo=run_repo,
        experiment_repo=exp_repo,
    )

    # 1. Successful run creation
    create_dto = TrainingRunCreate(
        experiment_id=experiment.id,
        run_name="unit-run-01",
        dataset_version_id=dataset_version.id,
        base_model_version_id=model_version.id,
        git_repo_url="https://git.internal/repo.git",
        git_commit_hash="0" * 40,
        git_branch="develop",
        training_config={"batch_size": 16},
        hyperparameters={"lr": 5e-5},
    )
    run = await service.create_run(create_dto, engineer)
    assert run.id is not None
    assert run.mlflow_run_id == "mock-run-1"
    assert run.status == RunStatus.PENDING
    assert run.git_branch == "develop"

    # Test repository lookup by mlflow_run_id
    found_by_mlflow = await run_repo.get_by_mlflow_run_id("mock-run-1")
    assert found_by_mlflow is not None and found_by_mlflow.id == run.id

    # Test list_by_experiment on repo & service
    runs, count = await service.list_runs(experiment.id)
    assert count == 1
    assert runs[0].id == run.id

    # 2. Duplicate mlflow_run_id
    duplicate_dto = TrainingRunCreate(
        experiment_id=experiment.id,
        run_name="unit-run-dup",
        mlflow_run_id="mock-run-1",
        git_repo_url="https://git.internal/repo.git",
        git_commit_hash="1" * 40,
    )
    with pytest.raises(EntityAlreadyExistsError):
        await service.create_run(duplicate_dto, engineer)

    # 3. Unauthorized creation attempt by outsider
    with pytest.raises(AuthorizationError):
        await service.create_run(create_dto, outsider)

    # 4. Non-existent experiment
    with pytest.raises(EntityNotFoundError):
        bad_dto = TrainingRunCreate(
            experiment_id=uuid.uuid4(),
            run_name="bad-run",
            git_repo_url="https://git.internal/repo.git",
            git_commit_hash="2" * 40,
        )
        await service.create_run(bad_dto, admin)

    # 5. Non-existent dataset version
    with pytest.raises(EntityNotFoundError):
        bad_dv_dto = TrainingRunCreate(
            experiment_id=experiment.id,
            run_name="bad-dv",
            dataset_version_id=uuid.uuid4(),
            git_repo_url="https://git.internal/repo.git",
            git_commit_hash="3" * 40,
        )
        await service.create_run(bad_dv_dto, engineer)

    # 6. Non-existent model version
    with pytest.raises(EntityNotFoundError):
        bad_mv_dto = TrainingRunCreate(
            experiment_id=experiment.id,
            run_name="bad-mv",
            base_model_version_id=uuid.uuid4(),
            git_repo_url="https://git.internal/repo.git",
            git_commit_hash="4" * 40,
        )
        await service.create_run(bad_mv_dto, engineer)

    # 7. Log metrics transitions PENDING to RUNNING and sets started_at
    assert run.started_at is None
    logged_run = await service.log_metrics(
        run.id, RunMetricLog(metrics={"loss": 0.5}, step=1), engineer
    )
    assert logged_run.status == RunStatus.RUNNING
    assert logged_run.started_at is not None
    assert logged_run.metrics["loss"] == 0.5

    # 8. Log artifact
    art_run = await service.log_artifact(
        run.id,
        RunArtifactLog(
            artifact_path="checkpoints/model.pt",
            storage_uri="s3://models/model.pt",
            checksum_sha256="e" * 64,
            size_bytes=500,
        ),
        engineer,
    )
    assert len(art_run.training_config["logged_artifacts"]) == 1

    # 9. Update status to RUNNING again (idempotent, doesn't overwrite started_at)
    initial_started_at = logged_run.started_at
    await service.update_run_status(run.id, RunStatusUpdate(status=RunStatus.RUNNING), engineer)
    assert run.started_at == initial_started_at

    # 10. Update status to COMPLETED (sets ended_at)
    assert run.ended_at is None
    await service.update_run_status(run.id, RunStatusUpdate(status=RunStatus.COMPLETED), engineer)
    assert run.status == RunStatus.COMPLETED
    assert run.ended_at is not None

    # 11. StateTransitionError when trying to alter COMPLETED run
    with pytest.raises(StateTransitionError):
        await service.update_run_status(run.id, RunStatusUpdate(status=RunStatus.RUNNING), engineer)

    # 12. StateTransitionError when logging metrics on COMPLETED run
    with pytest.raises(StateTransitionError):
        await service.log_metrics(run.id, RunMetricLog(metrics={"loss": 0.1}), engineer)

    # 13. Test get_run non-existent
    with pytest.raises(EntityNotFoundError):
        await service.get_run(uuid.uuid4())
