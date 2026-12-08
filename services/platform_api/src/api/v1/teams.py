"""FastAPI router for organizational Team and TeamMember management."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_team_service
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.team import (
    TeamCreate,
    TeamMemberCreate,
    TeamMemberRead,
    TeamMemberUpdate,
    TeamRead,
    TeamUpdate,
)
from services.platform_api.src.services.team_service import TeamService

router = APIRouter(tags=["Teams & Organization"])


@router.post(
    "/teams",
    response_model=TeamRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new team",
)
async def create_team(
    data: TeamCreate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> TeamRead:
    """Create a new team, assigning caller as OWNER."""
    team = await service.create_team(data, current_user)
    return TeamRead.model_validate(team)


@router.get(
    "/teams",
    response_model=PaginatedResponse[TeamRead],
    status_code=status.HTTP_200_OK,
    summary="List accessible teams",
)
async def list_teams(
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[TeamRead]:
    """List teams accessible to current user with pagination."""
    items, total = await service.list_teams(current_user=current_user, offset=offset, limit=limit)
    item_reads = [TeamRead.model_validate(t) for t in items]
    return PaginatedResponse[TeamRead](
        items=item_reads,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/teams/{id}",
    response_model=TeamRead,
    status_code=status.HTTP_200_OK,
    summary="Get team by ID",
)
async def get_team(
    id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> TeamRead:
    """Retrieve team by ID with team isolation check."""
    team = await service.get_team(id, current_user)
    return TeamRead.model_validate(team)


@router.patch(
    "/teams/{id}",
    response_model=TeamRead,
    status_code=status.HTTP_200_OK,
    summary="Update an existing team",
)
@router.put(
    "/teams/{id}",
    response_model=TeamRead,
    status_code=status.HTTP_200_OK,
    summary="Update an existing team",
)
async def update_team(
    id: uuid.UUID,
    data: TeamUpdate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> TeamRead:
    """Update team name or description."""
    team = await service.update_team(id, data, current_user)
    return TeamRead.model_validate(team)


@router.delete(
    "/teams/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a team",
)
async def delete_team(
    id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a team if no active projects are bound to it."""
    await service.delete_team(id, current_user)


@router.post(
    "/teams/{id}/members",
    response_model=TeamMemberRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add member to team",
)
async def add_team_member(
    id: uuid.UUID,
    data: TeamMemberCreate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> TeamMemberRead:
    """Add a user as member to team."""
    member = await service.add_member(id, data, current_user)
    return TeamMemberRead.model_validate(member)


@router.get(
    "/teams/{id}/members",
    response_model=list[TeamMemberRead],
    status_code=status.HTTP_200_OK,
    summary="List members of a team",
)
async def list_team_members(
    id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> list[TeamMemberRead]:
    """List all members belonging to a team."""
    members = await service.list_team_members(id, current_user)
    return [
        TeamMemberRead(
            team_id=m.team_id,
            user_id=m.user_id,
            role=m.role,
            joined_at=m.joined_at,
            username=m.user.username if getattr(m, "user", None) else None,
            full_name=m.user.full_name if getattr(m, "user", None) else None,
            email=m.user.email if getattr(m, "user", None) else None,
        )
        for m in members
    ]


@router.put(
    "/teams/{id}/members/{user_id}",
    response_model=TeamMemberRead,
    status_code=status.HTTP_200_OK,
    summary="Update role of a team member",
)
@router.patch(
    "/teams/{id}/members/{user_id}",
    response_model=TeamMemberRead,
    status_code=status.HTTP_200_OK,
    summary="Update role of a team member",
)
async def update_team_member(
    id: uuid.UUID,
    user_id: uuid.UUID,
    data: TeamMemberUpdate,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> TeamMemberRead:
    """Update role of an existing team member."""
    member = await service.update_member_role(id, user_id, data.role, current_user)
    user = await service.session.get(User, user_id)
    return TeamMemberRead(
        team_id=member.team_id,
        user_id=member.user_id,
        role=member.role,
        joined_at=member.joined_at,
        username=user.username if user else None,
        full_name=user.full_name if user else None,
        email=user.email if user else None,
    )


@router.delete(
    "/teams/{id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove member from team",
)
async def remove_team_member(
    id: uuid.UUID,
    user_id: uuid.UUID,
    service: TeamService = Depends(get_team_service),
    current_user: User = Depends(get_current_user),
) -> None:
    """Remove user membership from team."""
    await service.remove_member(id, user_id, current_user)
