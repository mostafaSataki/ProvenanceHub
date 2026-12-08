"""Integration API tests for Model Card Markdown reference validation, precondition checks, and safe deletion (MCM-040)."""

import io
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.api.deps import get_db_session, get_storage_service
from services.platform_api.src.main import app
from services.platform_api.src.models import (
    Base,
    Model,
    Project,
    Team,
    TeamMember,
    User,
    UserRole,
)
from services.platform_api.src.services.auth_service import AuthService


def _create_test_image(format_name: str = "PNG", width: int = 100, height: int = 100) -> bytes:
    """Helper to create valid binary image bytes in memory."""
    buf = io.BytesIO()
    mode = "RGB" if format_name.upper() == "JPEG" else "RGBA"
    img = Image.new(mode, (width, height), color="blue")
    img.save(buf, format=format_name)
    return buf.getvalue()


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database session with foreign keys enabled."""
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


class MockStorageService:
    """In-memory mock storage provider."""

    def __init__(self) -> None:
        self.store: dict[str, tuple[bytes, str]] = {}

    def upload(
        self,
        bucket: str,
        key: str,
        file_stream: Any,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
    ) -> None:
        file_stream.seek(0)
        self.store[f"{bucket}/{key}"] = (file_stream.read(), content_type)

    def get_object_stream(self, bucket: str, key: str) -> Any:
        full_key = f"{bucket}/{key}"
        if full_key not in self.store:
            raise KeyError(f"Key {full_key} not found")
        data, _ = self.store[full_key]
        return io.BytesIO(data)

    def object_exists(self, bucket: str, key: str) -> bool:
        return f"{bucket}/{key}" in self.store

    def delete(self, bucket: str, key: str) -> None:
        self.store.pop(f"{bucket}/{key}", None)


@pytest_asyncio.fixture
def mock_storage() -> MockStorageService:
    return MockStorageService()


@pytest_asyncio.fixture
async def seeded_catalog(
    test_db: AsyncSession,
) -> tuple[User, User, Team, Project, Model]:
    """Seed test users, project, and model."""
    author = User(
        username="lead_author",
        email="author@platform.internal",
        full_name="Lead Author",
        role=UserRole.ML_ENGINEER,
        password_hash="mock_hash",
    )
    test_db.add(author)
    await test_db.flush()

    other = User(
        username="other_eng",
        email="other@platform.internal",
        full_name="Other Engineer",
        role=UserRole.ML_ENGINEER,
        password_hash="mock_hash",
    )
    test_db.add(other)
    await test_db.flush()

    team = Team(name="Vision Research", description="Vision models")
    test_db.add(team)
    await test_db.flush()

    test_db.add(TeamMember(team_id=team.id, user_id=author.id, role="MEMBER"))
    await test_db.flush()

    project = Project(name="DocAI", team_id=team.id, created_by=author.id)
    test_db.add(project)
    await test_db.flush()

    model = Model(
        name="layout-detector",
        project_id=project.id,
        owner_id=author.id,
        framework="PyTorch",
        architecture_family="YOLO",
        model_card="# Layout Detector\nInitial documentation.",
    )
    test_db.add(model)
    await test_db.flush()

    return author, other, team, project, model


@pytest.mark.asyncio
async def test_update_model_card_without_updated_at_returns_428(
    test_db: AsyncSession,
    mock_storage: MockStorageService,
    seeded_catalog: tuple[User, User, Team, Project, Model],
) -> None:
    author, _, _, _, model = seeded_catalog
    auth = AuthService(test_db)
    token = auth.create_token_for_user(author)

    app.dependency_overrides[get_db_session] = lambda: test_db
    app.dependency_overrides[get_storage_service] = lambda: mock_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Attempt to update model_card without updated_at
        resp = await client.patch(
            f"/api/v1/models/{model.id}",
            json={"model_card": "# New Card Content"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 428
        err = resp.json()
        assert err["title"] == "Precondition Required"

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_update_model_card_with_conflicting_updated_at_returns_409(
    test_db: AsyncSession,
    mock_storage: MockStorageService,
    seeded_catalog: tuple[User, User, Team, Project, Model],
) -> None:
    author, _, _, _, model = seeded_catalog
    auth = AuthService(test_db)
    token = auth.create_token_for_user(author)

    app.dependency_overrides[get_db_session] = lambda: test_db
    app.dependency_overrides[get_storage_service] = lambda: mock_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Attempt update with stale timestamp
        stale_time = "2020-01-01T00:00:00Z"
        resp = await client.patch(
            f"/api/v1/models/{model.id}",
            json={"model_card": "# New Content", "updated_at": stale_time},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 409

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_model_with_preexisting_media_reference_fails_422(
    test_db: AsyncSession,
    mock_storage: MockStorageService,
    seeded_catalog: tuple[User, User, Team, Project, Model],
) -> None:
    author, _, _, project, _ = seeded_catalog
    auth = AuthService(test_db)
    token = auth.create_token_for_user(author)

    app.dependency_overrides[get_db_session] = lambda: test_db
    app.dependency_overrides[get_storage_service] = lambda: mock_storage

    fake_model_id = uuid.uuid4()
    fake_media_id = uuid.uuid4()
    payload = {
        "project_id": str(project.id),
        "name": "new-model-with-media",
        "framework": "PyTorch",
        "architecture_family": "YOLO",
        "model_card": f"![Architecture](/api/v1/models/{fake_model_id}/media/{fake_media_id}/content)",
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/models",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422
        data = resp.json()
        assert "Newly created models cannot reference pre-existing media" in data["detail"]

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_model_card_media_lifecycle_reference_lock_and_safe_deletion(
    test_db: AsyncSession,
    mock_storage: MockStorageService,
    seeded_catalog: tuple[User, User, Team, Project, Model],
) -> None:
    author, _, _, _, model = seeded_catalog
    auth = AuthService(test_db)
    token = auth.create_token_for_user(author)

    app.dependency_overrides[get_db_session] = lambda: test_db
    app.dependency_overrides[get_storage_service] = lambda: mock_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Upload valid image
        img_bytes = _create_test_image("PNG", width=200, height=150)
        files = {"file": ("loss_curve.png", img_bytes, "image/png")}
        upload_resp = await client.post(
            f"/api/v1/models/{model.id}/media",
            files=files,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert upload_resp.status_code == 201
        media_data = upload_resp.json()
        media_id = media_data["id"]
        assert media_data["in_use"] is False

        # 2. Check gallery: media should be unused
        gallery_resp = await client.get(
            f"/api/v1/models/{model.id}/media",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert gallery_resp.status_code == 200
        items = gallery_resp.json()["items"]
        assert len(items) == 1
        assert items[0]["in_use"] is False

        # 3. Update Model Card to reference this media item
        model_resp = await client.get(
            f"/api/v1/models/{model.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        current_model_data = model_resp.json()
        updated_at_str = current_model_data["updated_at"]

        new_card = f"# Model Card\n\n![Loss Curve](/api/v1/models/{model.id}/media/{media_id}/content)"
        patch_resp = await client.patch(
            f"/api/v1/models/{model.id}",
            json={"model_card": new_card, "updated_at": updated_at_str},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert patch_resp.status_code == 200

        # 4. Check gallery: media should now be marked in_use=True
        gallery_resp2 = await client.get(
            f"/api/v1/models/{model.id}/media",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert gallery_resp2.status_code == 200
        items2 = gallery_resp2.json()["items"]
        assert len(items2) == 1
        assert items2[0]["in_use"] is True

        # 5. Attempt to DELETE the in-use media: MUST FAIL with 409 MEDIA_IN_USE
        del_fail_resp = await client.delete(
            f"/api/v1/models/{model.id}/media/{media_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_fail_resp.status_code == 409
        del_err = del_fail_resp.json()
        assert "MEDIA_IN_USE" in del_err["type"] or "referenced" in del_err["detail"]

        # 6. Update Model Card to remove the image reference
        model_resp2 = await client.get(
            f"/api/v1/models/{model.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        updated_at_str2 = model_resp2.json()["updated_at"]

        clean_card = "# Model Card\n\nNo images referenced anymore."
        patch_resp2 = await client.patch(
            f"/api/v1/models/{model.id}",
            json={"model_card": clean_card, "updated_at": updated_at_str2},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert patch_resp2.status_code == 200

        # 7. Check gallery: media should now be in_use=False
        gallery_resp3 = await client.get(
            f"/api/v1/models/{model.id}/media",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert gallery_resp3.json()["items"][0]["in_use"] is False

        # 8. Delete media: should succeed (202 or 204)
        del_success_resp = await client.delete(
            f"/api/v1/models/{model.id}/media/{media_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_success_resp.status_code in (202, 204)

        # 9. Repeated delete on tombstone: returns 204 No Content
        del_repeat_resp = await client.delete(
            f"/api/v1/models/{model.id}/media/{media_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_repeat_resp.status_code == 204

    app.dependency_overrides.clear()
