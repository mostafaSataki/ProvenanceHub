"""FastAPI router for Dynamic Roles & Permissions Management (Admin only)."""

import uuid

from fastapi import APIRouter, Depends, status

from services.platform_api.src.api.deps import get_current_user, get_role_service, require_admin
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.role import (
    PermissionDescriptor,
    RoleCreate,
    RoleRead,
    RoleUpdate,
)
from services.platform_api.src.services.role_service import RoleService

router = APIRouter(prefix="/roles", tags=["Roles & Dynamic Permissions"])


@router.get(
    "",
    response_model=list[RoleRead],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="List all roles and assigned permissions (Admin only)",
)
async def list_roles(
    service: RoleService = Depends(get_role_service),
) -> list[RoleRead]:
    """Retrieve all platform roles (system built-in and custom) with active permissions."""
    return await service.list_roles()


@router.get(
    "/permissions",
    response_model=list[PermissionDescriptor],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="List all configurable platform permissions (Admin only)",
)
async def list_permissions(
    service: RoleService = Depends(get_role_service),
) -> list[PermissionDescriptor]:
    """Retrieve the catalog of all available platform actions and operations."""
    return service.list_available_permissions()


@router.post(
    "",
    response_model=RoleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Create a custom platform role (Admin only)",
)
async def create_role(
    data: RoleCreate,
    current_user: User = Depends(get_current_user),
    service: RoleService = Depends(get_role_service),
) -> RoleRead:
    """Create a new custom role with assigned platform permissions."""
    role = await service.create_role(data, admin_user=current_user)
    return RoleRead.model_validate(role)


@router.get(
    "/{id}",
    response_model=RoleRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Get role details by ID (Admin only)",
)
async def get_role(
    id: uuid.UUID,
    service: RoleService = Depends(get_role_service),
) -> RoleRead:
    """Retrieve full configuration of a specific role."""
    role = await service.get_role_by_id(id)
    return RoleRead.model_validate(role)


@router.put(
    "/{id}",
    response_model=RoleRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Update role permissions or metadata (Admin only)",
)
async def update_role(
    id: uuid.UUID,
    data: RoleUpdate,
    current_user: User = Depends(get_current_user),
    service: RoleService = Depends(get_role_service),
) -> RoleRead:
    """Update role display name, description, or toggle permissions on/off."""
    role = await service.update_role(id, data, admin_user=current_user)
    return RoleRead.model_validate(role)


@router.delete(
    "/{id}",
    response_model=RoleRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Delete a custom role (Admin only)",
)
async def delete_role(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: RoleService = Depends(get_role_service),
) -> RoleRead:
    """Delete a custom role. System protected roles or roles in use cannot be deleted."""
    role = await service.delete_role(id, admin_user=current_user)
    return RoleRead.model_validate(role)
