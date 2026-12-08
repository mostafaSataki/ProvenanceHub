"""Comprehensive API tests for Model Card Media endpoints (MCM-030)."""

import io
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


def _create_test_image(format_name: str, width: int = 100, height: int = 100, color: str = "red") -> bytes:
    """Helper to create valid binary image bytes in memory."""
    buf = io.BytesIO()
    mode = "RGB" if format_name.upper() == "JPEG" else "RGBA"
    img = Image.new(mode, (width, height), color=color)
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
    """In-memory mock storage provider matching StorageService interface."""

    def __init__(self) -> None:
        self._objects: dict[tuple[str, str], bytes] = {}

    def upload(self, bucket: str, key: str, file_stream: Any, content_type: str = "application/octet-stream", **kwargs) -> dict:
        if isinstance(file_stream, bytes):
            data = file_stream
        else:
            data = file_stream.read()
        self._objects[(bucket, key)] = data
        return {"bucket": bucket, "key": key, "size_bytes": len(data)}

    def object_exists(self, bucket: str, key: str) -> bool:
        return (bucket, key) in self._objects

    def get_object_stream(self, bucket: str, key: str) -> io.BytesIO:
        if (bucket, key) not in self._objects:
            raise KeyError("Not found")
        return io.BytesIO(self._objects[(bucket, key)])

    def get_object_metadata(self, bucket: str, key: str) -> dict:
        if (bucket, key) not in self._objects:
            raise KeyError("Not found")
        data = self._objects[(bucket, key)]
        return {"bucket": bucket, "key": key, "size_bytes": len(data), "content_type": "image/png"}

    def delete(self, bucket: str, key: str) -> bool:
        self._objects.pop((bucket, key), None)
        return True

    def list_objects(self, bucket: str, prefix: str = "", **kwargs) -> list:
        results = []
        for (b, k), v in self._objects.items():
            if b == bucket and k.startswith(prefix):
                results.append({"key": k, "size_bytes": len(v)})
        return results


@pytest_asyncio.fixture
async def mock_storage() -> MockStorageService:
    return MockStorageService()


@pytest_asyncio.fixture
async def client(test_db: AsyncSession, mock_storage: MockStorageService) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with overridden database session and storage service."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    def override_get_storage() -> MockStorageService:
        return mock_storage

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_storage_service] = override_get_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seeded_setup(test_db: AsyncSession) -> dict:
    """Seed test hierarchy with users, team, project, model, and tokens."""
    auth = AuthService(test_db)

    admin = User(username="admin_user", email="admin@test.local", full_name="Admin", role=UserRole.ADMIN)
    ml_eng = User(username="ml_eng", email="ml@test.local", full_name="ML Engineer", role=UserRole.ML_ENGINEER)
    viewer = User(username="viewer_user", email="viewer@test.local", full_name="Viewer", role=UserRole.VIEWER)
    outsider = User(username="outsider", email="out@test.local", full_name="Outsider", role=UserRole.ML_ENGINEER)

    test_db.add_all([admin, ml_eng, viewer, outsider])
    await test_db.flush()

    team = Team(name="LLM Core Team", description="Core team")
    test_db.add(team)
    await test_db.flush()

    test_db.add_all([
        TeamMember(team_id=team.id, user_id=ml_eng.id, role="MEMBER"),
        TeamMember(team_id=team.id, user_id=viewer.id, role="MEMBER"),
    ])
    await test_db.flush()

    project = Project(name="LLM Project", team_id=team.id, created_by=ml_eng.id)
    test_db.add(project)
    await test_db.flush()

    model = Model(name="test-llama", project_id=project.id, owner_id=ml_eng.id, framework="PyTorch", architecture_family="LLaMA")
    test_db.add(model)
    await test_db.commit()

    return {
        "model": model,
        "tokens": {
            "admin": auth.create_token_for_user(admin),
            "ml_eng": auth.create_token_for_user(ml_eng),
            "viewer": auth.create_token_for_user(viewer),
            "outsider": auth.create_token_for_user(outsider),
        },
    }


@pytest.mark.asyncio
async def test_upload_valid_formats(client: AsyncClient, seeded_setup: dict):
    """Verify uploading valid PNG, JPEG, and WebP images."""
    model = seeded_setup["model"]
    auth_header = {"Authorization": f"Bearer {seeded_setup['tokens']['ml_eng']}"}

    for fmt, ext, mime in [("PNG", "png", "image/png"), ("JPEG", "jpg", "image/jpeg"), ("WEBP", "webp", "image/webp")]:
        img_bytes = _create_test_image(fmt, 200, 150)
        files = {"file": (f"chart.{ext}", io.BytesIO(img_bytes), mime)}

        res = await client.post(
            f"/api/v1/models/{model.id}/media",
            files=files,
            headers=auth_header,
        )
        assert res.status_code == 201, f"Failed upload for {fmt}: {res.text}"
        data = res.json()
        assert data["content_type"] == mime
        assert data["width"] == 200
        assert data["height"] == 150
        assert data["size_bytes"] == len(img_bytes)
        assert data["state"] == "READY"
        assert f"/api/v1/models/{model.id}/media/{data['id']}/content" == data["content_path"]
        assert f"![chart]({data['content_path']})" == data["markdown"]

        # Assert no leak of internal storage locators or credentials
        assert "bucket" not in data
        assert "object_key" not in data
        assert "s3://" not in str(data)

        # Verify streaming content
        stream_res = await client.get(data["content_path"], headers=auth_header)
        assert stream_res.status_code == 200
        assert stream_res.content == img_bytes
        assert stream_res.headers.get("cache-control") == "private, no-store"
        assert stream_res.headers.get("x-content-type-options") == "nosniff"


