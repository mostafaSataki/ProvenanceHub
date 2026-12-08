"""FastAPI router for ML/AI Task Types and Taxonomies Management."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_taxonomy_service, require_admin
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.taxonomy import (
    ArchitectureFamilyCreate,
    ArchitectureFamilyRead,
    ArchitectureFamilyUpdate,
    FrameworkTaxonomyCreate,
    FrameworkTaxonomyRead,
    FrameworkTaxonomyUpdate,
    TaskTypeCreate,
    TaskTypeRead,
    TaskTypeUpdate,
    TaxonomyCategoryCreate,
    TaxonomyCategoryRead,
    TaxonomyCategoryUpdate,
)
from services.platform_api.src.services.taxonomy_service import TaxonomyService

router = APIRouter(prefix="/taxonomies", tags=["Taxonomies & Task Types"])


@router.get(
    "/task-types",
    response_model=list[TaskTypeRead],
    status_code=status.HTTP_200_OK,
    summary="List all configured task types and taxonomies",
)
async def list_task_types(
    active_only: bool = Query(False, description="Filter only active task types for selection"),
    category: str | None = Query(None, description="Optional category filter (e.g. ocr, computer-vision)"),
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> list[TaskTypeRead]:
    """Retrieve all platform task types, ordered by sort weight and name."""
    tasks = await service.list_task_types(active_only=active_only, category=category)
    return [TaskTypeRead.model_validate(t) for t in tasks]


@router.get(
    "/task-types/{task_id}",
    response_model=TaskTypeRead,
    status_code=status.HTTP_200_OK,
    summary="Get a task type by ID",
)
async def get_task_type(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> TaskTypeRead:
    """Retrieve a single task type by its unique UUID."""
    task = await service.get_task_type(task_id)
    return TaskTypeRead.model_validate(task)


@router.post(
    "/task-types",
    response_model=TaskTypeRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Create a custom platform task type (Admin only)",
)
async def create_task_type(
    data: TaskTypeCreate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> TaskTypeRead:
    """Register a new custom task type in the platform taxonomy."""
    new_task = await service.create_task_type(data, current_user)
    return TaskTypeRead.model_validate(new_task)


@router.put(
    "/task-types/{task_id}",
    response_model=TaskTypeRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Update a task type (Admin only)",
)
async def update_task_type(
    task_id: uuid.UUID,
    data: TaskTypeUpdate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> TaskTypeRead:
    """Update editable fields of an existing task type."""
    updated = await service.update_task_type(task_id, data, current_user)
    return TaskTypeRead.model_validate(updated)


@router.delete(
    "/task-types/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
    summary="Delete a custom task type (Admin only)",
)
async def delete_task_type(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> None:
    """Permanently delete a custom task type if not in active use."""
    await service.delete_task_type(task_id, current_user)


# =============================================================================
# ARCHITECTURE FAMILIES ENDPOINTS
# =============================================================================

@router.get(
    "/architecture-families",
    response_model=list[ArchitectureFamilyRead],
    status_code=status.HTTP_200_OK,
    summary="List all configured architecture families",
)
async def list_architecture_families(
    active_only: bool = Query(False, description="Filter only active architecture families"),
    category: str | None = Query(None, description="Filter by high-level category (e.g. ocr, computer-vision, nlp)"),
    framework: str | None = Query(None, description="Filter by default framework (e.g. PyTorch, HuggingFace)"),
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> list[ArchitectureFamilyRead]:
    """Retrieve all architecture families, ordered by sort weight and name."""
    families = await service.list_architecture_families(
        active_only=active_only,
        category=category,
        framework=framework,
    )
    return [ArchitectureFamilyRead.model_validate(f) for f in families]


@router.get(
    "/architecture-families/{family_id}",
    response_model=ArchitectureFamilyRead,
    status_code=status.HTTP_200_OK,
    summary="Get an architecture family by UUID",
)
async def get_architecture_family(
    family_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> ArchitectureFamilyRead:
    """Retrieve a single architecture family by its primary key UUID."""
    family = await service.get_architecture_family(family_id)
    return ArchitectureFamilyRead.model_validate(family)


@router.post(
    "/architecture-families",
    response_model=ArchitectureFamilyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Create a custom architecture family (Admin only)",
)
async def create_architecture_family(
    data: ArchitectureFamilyCreate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> ArchitectureFamilyRead:
    """Register a new custom architecture family in the platform taxonomy."""
    new_family = await service.create_architecture_family(data, current_user)
    return ArchitectureFamilyRead.model_validate(new_family)


@router.put(
    "/architecture-families/{family_id}",
    response_model=ArchitectureFamilyRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Update an architecture family (Admin only)",
)
async def update_architecture_family(
    family_id: uuid.UUID,
    data: ArchitectureFamilyUpdate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> ArchitectureFamilyRead:
    """Update editable attributes of an architecture family."""
    updated = await service.update_architecture_family(family_id, data, current_user)
    return ArchitectureFamilyRead.model_validate(updated)


@router.delete(
    "/architecture-families/{family_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
    summary="Delete a custom architecture family (Admin only)",
)
async def delete_architecture_family(
    family_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> None:
    """Permanently delete a custom architecture family if not referenced by any model."""
    await service.delete_architecture_family(family_id, current_user)


# =============================================================================
# DOMAIN & CATEGORY ENDPOINTS
# =============================================================================

@router.get(
    "/categories",
    response_model=list[TaxonomyCategoryRead],
    status_code=status.HTTP_200_OK,
    summary="List all configured taxonomy categories / domains",
)
async def list_categories(
    active_only: bool = Query(False, description="Filter only active categories"),
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> list[TaxonomyCategoryRead]:
    """Retrieve all taxonomy categories, ordered by sort order and name."""
    categories = await service.list_categories(active_only=active_only)
    return [TaxonomyCategoryRead.model_validate(c) for c in categories]


@router.get(
    "/categories/{category_id}",
    response_model=TaxonomyCategoryRead,
    status_code=status.HTTP_200_OK,
    summary="Get a taxonomy category by UUID or slug",
)
async def get_category(
    category_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> TaxonomyCategoryRead:
    """Retrieve a single category by its UUID."""
    category = await service.get_category(category_id)
    return TaxonomyCategoryRead.model_validate(category)


@router.post(
    "/categories",
    response_model=TaxonomyCategoryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Create a custom taxonomy category (Admin only)",
)
async def create_category(
    data: TaxonomyCategoryCreate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> TaxonomyCategoryRead:
    """Register a new custom domain / category."""
    new_cat = await service.create_category(data, current_user)
    return TaxonomyCategoryRead.model_validate(new_cat)


@router.put(
    "/categories/{category_id}",
    response_model=TaxonomyCategoryRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Update a taxonomy category (Admin only)",
)
async def update_category(
    category_id: uuid.UUID,
    data: TaxonomyCategoryUpdate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> TaxonomyCategoryRead:
    """Update editable attributes of a taxonomy category."""
    updated = await service.update_category(category_id, data, current_user)
    return TaxonomyCategoryRead.model_validate(updated)


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
    summary="Delete a custom taxonomy category (Admin only)",
)
async def delete_category(
    category_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> None:
    """Permanently delete a custom category if not referenced."""
    await service.delete_category(category_id, current_user)


# =============================================================================
# MACHINE LEARNING FRAMEWORK ENDPOINTS
# =============================================================================

@router.get(
    "/frameworks",
    response_model=list[FrameworkTaxonomyRead],
    status_code=status.HTTP_200_OK,
    summary="List all configured ML frameworks",
)
async def list_frameworks(
    active_only: bool = Query(False, description="Filter only active frameworks"),
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> list[FrameworkTaxonomyRead]:
    """Retrieve all ML frameworks, ordered by sort order and name."""
    frameworks = await service.list_frameworks(active_only=active_only)
    return [FrameworkTaxonomyRead.model_validate(f) for f in frameworks]


@router.get(
    "/frameworks/{framework_id}",
    response_model=FrameworkTaxonomyRead,
    status_code=status.HTTP_200_OK,
    summary="Get a framework by UUID",
)
async def get_framework(
    framework_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> FrameworkTaxonomyRead:
    """Retrieve a single ML framework by its UUID."""
    framework = await service.get_framework(framework_id)
    return FrameworkTaxonomyRead.model_validate(framework)


@router.post(
    "/frameworks",
    response_model=FrameworkTaxonomyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Create a custom ML framework (Admin only)",
)
async def create_framework(
    data: FrameworkTaxonomyCreate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> FrameworkTaxonomyRead:
    """Register a new custom ML framework in the platform taxonomy."""
    new_fw = await service.create_framework(data, current_user)
    return FrameworkTaxonomyRead.model_validate(new_fw)


@router.put(
    "/frameworks/{framework_id}",
    response_model=FrameworkTaxonomyRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Update an ML framework (Admin only)",
)
async def update_framework(
    framework_id: uuid.UUID,
    data: FrameworkTaxonomyUpdate,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> FrameworkTaxonomyRead:
    """Update editable attributes of an ML framework."""
    updated = await service.update_framework(framework_id, data, current_user)
    return FrameworkTaxonomyRead.model_validate(updated)


@router.delete(
    "/frameworks/{framework_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
    summary="Delete a custom ML framework (Admin only)",
)
async def delete_framework(
    framework_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: TaxonomyService = Depends(get_taxonomy_service),
) -> None:
    """Permanently delete a custom ML framework if not referenced."""
    await service.delete_framework(framework_id, current_user)


