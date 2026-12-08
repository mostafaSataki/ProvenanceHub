"""FastAPI router for Project catalog management and team isolation."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_team_service
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.team import (
    ProjectCreate,
    ProjectRead,
    ProjectShareCreate,
    ProjectShareRead,
    ProjectShareUpdate,
    ProjectUpdate,
)
from services.platform_api.src.services.team_service import TeamService

router = APIRouter(tags=["Projects & Isolation"])


@router.post(
    "/projects",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new project under a team",
)
async def create_project(
    data: ProjectCreate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> ProjectRead:
    """Create a new project under a team with membership and role validation."""
    project = await service.create_project(data, current_user)
    return ProjectRead.model_validate(project)


@router.get(
    "/projects",
    response_model=PaginatedResponse[ProjectRead],
    status_code=status.HTTP_200_OK,
    summary="List accessible projects",
)
async def list_projects(
    team_id: uuid.UUID | None = Query(None, description="Optional team filter"),
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[ProjectRead]:
    """List projects accessible to caller with pagination."""
    items, total = await service.list_projects(
        current_user=current_user,
        team_id=team_id,
        offset=offset,
        limit=limit,
    )
    item_reads = [ProjectRead.model_validate(p) for p in items]
    return PaginatedResponse[ProjectRead](
        items=item_reads,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/projects/{id}",
    response_model=ProjectRead,
    status_code=status.HTTP_200_OK,
    summary="Get project by ID",
)
async def get_project(
    id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> ProjectRead:
    """Retrieve project by ID with team isolation and multi-team collaboration check."""
    project = await service.get_project(id, current_user)
    return ProjectRead.model_validate(project)


@router.patch(
    "/projects/{id}",
    response_model=ProjectRead,
    status_code=status.HTTP_200_OK,
    summary="Update project metadata or transfer team ownership",
)
@router.put(
    "/projects/{id}",
    response_model=ProjectRead,
    status_code=status.HTTP_200_OK,
    summary="Update project metadata or transfer team ownership",
)
async def update_project(
    id: uuid.UUID,
    data: ProjectUpdate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> ProjectRead:
    """Update project name, description, or transfer to target team."""
    project = await service.update_project(id, data, current_user)
    return ProjectRead.model_validate(project)


@router.delete(
    "/projects/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a project",
)
async def delete_project(
    id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a project if caller has project admin permission."""
    await service.delete_project(id, current_user)


@router.get(
    "/projects/{id}/shares",
    response_model=list[ProjectShareRead],
    status_code=status.HTTP_200_OK,
    summary="List collaborating teams shared with this project",
)
async def list_project_shares(
    id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> list[ProjectShareRead]:
    """List all teams collaborating on this project and their permission levels."""
    return await service.list_project_shares(id, current_user)


@router.post(
    "/projects/{id}/shares",
    response_model=ProjectShareRead,
    status_code=status.HTTP_201_CREATED,
    summary="Share project with another team",
)
async def share_project(
    id: uuid.UUID,
    data: ProjectShareCreate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> ProjectShareRead:
    """Share project with a collaborating team at specified permission level."""
    share = await service.share_project(id, data, current_user)
    target_team = await service.team_repo.get_by_id(share.team_id)
    return ProjectShareRead(
        project_id=share.project_id,
        team_id=share.team_id,
        team_name=target_team.name if target_team else None,
        permission=share.permission,
        granted_by=share.granted_by,
        created_at=share.created_at,
        updated_at=share.updated_at,
    )


@router.patch(
    "/projects/{id}/shares/{team_id}",
    response_model=ProjectShareRead,
    status_code=status.HTTP_200_OK,
    summary="Update permission of a collaborating team",
)
@router.put(
    "/projects/{id}/shares/{team_id}",
    response_model=ProjectShareRead,
    status_code=status.HTTP_200_OK,
    summary="Update permission of a collaborating team",
)
async def update_project_share(
    id: uuid.UUID,
    team_id: uuid.UUID,
    data: ProjectShareUpdate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> ProjectShareRead:
    """Update permission level granted to a collaborating team."""
    share = await service.update_project_share(id, team_id, data, current_user)
    target_team = await service.team_repo.get_by_id(share.team_id)
    return ProjectShareRead(
        project_id=share.project_id,
        team_id=share.team_id,
        team_name=target_team.name if target_team else None,
        permission=share.permission,
        granted_by=share.granted_by,
        created_at=share.created_at,
        updated_at=share.updated_at,
    )


@router.delete(
    "/projects/{id}/shares/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke project sharing from a team",
)
async def unshare_project(
    id: uuid.UUID,
    team_id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> None:
    """Revoke collaborating team access from project."""
    await service.unshare_project(id, team_id, current_user)