@pytest.mark.asyncio
async def test_reject_invalid_images(client: AsyncClient, seeded_setup: dict):
    """Verify rejection of empty, corrupted, spoofed, and unsupported formats."""
    model = seeded_setup["model"]
    auth_header = {"Authorization": f"Bearer {seeded_setup['tokens']['ml_eng']}"}

    # 1. Empty file -> 400
    res1 = await client.post(
        f"/api/v1/models/{model.id}/media",
        files={"file": ("empty.png", io.BytesIO(b""), "image/png")},
        headers=auth_header,
    )
    assert res1.status_code == 400

    # 2. Corrupted bytes -> 400
    res2 = await client.post(
        f"/api/v1/models/{model.id}/media",
        files={"file": ("corrupt.png", io.BytesIO(b"not an image at all"), "image/png")},
        headers=auth_header,
    )
    assert res2.status_code == 400

    # 3. Spoofed MIME (text file with PNG header/extension) -> 400
    res3 = await client.post(
        f"/api/v1/models/{model.id}/media",
        files={"file": ("spoof.png", io.BytesIO(b"<?php echo 'malicious'; ?>"), "image/png")},
        headers=auth_header,
    )
    assert res3.status_code == 400

    # 4. GIF format (out of scope) -> 400
    gif_bytes = _create_test_image("GIF", 50, 50)
    res4 = await client.post(
        f"/api/v1/models/{model.id}/media",
        files={"file": ("anim.gif", io.BytesIO(gif_bytes), "image/gif")},
        headers=auth_header,
    )
    assert res4.status_code == 400
    assert "unsupported" in res4.json()["detail"].lower()


@pytest.mark.asyncio
async def test_gallery_endpoints(client: AsyncClient, seeded_setup: dict):
    """Verify list gallery, usage filtering, metadata, and deletion."""
    model = seeded_setup["model"]
    auth_header = {"Authorization": f"Bearer {seeded_setup['tokens']['ml_eng']}"}

    # Upload two images
    img1 = _create_test_image("PNG", 100, 100)
    r1 = await client.post(f"/api/v1/models/{model.id}/media", files={"file": ("curve1.png", io.BytesIO(img1), "image/png")}, headers=auth_header)
    m1_id = r1.json()["id"]

    img2 = _create_test_image("JPEG", 120, 80)
    r2 = await client.post(f"/api/v1/models/{model.id}/media", files={"file": ("loss_graph.jpg", io.BytesIO(img2), "image/jpeg")}, headers=auth_header)
    m2_id = r2.json()["id"]

    # List gallery
    gallery_res = await client.get(f"/api/v1/models/{model.id}/media", headers=auth_header)
    assert gallery_res.status_code == 200
    gdata = gallery_res.json()
    assert len(gdata["items"]) == 2
    assert gdata["capabilities"]["can_upload"] is True
    assert gdata["capabilities"]["can_edit_card"] is True
    assert gdata["quota"]["active_items"] == 2
    assert m2_id in [item["id"] for item in gdata["items"]]

    # Get single metadata
    meta_res = await client.get(f"/api/v1/models/{model.id}/media/{m1_id}", headers=auth_header)
    assert meta_res.status_code == 200
    assert meta_res.json()["original_filename"] == "curve1.png"

    # Delete m1
    del_res = await client.delete(f"/api/v1/models/{model.id}/media/{m1_id}", headers=auth_header)
    assert del_res.status_code == 202
    assert del_res.json()["state"] == "DELETE_PENDING"

    # Subsequent GET on deleted item returns 404
    get_deleted = await client.get(f"/api/v1/models/{model.id}/media/{m1_id}", headers=auth_header)
    assert get_deleted.status_code == 404


@pytest.mark.asyncio
async def test_read_only_viewer_capabilities(client: AsyncClient, seeded_setup: dict):
    """Verify viewer can view gallery but cannot upload or delete."""
    model = seeded_setup["model"]
    viewer_header = {"Authorization": f"Bearer {seeded_setup['tokens']['viewer']}"}

    # List gallery as viewer
    res = await client.get(f"/api/v1/models/{model.id}/media", headers=viewer_header)
    assert res.status_code == 200
    caps = res.json()["capabilities"]
    assert caps["can_view"] is True
    assert caps["can_upload"] is False
    assert caps["can_delete"] is False
    assert caps["can_edit_card"] is False

    # Attempt upload as viewer -> 403 Forbidden
    png_bytes = _create_test_image("PNG", 50, 50)
    up_res = await client.post(
        f"/api/v1/models/{model.id}/media",
        files={"file": ("test.png", io.BytesIO(png_bytes), "image/png")},
        headers=viewer_header,
    )
    assert up_res.status_code == 403
