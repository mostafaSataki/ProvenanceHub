"""Unit tests for ModelCardMarkdownService AST parsing and reference validation."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.exceptions import InvalidMediaReferenceError
from services.platform_api.src.models import Base
from services.platform_api.src.models.enums import MediaState
from services.platform_api.src.models.model import Model
from services.platform_api.src.models.model_card_media import (
    ModelCardMedia,
    ModelCardMediaLegacyAlias,
)
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team
from services.platform_api.src.models.user import User
from services.platform_api.src.services.model_card_markdown_service import (
    ModelCardMarkdownService,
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


@pytest.mark.asyncio
async def test_markdown_ast_parser_ignores_code_blocks_and_fences(test_session: AsyncSession) -> None:
    service = ModelCardMarkdownService(test_session)
    markdown = """
# Model Documentation

Here is an example in inline code: `![Example Image](https://example.com/bad.png)`

And here is a code block:
```markdown
![Block Image](/api/v1/models/bad/media/bad/content)
```

No actual images here!
"""
    sources = service.extract_image_sources(markdown)
    assert len(sources) == 0


@pytest.mark.asyncio
async def test_markdown_ast_parser_detects_and_rejects_raw_html(test_session: AsyncSession) -> None:
    service = ModelCardMarkdownService(test_session)
    bad_markdowns = [
        '<img src="https://example.com/evil.png" />',
        '<div><picture><source srcset="evil.webp"><img src="evil.png"></picture></div>',
        '<IMG SRC="/api/v1/models/123/media/456/content">',
    ]
    for bad_md in bad_markdowns:
        with pytest.raises(InvalidMediaReferenceError) as exc_info:
            service.extract_image_sources(bad_md)
        assert "Raw HTML image or media tags are not permitted" in exc_info.value.message


@pytest.mark.asyncio
async def test_markdown_parser_extracts_inline_and_reference_style_images(
    test_session: AsyncSession,
) -> None:
    service = ModelCardMarkdownService(test_session)
    m_id = str(uuid.uuid4())
    med1 = str(uuid.uuid4())
    med2 = str(uuid.uuid4())
    markdown = f"""
# Training Results
Inline: ![Loss Curve](/api/v1/models/{m_id}/media/{med1}/content)

Reference style: ![Accuracy Curve][acc_ref]

[acc_ref]: /api/v1/models/{m_id}/media/{med2}/content
"""
    sources = service.extract_image_sources(markdown)
    assert len(sources) == 2
    assert f"/api/v1/models/{m_id}/media/{med1}/content" in sources
    assert f"/api/v1/models/{m_id}/media/{med2}/content" in sources


@pytest.mark.asyncio
async def test_validation_rejects_external_and_protocol_urls(test_session: AsyncSession) -> None:
    service = ModelCardMarkdownService(test_session)
    model_id = uuid.uuid4()
    prohibited = [
        "![Alt](http://example.com/pic.png)",
        "![Alt](https://example.com/pic.png)",
        "![Alt](data:image/png;base64,iVBORw0KGgo=)",
        "![Alt](blob:http://localhost:3000/12345)",
        "![Alt](file:///etc/passwd)",
        "![Alt](//cdn.example.com/pic.png)",
        "![Alt](s3://my-bucket/pic.png)",
    ]
    for md in prohibited:
        with pytest.raises(InvalidMediaReferenceError) as exc_info:
            await service.validate_and_resolve_references(model_id, md)
        assert exc_info.value.code == "INVALID_MEDIA_REFERENCE"


@pytest.mark.asyncio
async def test_validation_rejects_query_fragments_and_traversal(test_session: AsyncSession) -> None:
    service = ModelCardMarkdownService(test_session)
    model_id = uuid.uuid4()
    bad_paths = [
        f"![Alt](/api/v1/models/{model_id}/media/{uuid.uuid4()}/content?version=2)",
        f"![Alt](/api/v1/models/{model_id}/media/{uuid.uuid4()}/content#hash)",
        f"![Alt](/api/v1/models/{model_id}/media/{uuid.uuid4()}/../other)",
    ]
    for md in bad_paths:
        with pytest.raises(InvalidMediaReferenceError) as exc_info:
            await service.validate_and_resolve_references(model_id, md)
        assert exc_info.value.code == "INVALID_MEDIA_REFERENCE"


@pytest.mark.asyncio
async def test_validation_rejects_cross_model_media_reference(test_session: AsyncSession) -> None:
    service = ModelCardMarkdownService(test_session)
    model1_id = uuid.uuid4()
    model2_id = uuid.uuid4()
    media_id = uuid.uuid4()

    card_text = f"![Alt](/api/v1/models/{model2_id}/media/{media_id}/content)"
    with pytest.raises(InvalidMediaReferenceError) as exc_info:
        await service.validate_and_resolve_references(model1_id, card_text)
    assert "Cross-model media reference prohibited" in exc_info.value.message


@pytest_asyncio.fixture
async def seeded_model(test_session: AsyncSession) -> tuple[User, Model]:
    """Seed a test user, team, project, and model."""
    user = User(
        username="mcm_tester",
        email="mcm@test.local",
        full_name="MCM Tester",
        role="ML_ENGINEER",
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
async def test_validation_resolves_and_normalizes_legacy_alias(
    test_session: AsyncSession, seeded_model: tuple[User, Model]
) -> None:
    service = ModelCardMarkdownService(test_session)
    user, model = seeded_model

    media = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="benchmark.png",
        content_type="image/png",
        size_bytes=1024,
        sha256="0" * 64,
        width=100,
        height=100,
        storage_provider="rustfs",
        bucket="platform-artifacts",
        object_key=f"model-card-media/{model.id}/orig.png",
        state=MediaState.READY.value,
    )
    test_session.add(media)
    await test_session.flush()

    alias = ModelCardMediaLegacyAlias(
        model_id=model.id,
        legacy_filename="old_benchmark.png",
        media_id=media.id,
    )
    test_session.add(alias)
    await test_session.flush()

    card_text = f"![Benchmark](/api/v1/models/{model.id}/card-images/old_benchmark.png)"
    refs, normalized = await service.validate_and_resolve_references(model.id, card_text)

    assert media.id in refs
    assert f"/api/v1/models/{model.id}/media/{media.id}/content" in normalized
    assert "old_benchmark.png" not in normalized


@pytest.mark.asyncio
async def test_validation_rejects_non_ready_media(
    test_session: AsyncSession, seeded_model: tuple[User, Model]
) -> None:
    service = ModelCardMarkdownService(test_session)
    user, model = seeded_model

    media = ModelCardMedia(
        model_id=model.id,
        uploaded_by=user.id,
        original_filename="uploading.png",
        content_type="image/png",
        storage_provider="rustfs",
        bucket="platform-artifacts",
        object_key="temp",
        state=MediaState.UPLOADING.value,
    )
    test_session.add(media)
    await test_session.flush()

    card_text = f"![Alt](/api/v1/models/{model.id}/media/{media.id}/content)"
    with pytest.raises(InvalidMediaReferenceError) as exc_info:
        await service.validate_and_resolve_references(model.id, card_text)
    assert exc_info.value.code == "MEDIA_NOT_READY"
