"""Unit tests for DatasetService and DatasetRepository isolated operations."""

import uuid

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
    DatasetLifecycleState,
    Project,
    Team,
    TeamMember,
    User,
    UserRole,
)
from services.platform_api.src.schemas.dataset import (
    DatasetCreate,
    DatasetVersionCreate,
    DatasetVersionStateUpdate,
)
from services.platform_api.src.services.dataset_service import DatasetService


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


@pytest.mark.asyncio
async def test_dataset_service_unit_workflow(session: AsyncSession):
    """Test direct DatasetService methods and error branches."""
    # Seed data
    team = Team(name="Analytics Team")
    user_member = User(
        username="data_eng",
        email="data@internal.ai",
        full_name="Data Engineer",
        role=UserRole.DATA_ENGINEER,
    )
    user_outsider = User(
        username="outsider",
        email="outsider@internal.ai",
        full_name="Outsider",
        role=UserRole.ML_ENGINEER,
    )
    session.add_all([team, user_member, user_outsider])
    await session.flush()

    member_rel = TeamMember(team_id=team.id, user_id=user_member.id, role="MEMBER")
    session.add(member_rel)
    await session.flush()

    project = Project(team_id=team.id, name="Data Project", created_by=user_member.id)
    session.add(project)
    await session.commit()

    service = DatasetService(session)

    # 1. Non-member cannot create dataset -> AuthorizationError
    dataset_data = DatasetCreate(
        project_id=project.id,
        name="customer-logs",
        format="parquet",
    )
    with pytest.raises(AuthorizationError):
        await service.create_dataset(dataset_data, user_outsider)

    # 2. Non-existent project -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        await service.create_dataset(
            DatasetCreate(
                project_id=uuid.uuid4(),
                name="orphan-dataset",
                format="parquet",
            ),
            user_member,
        )

    # 3. Valid creation by member
    dataset = await service.create_dataset(dataset_data, user_member)
    assert dataset.id is not None
    assert dataset.name == "customer-logs"

    # 4. Duplicate name -> EntityAlreadyExistsError
    with pytest.raises(EntityAlreadyExistsError):
        await service.create_dataset(dataset_data, user_member)

    # 5. Get dataset by ID and missing ID
    fetched = await service.get_dataset(dataset.id)
    assert fetched.id == dataset.id

    with pytest.raises(EntityNotFoundError):
        await service.get_dataset(uuid.uuid4())

    # 6. List datasets
    datasets, total = await service.list_datasets(project_id=project.id)
    assert total == 1
    assert len(datasets) == 1

    # 7. Create DatasetVersion
    v_data = DatasetVersionCreate(
        version_tag="1.0.0",
        storage_uri="s3://datasets/logs/1.0.0.parquet",
        checksum_sha256="1" * 64,
        size_bytes=5000,
    )
    v1 = await service.create_dataset_version(dataset.id, v_data, user_member)
    assert v1.id is not None
    assert v1.version_tag == "1.0.0"

    # 8. Duplicate version tag -> EntityAlreadyExistsError
    dup_tag_data = DatasetVersionCreate(
        version_tag="1.0.0",
        storage_uri="s3://datasets/logs/1.0.0.parquet",
        checksum_sha256="2" * 64,
        size_bytes=5000,
    )
    with pytest.raises(EntityAlreadyExistsError):
        await service.create_dataset_version(dataset.id, dup_tag_data, user_member)

    # 9. Duplicate checksum -> EntityAlreadyExistsError
    dup_checksum_data = DatasetVersionCreate(
        version_tag="1.0.1",
        storage_uri="s3://datasets/logs/1.0.1.parquet",
        checksum_sha256="1" * 64,
        size_bytes=5000,
    )
    with pytest.raises(EntityAlreadyExistsError):
        await service.create_dataset_version(dataset.id, dup_checksum_data, user_member)

    # 10. Version for missing dataset -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        await service.create_dataset_version(uuid.uuid4(), v_data, user_member)

    # 11. Get version by ID and missing ID
    v_fetched = await service.get_dataset_version(v1.id)
    assert v_fetched.id == v1.id

    with pytest.raises(EntityNotFoundError):
        await service.get_dataset_version(uuid.uuid4())

    # 12. List dataset versions
    v_list, v_total = await service.list_dataset_versions(dataset.id)
    assert v_total == 1

    with pytest.raises(EntityNotFoundError):
        await service.list_dataset_versions(uuid.uuid4())

    # 13. State transition: invalid transition -> StateTransitionError
    with pytest.raises(StateTransitionError):
        await service.transition_dataset_version_state(
            v1.id,
            DatasetVersionStateUpdate(target_state=DatasetLifecycleState.APPROVED),
            user_member,
        )

    # 14. Missing version transition -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        await service.transition_dataset_version_state(
            uuid.uuid4(),
            DatasetVersionStateUpdate(target_state=DatasetLifecycleState.VERSIONED),
            user_member,
        )

    # 15. Valid transition
    transitioned = await service.transition_dataset_version_state(
        v1.id,
        DatasetVersionStateUpdate(target_state=DatasetLifecycleState.VERSIONED),
        user_member,
    )
    assert transitioned.lifecycle_state == DatasetLifecycleState.VERSIONED
