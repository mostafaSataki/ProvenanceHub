"""Unit tests for ModelService and ModelRepository data operations."""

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
    ModelLifecycleState,
    Project,
    Team,
    TeamMember,
    User,
    UserRole,
)
from services.platform_api.src.schemas.model import (
    ModelCreate,
    ModelVersionCreate,
    ModelVersionStateUpdate,
)
from services.platform_api.src.services.model_service import ModelService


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
async def test_model_service_unit_workflow(session: AsyncSession):
    """Test direct ModelService methods including error branches."""
    # Seed data
    team = Team(name="NLP Team")
    user_member = User(
        username="nlp_eng",
        email="nlp@internal.ai",
        full_name="NLP Engineer",
        role=UserRole.ML_ENGINEER,
    )
    user_outsider = User(
        username="outsider",
        email="out@internal.ai",
        full_name="Outsider",
        role=UserRole.ML_ENGINEER,
    )
    user_admin = User(
        username="admin", email="admin@internal.ai", full_name="Admin", role=UserRole.ADMIN
    )
    session.add_all([team, user_member, user_outsider, user_admin])
    await session.flush()

    member_rel = TeamMember(team_id=team.id, user_id=user_member.id, role="MEMBER")
    session.add(member_rel)
    await session.flush()

    project = Project(team_id=team.id, name="Project Alpha", created_by=user_member.id)
    session.add(project)
    await session.commit()

    service = ModelService(session)

    # 1. Non-member cannot create model -> AuthorizationError
    model_data = ModelCreate(
        project_id=project.id,
        name="alpha-model",
        framework="PyTorch",
        architecture="Transformer",
    )
    with pytest.raises(AuthorizationError):
        await service.create_model(model_data, user_outsider)

    # 2. Non-existent project -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        await service.create_model(
            ModelCreate(
                project_id=uuid.uuid4(),
                name="missing-proj-model",
                framework="PyTorch",
                architecture="Transformer",
            ),
            user_member,
        )

    # 3. Valid creation by member
    model = await service.create_model(model_data, user_member)
    assert model.id is not None
    assert model.name == "alpha-model"

    # 4. Duplicate name -> EntityAlreadyExistsError
    with pytest.raises(EntityAlreadyExistsError):
        await service.create_model(model_data, user_admin)

    # 5. Get model by ID and missing ID
    fetched = await service.get_model(model.id)
    assert fetched.id == model.id

    with pytest.raises(EntityNotFoundError):
        await service.get_model(uuid.uuid4())

    # 6. List models
    models, total = await service.list_models(project_id=project.id)
    assert total == 1
    assert len(models) == 1

    # 7. Create ModelVersion
    v_data = ModelVersionCreate(
        version_tag="1.0.0",
        storage_uri="s3://models/alpha/1.0.0/",
        weights_checksum_sha256="0" * 64,
        size_bytes=1000,
        metadata={"precision": "fp16"},
    )
    v1 = await service.create_model_version(model.id, v_data, user_member)
    assert v1.id is not None
    assert v1.version_tag == "1.0.0"

    # 8. Duplicate version tag -> EntityAlreadyExistsError
    with pytest.raises(EntityAlreadyExistsError):
        await service.create_model_version(model.id, v_data, user_member)

    # 9. Version for missing model -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        await service.create_model_version(uuid.uuid4(), v_data, user_member)

    # 10. Version with missing base version -> EntityNotFoundError
    bad_base_v_data = ModelVersionCreate(
        version_tag="1.1.0",
        base_model_version_id=uuid.uuid4(),
        storage_uri="s3://models/alpha/1.1.0/",
        weights_checksum_sha256="1" * 64,
        size_bytes=1000,
    )
    with pytest.raises(EntityNotFoundError):
        await service.create_model_version(model.id, bad_base_v_data, user_member)

    # 11. Get version by ID and missing ID
    v_fetched = await service.get_model_version(v1.id)
    assert v_fetched.id == v1.id

    with pytest.raises(EntityNotFoundError):
        await service.get_model_version(uuid.uuid4())

    # 12. List model versions
    v_list, v_total = await service.list_model_versions(model.id)
    assert v_total == 1

    with pytest.raises(EntityNotFoundError):
        await service.list_model_versions(uuid.uuid4())

    # 13. State transition: invalid transition -> StateTransitionError
    with pytest.raises(StateTransitionError):
        await service.transition_model_version_state(
            v1.id,
            ModelVersionStateUpdate(target_state=ModelLifecycleState.RELEASED),
            user_member,
        )

    # 14. Missing version transition -> EntityNotFoundError
    with pytest.raises(EntityNotFoundError):
        await service.transition_model_version_state(
            uuid.uuid4(),
            ModelVersionStateUpdate(target_state=ModelLifecycleState.TRAINED),
            user_member,
        )

    # 15. Valid transition
    transitioned = await service.transition_model_version_state(
        v1.id,
        ModelVersionStateUpdate(target_state=ModelLifecycleState.TRAINED),
        user_member,
    )
    assert transitioned.lifecycle_state == ModelLifecycleState.TRAINED
