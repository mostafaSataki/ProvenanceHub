"""Unit tests for ModelCardMedia, References, LegacyAliases models and ModelCardMediaRepository."""

import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.models import (
    Base,
    MediaState,
    Model,
    ModelCardMedia,
    ModelCardMediaReference,
    Project,
    Team,
    User,
    UserRole,
)
from services.platform_api.src.repositories.model_card_media_repository import (
    ModelCardMediaRepository,
)


@pytest_asyncio.fixture
async def test_session() -> AsyncSession:
    """Create in-memory SQLite database session with foreign keys enabled."""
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
async def seeded_model(test_session: AsyncSession) -> tuple[User, Model]:
    """Seed a test user, team, project, and model."""
    user = User(
        username="mcm_tester",
        email="mcm@test.local",
        full_name="MCM Tester",
        role=UserRole.ML_ENGINEER,
    )
    test_session.add(user)
    await test_session.flush()

    team = Team(name="NLP Research", description="NLP Research Team")
    test_session.add(team)
    await test_session.flush()

    project = Project(
        name="Persian LLM",
        team_id=team.id,
        created_by=user.id,
    )
    test_session.add(project)
    await test_session.flush()

    model = Model(
        name="llama-3-persian",
        project_id=project.id,
        owner_id=user.id,
        framework="PyTorch",
        architecture_family="LLaMA",
        model_card="# Persian LLaMA Model Card",
    )
    test_session.add(model)
    await test_session.flush()

    return user, model


@pytest.mark.asyncio
async def test_create_model_card_media_record(test_session: AsyncSession, seeded_model: tuple[User, Model]):
    """Verify persisting a valid ModelCardMedia record and reading it back."""
    user, model = seeded_model
    media_id = uuid.uuid4()
    media = ModelCardMedia(
        id=media_id,
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="benchmark_curve.png",
        content_type="image/png",
        size_bytes=102400,
        sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        width=1920,
        height=1080,
        storage_provider="rustfs",
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/{media_id}/original.png",
        state=MediaState.READY.value,
        reserved_bytes=0,
    )
    test_session.add(media)
    await test_session.commit()

    repo = ModelCardMediaRepository(test_session)
    fetched = await repo.get_by_model_and_id(model.id, media_id)
    assert fetched is not None
    assert fetched.id == media_id
    assert fetched.original_filename == "benchmark_curve.png"
    assert fetched.state == MediaState.READY.value
    assert fetched.width == 1920
    assert fetched.height == 1080
    assert fetched.size_bytes == 102400


@pytest.mark.asyncio
async def test_duplicate_storage_locator_rejected(test_session: AsyncSession, seeded_model: tuple[User, Model]):
    """Verify that duplicate (bucket, object_key) pairs violate uniqueness."""
    user, model = seeded_model
    key = f"model-card-media/{model.id}/same_key/original.png"

    m1 = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="img1.png",
        content_type="image/png",
        bucket="platform-artifacts",
        object_key=key,
        state=MediaState.READY.value,
    )
    test_session.add(m1)
    await test_session.flush()

    m2 = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="img2.png",
        content_type="image/png",
        bucket="platform-artifacts",
        object_key=key,
        state=MediaState.READY.value,
    )
    test_session.add(m2)
    with pytest.raises(IntegrityError):
        await test_session.flush()
    await test_session.rollback()


@pytest.mark.asyncio
async def test_model_deletion_restricted_when_media_exists(
    test_session: AsyncSession, seeded_model: tuple[User, Model]
):
    """Verify that deleting parent Model fails due to FK RESTRICT when media exists."""
    user, model = seeded_model
    media = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="diagram.png",
        content_type="image/png",
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/{uuid.uuid4()}/original.png",
        state=MediaState.READY.value,
    )
    test_session.add(media)
    await test_session.flush()

    # Attempting to delete the model must raise IntegrityError
    await test_session.delete(model)
    with pytest.raises(IntegrityError):
        await test_session.flush()
    await test_session.rollback()


