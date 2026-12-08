"""FastAPI router for administrative User and Role management (Admin only)."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_user_service, require_admin
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.user import (
    UserAdminCreate,
    UserAdminRead,
    UserAdminUpdate,
)
from services.platform_api.src.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users & Admin Management"])


@router.get(
    "",
    response_model=PaginatedResponse[UserAdminRead],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="List all users with filtering (Admin only)",
)
async def list_users(
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(50, ge=1, le=100, description="Page size limit"),
    search: str | None = Query(None, description="Search term for username, email, or full name"),
    role: str | None = Query(None, description="Filter by platform role"),
    account_status: str | None = Query(None, alias="status", description="Filter by status (ACTIVE/SUSPENDED)"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    service: UserService = Depends(get_user_service),
) -> PaginatedResponse[UserAdminRead]:
    """Retrieve all users across the platform with filtering and search."""
    users, total = await service.list_users(
        offset=offset,
        limit=limit,
        search=search,
        role=role,
        status=account_status,
        is_active=is_active,
    )
    items = [UserAdminRead.model_validate(u) for u in users]
    return PaginatedResponse[UserAdminRead](
        items=items,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post(
    "",
    response_model=UserAdminRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
    summary="Create a new user (Admin only)",
)
async def create_user(
    data: UserAdminCreate,
    current_user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> UserAdminRead:
    """Create a new platform user with specified role and password."""
    user = await service.create_user(data, admin_user=current_user)
    return UserAdminRead.model_validate(user)


@router.get(
    "/{id}",
    response_model=UserAdminRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Get user details by ID (Admin only)",
)
async def get_user(
    id: uuid.UUID,
    service: UserService = Depends(get_user_service),
) -> UserAdminRead:
    """Retrieve full details of a specific user."""
    user = await service.get_user_by_id(id)
    return UserAdminRead.model_validate(user)


@router.patch(
    "/{id}",
    response_model=UserAdminRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Update user details, role, or status (Admin only)",
)
async def update_user(
    id: uuid.UUID,
    data: UserAdminUpdate,
    current_user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> UserAdminRead:
    """Update user information, assign new role, or change active status."""
    user = await service.update_user(id, data, admin_user=current_user)
    return UserAdminRead.model_validate(user)


@router.delete(
    "/{id}",
    response_model=UserAdminRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
    summary="Deactivate user and revoke sessions (Admin only)",
)
async def delete_user(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
) -> UserAdminRead:
    """Deactivate user, suspend status, and revoke all active sessions."""
    user = await service.delete_user(id, admin_user=current_user)
    return UserAdminRead.model_validate(user)
