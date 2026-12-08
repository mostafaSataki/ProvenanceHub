"""API and Integration tests for Task Types and Taxonomies Management."""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.user import User


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database fixture with schema initialization."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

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


@pytest_asyncio.fixture
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with database session override."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def admin_user(test_db: AsyncSession) -> User:
    """Create platform administrator user fixture."""
    admin = User(
        id=uuid.uuid4(),
        username="tax_admin",
        email="tax_admin@sovereign.ai",
        full_name="Taxonomy Administrator",
        role=UserRole.ADMIN,
        is_active=True,
    )
    test_db.add(admin)
    await test_db.commit()
    await test_db.refresh(admin)
    return admin


@pytest_asyncio.fixture
async def ml_engineer_user(test_db: AsyncSession) -> User:
    """Create ML Engineer user fixture (non-admin)."""
    user = User(
        id=uuid.uuid4(),
        username="tax_engineer",
        email="tax_engineer@sovereign.ai",
        full_name="ML Engineer",
        role=UserRole.ML_ENGINEER,
        is_active=True,
    )
    test_db.add(user)
    await test_db.commit()
    await test_db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_list_task_types_seeds_defaults_automatically(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify that listing task types automatically seeds default taxonomies if empty."""
    resp = await client.get(
        "/api/v1/taxonomies/task-types",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 20

    slugs = [t["slug"] for t in data]
    assert "ocr" in slugs
    assert "handwriting-recognition" in slugs
    assert "text-generation" in slugs
    assert "speech-recognition" in slugs


@pytest.mark.asyncio
async def test_filter_task_types_by_category(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify filtering task types by category query param."""
    resp = await client.get(
        "/api/v1/taxonomies/task-types?category=ocr",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 5
    for item in data:
        assert item["category"] == "ocr"


@pytest.mark.asyncio
async def test_create_custom_task_type(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify an admin can successfully create a new custom task type."""
    payload = {
        "slug": "medical-imaging-segmentation",
        "name": "Medical Imaging Segmentation",
        "category": "computer-vision",
        "description": "Segment tumors, lesions, and anatomical structures in MRI/CT scans.",
        "icon_type": "layers",
        "sort_order": 99,
        "is_active": True,
    }
    resp = await client.post(
        "/api/v1/taxonomies/task-types",
        json=payload,
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["slug"] == "medical-imaging-segmentation"
    assert data["name"] == "Medical Imaging Segmentation"
    assert data["is_builtin"] is False
    assert data["is_active"] is True


@pytest.mark.asyncio
async def test_create_duplicate_task_slug_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify duplicate task slug creation returns 409 Conflict."""
    payload = {
        "slug": "ocr",
        "name": "Another OCR",
        "category": "ocr",
    }
    # Ensure defaults exist
    await client.get("/api/v1/taxonomies/task-types", headers={"X-User-ID": str(admin_user.id)})

    resp = await client.post(
        "/api/v1/taxonomies/task-types",
        json=payload,
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_non_admin_cannot_create_task_type(
    client: AsyncClient,
    ml_engineer_user: User,
) -> None:
    """Verify non-admin users cannot register new task types (403 Forbidden)."""
    payload = {
        "slug": "unauthorized-task",
        "name": "Unauthorized Task",
        "category": "nlp",
    }
    resp = await client.post(
        "/api/v1/taxonomies/task-types",
        json=payload,
        headers={"X-User-ID": str(ml_engineer_user.id)},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_and_deactivate_task_type(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify updating display name and deactivating task type."""
    list_resp = await client.get("/api/v1/taxonomies/task-types", headers={"X-User-ID": str(admin_user.id)})
    task_id = list_resp.json()[0]["id"]

    update_resp = await client.put(
        f"/api/v1/taxonomies/task-types/{task_id}",
        json={"is_active": False, "description": "Temporarily disabled for maintenance."},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["is_active"] is False

    # Check active_only query param
    active_resp = await client.get(
        "/api/v1/taxonomies/task-types?active_only=true",
        headers={"X-User-ID": str(admin_user.id)},
    )
    active_ids = [t["id"] for t in active_resp.json()]
    assert task_id not in active_ids


@pytest.mark.asyncio
async def test_delete_builtin_task_type_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify attempting to delete a system built-in task returns 403 Forbidden."""
    list_resp = await client.get("/api/v1/taxonomies/task-types", headers={"X-User-ID": str(admin_user.id)})
    builtin_task = next(t for t in list_resp.json() if t["is_builtin"])

    del_resp = await client.delete(
        f"/api/v1/taxonomies/task-types/{builtin_task['id']}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 403


@pytest.mark.asyncio
async def test_delete_custom_task_type_succeeds(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify deleting a custom unreferenced task type succeeds with 204 No Content."""
    create_resp = await client.post(
        "/api/v1/taxonomies/task-types",
        json={"slug": "temp-deletable-task", "name": "Temp Task", "category": "other"},
        headers={"X-User-ID": str(admin_user.id)},
    )
    task_id = create_resp.json()["id"]

    del_resp = await client.delete(
        f"/api/v1/taxonomies/task-types/{task_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 204

    # Verify gone
    get_resp = await client.get(
        f"/api/v1/taxonomies/task-types/{task_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_list_architecture_families_seeds_defaults(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify that listing architecture families automatically seeds defaults."""
    resp = await client.get(
        "/api/v1/taxonomies/architecture-families",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 15

    slugs = [item["slug"] for item in data]
    assert "trocr" in slugs
    assert "vision-transformer" in slugs
    assert "layoutlmv3" in slugs
    assert "transformer" in slugs


@pytest.mark.asyncio
async def test_filter_architecture_families_by_category(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify filtering architecture families by category."""
    resp = await client.get(
        "/api/v1/taxonomies/architecture-families?category=ocr",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    for item in data:
        assert item["category"] == "ocr"


@pytest.mark.asyncio
async def test_create_custom_architecture_family(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify admin can create a custom architecture family."""
    payload = {
        "slug": "mamba-ssm-v2",
        "name": "Mamba-2 SSM",
        "category": "nlp",
        "description": "State-space model architecture for linear-time sequence modeling.",
        "default_framework": "PyTorch",
        "supported_tasks": ["text-generation", "language-modeling"],
        "architecture_classes": ["StateSpaceModel", "MambaForCausalLM"],
        "sort_order": 99,
        "is_active": True,
    }
    resp = await client.post(
        "/api/v1/taxonomies/architecture-families",
        json=payload,
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["slug"] == "mamba-ssm-v2"
    assert data["name"] == "Mamba-2 SSM"
    assert data["is_builtin"] is False
    assert "StateSpaceModel" in data["architecture_classes"]


@pytest.mark.asyncio
async def test_create_duplicate_architecture_family_slug_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify duplicate architecture family slug returns 409 Conflict."""
    await client.get("/api/v1/taxonomies/architecture-families", headers={"X-User-ID": str(admin_user.id)})
    payload = {
        "slug": "trocr",
        "name": "Duplicate TrOCR",
        "category": "ocr",
    }
    resp = await client.post(
        "/api/v1/taxonomies/architecture-families",
        json=payload,
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_non_admin_cannot_create_architecture_family(
    client: AsyncClient,
    ml_engineer_user: User,
) -> None:
    """Verify non-admin users cannot create an architecture family."""
    payload = {
        "slug": "forbidden-arch",
        "name": "Forbidden Arch",
        "category": "nlp",
    }
    resp = await client.post(
        "/api/v1/taxonomies/architecture-families",
        json=payload,
        headers={"X-User-ID": str(ml_engineer_user.id)},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_and_delete_architecture_family(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify updating and deleting a custom architecture family."""
    create_resp = await client.post(
        "/api/v1/taxonomies/architecture-families",
        json={
            "slug": "temp-arch-family",
            "name": "Temp Architecture",
            "category": "multimodal",
            "default_framework": "JAX",
        },
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert create_resp.status_code == 201
    family_id = create_resp.json()["id"]

    # Update
    update_resp = await client.put(
        f"/api/v1/taxonomies/architecture-families/{family_id}",
        json={"name": "Updated Temp Architecture", "is_active": False},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "Updated Temp Architecture"
    assert update_resp.json()["is_active"] is False

    # Delete
    del_resp = await client.delete(
        f"/api/v1/taxonomies/architecture-families/{family_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 204

    # Verify 404
    get_resp = await client.get(
        f"/api/v1/taxonomies/architecture-families/{family_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_list_categories_seeds_defaults(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify listing categories automatically seeds standard defaults."""
    resp = await client.get(
        "/api/v1/taxonomies/categories",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 8

    slugs = [c["slug"] for c in data]
    assert "ocr" in slugs
    assert "computer-vision" in slugs
    assert "nlp" in slugs
    assert "audio" in slugs


@pytest.mark.asyncio
async def test_create_custom_category(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify admin can create a custom domain/category."""
    payload = {
        "slug": "robotics-control",
        "name": "Robotics & Embodied AI",
        "description": "Trajectory planning, manipulation, and humanoid control.",
        "color": "#f43f5e",
        "bg_color": "rgba(244, 63, 94, 0.12)",
        "icon_type": "cpu",
        "sort_order": 90,
        "is_active": True,
    }
    resp = await client.post(
        "/api/v1/taxonomies/categories",
        json=payload,
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["slug"] == "robotics-control"
    assert data["name"] == "Robotics & Embodied AI"
    assert data["is_builtin"] is False


@pytest.mark.asyncio
async def test_create_duplicate_category_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify duplicate category slug creation returns 409 Conflict."""
    await client.get("/api/v1/taxonomies/categories", headers={"X-User-ID": str(admin_user.id)})
    resp = await client.post(
        "/api/v1/taxonomies/categories",
        json={"slug": "ocr", "name": "Another OCR"},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_non_admin_cannot_create_category(
    client: AsyncClient,
    ml_engineer_user: User,
) -> None:
    """Verify non-admin cannot register a new category."""
    resp = await client.post(
        "/api/v1/taxonomies/categories",
        json={"slug": "unauth-cat", "name": "Unauthorized Cat"},
        headers={"X-User-ID": str(ml_engineer_user.id)},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_and_delete_category(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify updating and deleting a custom taxonomy category."""
    create_resp = await client.post(
        "/api/v1/taxonomies/categories",
        json={"slug": "temp-domain", "name": "Temp Domain"},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert create_resp.status_code == 201
    cat_id = create_resp.json()["id"]

    # Update
    update_resp = await client.put(
        f"/api/v1/taxonomies/categories/{cat_id}",
        json={"name": "Updated Temp Domain", "is_active": False},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "Updated Temp Domain"

    # Delete
    del_resp = await client.delete(
        f"/api/v1/taxonomies/categories/{cat_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 204

    # Verify 404
    get_resp = await client.get(
        f"/api/v1/taxonomies/categories/{cat_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_builtin_category_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify built-in categories cannot be deleted."""
    list_resp = await client.get("/api/v1/taxonomies/categories", headers={"X-User-ID": str(admin_user.id)})
    builtin_cat = next(c for c in list_resp.json() if c["is_builtin"])

    del_resp = await client.delete(
        f"/api/v1/taxonomies/categories/{builtin_cat['id']}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 403


@pytest.mark.asyncio
async def test_list_frameworks_seeds_defaults(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify listing ML frameworks automatically seeds standard defaults."""
    resp = await client.get(
        "/api/v1/taxonomies/frameworks",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 8

    slugs = [f["slug"] for f in data]
    assert "pytorch" in slugs
    assert "huggingface" in slugs
    assert "onnx" in slugs
    assert "tensorflow" in slugs
    assert "jax" in slugs
    assert "vllm" in slugs


@pytest.mark.asyncio
async def test_create_custom_framework(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify admin can create a custom ML framework."""
    payload = {
        "slug": "apple-mlx",
        "name": "Apple MLX",
        "description": "Efficient machine learning framework for Apple silicon.",
        "website_url": "https://github.com/ml-explore/mlx",
        "color": "#10b981",
        "icon_type": "cpu",
        "sort_order": 50,
        "is_active": True,
    }
    resp = await client.post(
        "/api/v1/taxonomies/frameworks",
        json=payload,
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["slug"] == "apple-mlx"
    assert data["name"] == "Apple MLX"
    assert data["is_builtin"] is False


@pytest.mark.asyncio
async def test_create_duplicate_framework_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify duplicate framework slug creation returns 409 Conflict."""
    await client.get("/api/v1/taxonomies/frameworks", headers={"X-User-ID": str(admin_user.id)})
    resp = await client.post(
        "/api/v1/taxonomies/frameworks",
        json={"slug": "pytorch", "name": "Duplicate PyTorch"},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_update_and_delete_framework(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify updating and deleting a custom ML framework."""
    create_resp = await client.post(
        "/api/v1/taxonomies/frameworks",
        json={"slug": "temp-framework", "name": "Temp Framework"},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert create_resp.status_code == 201
    fw_id = create_resp.json()["id"]

    # Update
    update_resp = await client.put(
        f"/api/v1/taxonomies/frameworks/{fw_id}",
        json={"name": "Updated Temp Framework", "is_active": False},
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "Updated Temp Framework"

    # Delete
    del_resp = await client.delete(
        f"/api/v1/taxonomies/frameworks/{fw_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 204

    # Verify 404
    get_resp = await client.get(
        f"/api/v1/taxonomies/frameworks/{fw_id}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_builtin_framework_fails(
    client: AsyncClient,
    admin_user: User,
) -> None:
    """Verify built-in frameworks cannot be deleted."""
    list_resp = await client.get("/api/v1/taxonomies/frameworks", headers={"X-User-ID": str(admin_user.id)})
    builtin_fw = next(f for f in list_resp.json() if f["is_builtin"])

    del_resp = await client.delete(
        f"/api/v1/taxonomies/frameworks/{builtin_fw['id']}",
        headers={"X-User-ID": str(admin_user.id)},
    )
    assert del_resp.status_code == 403


