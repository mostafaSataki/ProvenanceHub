"""Pydantic schemas for Team, TeamMember, and Project entities."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TeamCreate(BaseModel):
    """Payload for creating a new Team."""

    name: str = Field(..., min_length=1, max_length=128, description="Unique team identifier name")
    description: str | None = Field(default=None, description="Optional team description")


class TeamUpdate(BaseModel):
    """Payload for updating team attributes."""

    name: str | None = Field(default=None, min_length=1, max_length=128, description="Updated team name")
    description: str | None = Field(default=None, description="Updated team description")


class TeamRead(BaseModel):
    """Team details representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


class TeamMemberCreate(BaseModel):
    """Payload for adding a user to a team."""

    user_id: UUID = Field(..., description="UUID of user to add to team")
    role: str = Field(
        default="MEMBER", max_length=32, description="Team-level role (e.g. OWNER, MEMBER)"
    )


class TeamMemberUpdate(BaseModel):
    """Payload for updating an existing team member's role."""

    role: str = Field(
        ..., min_length=1, max_length=32, description="Updated team-level role (e.g. OWNER, LEAD, MEMBER, VIEWER)"
    )


class TeamMemberRead(BaseModel):
    """Team membership representation."""

    model_config = ConfigDict(from_attributes=True)

    team_id: UUID
    user_id: UUID
    role: str
    joined_at: datetime
    username: str | None = None
    full_name: str | None = None
    email: str | None = None


from services.platform_api.src.models.enums import ProjectPermission


class ProjectCreate(BaseModel):
    """Payload for creating a project under a team."""

    team_id: UUID = Field(..., description="Owning team UUID")
    name: str = Field(
        ..., min_length=1, max_length=128, description="Project name, unique within team"
    )
    description: str | None = Field(default=None, description="Optional project description")


class ProjectUpdate(BaseModel):
    """Payload for updating project metadata or transferring to another team."""

    name: str | None = Field(default=None, min_length=1, max_length=128, description="Updated project name")
    description: str | None = Field(default=None, description="Updated project description")
    team_id: UUID | None = Field(default=None, description="Transfer project to target team UUID")


class ProjectShareCreate(BaseModel):
    """Payload for sharing a project with a collaborating team."""

    team_id: UUID = Field(..., description="Target team UUID to share project with")
    permission: ProjectPermission = Field(
        default=ProjectPermission.VIEWER,
        description="Access permission granted to the team (viewer, contributor, admin)",
    )


class ProjectShareUpdate(BaseModel):
    """Payload for updating permission level of a shared team."""

    permission: ProjectPermission = Field(
        ...,
        description="Updated permission level (viewer, contributor, admin)",
    )


class ProjectShareRead(BaseModel):
    """Representation of a project-team sharing association."""

    model_config = ConfigDict(from_attributes=True)

    project_id: UUID
    team_id: UUID
    team_name: str | None = None
    permission: ProjectPermission
    granted_by: UUID | None = None
    created_at: datetime
    updated_at: datetime | None = None


class ProjectRead(BaseModel):
    """Project details representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    team_id: UUID
    name: str
    description: str | None = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime | None = None