@pytest.mark.asyncio
async def test_composite_reference_same_model_enforcement(
    test_session: AsyncSession, seeded_model: tuple[User, Model]
):
    """Verify that model_card_media_references enforces composite FK (same model_id)."""
    user, model = seeded_model

    # Create a second model
    other_model = Model(
        name="llama-3-english",
        project_id=model.project_id,
        owner_id=user.id,
        framework="PyTorch",
        architecture_family="LLaMA",
    )
    test_session.add(other_model)
    await test_session.flush()

    # Create media on first model
    media = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="model1_chart.png",
        content_type="image/png",
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/{uuid.uuid4()}/original.png",
        state=MediaState.READY.value,
    )
    test_session.add(media)
    await test_session.commit()

    # Valid same-model reference succeeds
    valid_ref = ModelCardMediaReference(
        model_id=model.id,
        media_id=media.id,
    )
    test_session.add(valid_ref)
    await test_session.flush()

    # Attempt to reference model's media from other_model must violate composite foreign key
    mismatched_ref = ModelCardMediaReference(
        model_id=other_model.id,
        media_id=media.id,
    )
    test_session.add(mismatched_ref)
    with pytest.raises(IntegrityError):
        await test_session.flush()
    await test_session.rollback()


@pytest.mark.asyncio
async def test_model_quota_usage_calculation(test_session: AsyncSession, seeded_model: tuple[User, Model]):
    """Verify get_model_quota_usage calculates active counts and stored/reserved bytes."""
    user, model = seeded_model
    repo = ModelCardMediaRepository(test_session)

    # 1. Uploading media with 10MB reserved
    m_uploading = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="large_file.png",
        content_type="image/png",
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/{uuid.uuid4()}/original.png",
        state=MediaState.UPLOADING.value,
        reserved_bytes=10 * 1024 * 1024,
    )
    # 2. Ready media with 2MB actual size
    m_ready = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="ready.png",
        content_type="image/png",
        size_bytes=2 * 1024 * 1024,
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/{uuid.uuid4()}/original.png",
        state=MediaState.READY.value,
        reserved_bytes=0,
    )
    # 3. Failed media (should NOT count toward quota)
    m_failed = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="failed.png",
        content_type="image/png",
        size_bytes=5 * 1024 * 1024,
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/{uuid.uuid4()}/original.png",
        state=MediaState.FAILED.value,
        reserved_bytes=0,
    )
    test_session.add_all([m_uploading, m_ready, m_failed])
    await test_session.flush()

    count, total_bytes = await repo.get_model_quota_usage(model.id)
    assert count == 2  # uploading + ready
    assert total_bytes == (10 * 1024 * 1024) + (2 * 1024 * 1024)


@pytest.mark.asyncio
async def test_gallery_pagination_and_usage_filter(test_session: AsyncSession, seeded_model: tuple[User, Model]):
    """Verify list_gallery with pagination, in_use flags, and usage filtering."""
    user, model = seeded_model
    repo = ModelCardMediaRepository(test_session)

    # Seed 5 ready media items
    medias = []
    for i in range(5):
        m = ModelCardMedia(
            model_id=model.id,
            uploaded_by=user.id,
            original_filename=f"chart_{i:02d}.png",
            content_type="image/png",
            size_bytes=1000 * (i + 1),
            bucket="platform-artifacts",
            object_key=f"model-card-media/{model.id}/{uuid.uuid4()}/original.png",
            state=MediaState.READY.value,
            created_at=datetime(2026, 9, 23, 10, i, 0, tzinfo=UTC),
        )
        medias.append(m)
        test_session.add(m)
    await test_session.flush()

    # Mark chart_01 and chart_03 as referenced in the card
    await repo.sync_references(model.id, {medias[1].id, medias[3].id})

    # Page 1: limit 2
    items_p1, used_ids, has_more, cursor = await repo.list_gallery(model.id, limit=2)
    assert len(items_p1) == 2
    assert has_more is True
    assert cursor is not None
    assert used_ids == {medias[1].id, medias[3].id}

    # Verify items are in descending order (chart_04, chart_03)
    assert items_p1[0].original_filename == "chart_04.png"
    assert items_p1[1].original_filename == "chart_03.png"

    # Filter usage='used'
    used_items, _, _, _ = await repo.list_gallery(model.id, usage="used")
    assert len(used_items) == 2
    assert {u.id for u in used_items} == {medias[1].id, medias[3].id}

    # Filter usage='unused'
    unused_items, _, _, _ = await repo.list_gallery(model.id, usage="unused")
    assert len(unused_items) == 3
    assert {u.id for u in unused_items} == {medias[0].id, medias[2].id, medias[4].id}

    # Search filter
    search_items, _, _, _ = await repo.list_gallery(model.id, search="02")
    assert len(search_items) == 1
    assert search_items[0].original_filename == "chart_02.png"
