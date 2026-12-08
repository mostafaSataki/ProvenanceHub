"""Business service for Team, TeamMember, and Project organizational isolation."""

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    BadRequestError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    ForbiddenError,
)
from services.platform_api.src.core.security.rbac import Action, enforce_role_permission
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import AuditAction, ProjectPermission, UserRole
from services.platform_api.src.models.project import Project, ProjectShare
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.team_repository import (
    ProjectRepository,
    TeamRepository,
)
from services.platform_api.src.schemas.team import (
    ProjectCreate,
    ProjectShareCreate,
    ProjectShareRead,
    ProjectShareUpdate,
    ProjectUpdate,
    TeamCreate,
    TeamMemberCreate,
    TeamUpdate,
)
from services.platform_api.src.services.project_access_service import ProjectAccessService


class TeamService:
    """Service managing organizational teams, projects, and membership access control."""

    def __init__(
        self,
        session: AsyncSession,
        team_repo: TeamRepository | None = None,
        project_repo: ProjectRepository | None = None,
    ) -> None:
        self.session = session
        self.team_repo = team_repo or TeamRepository(session)
        self.project_repo = project_repo or ProjectRepository(session)
        self.access_service = ProjectAccessService(session)

    async def create_team(self, data: TeamCreate, current_user: User) -> Team:
        """Register a new organizational Team with caller as OWNER."""
        enforce_role_permission(current_user, Action.MANAGE_TEAM)

        existing = await self.team_repo.get_by_name(data.name)
        if existing:
            raise EntityAlreadyExistsError(f"Team with name '{data.name}' already exists.")

        team = Team(name=data.name, description=data.description)
        self.session.add(team)
        await self.session.flush()

        # Add creator as team OWNER
        await self.team_repo.add_member(team.id, current_user.id, role="OWNER")
        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Team",
                resource_id=str(team.id),
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=team.id,
                details={"name": team.name},
            )
        )
        await self.session.flush()
        return team

    async def get_team(self, team_id: uuid.UUID, current_user: User) -> Team:
        """Retrieve team by ID enforcing team isolation for non-admin callers."""
        team = await self.team_repo.get_by_id(team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {team_id} does not exist.")

        if current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            is_member = await self.team_repo.is_member(team_id, current_user.id)
            if not is_member:
                raise ForbiddenError(
                    f"User {current_user.id} does not have access to team {team_id}."
                )

        return team

    async def list_teams(
        self, current_user: User, offset: int = 0, limit: int = 50
    ) -> tuple[Sequence[Team], int]:
        """List teams accessible to current user."""
        if current_user.role in (UserRole.ADMIN, UserRole.AUDITOR):
            items = await self.team_repo.list(offset=offset, limit=limit)
            total = await self.team_repo.count()
            return items, total

        # Regular users only see teams they belong to
        user_teams = await self.team_repo.get_user_teams(current_user.id)
        return user_teams[offset : offset + limit], len(user_teams)

    async def update_team(
        self, team_id: uuid.UUID, data: TeamUpdate, current_user: User
    ) -> Team:
        """Update team attributes."""
        team = await self.team_repo.get_by_id(team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {team_id} does not exist.")

        if current_user.role not in (UserRole.ADMIN, UserRole.PLATFORM_ENGINEER):
            caller_member = await self.team_repo.get_member(team_id, current_user.id)
            if not caller_member or caller_member.role not in ("OWNER", "LEAD", "ADMIN"):
                raise ForbiddenError(
                    f"User {current_user.id} is not authorized to update team {team_id}."
                )

        if data.name is not None and data.name.strip() and data.name.strip() != team.name:
            existing = await self.team_repo.get_by_name(data.name.strip())
            if existing and existing.id != team.id:
                raise EntityAlreadyExistsError(
                    f"Team with name '{data.name.strip()}' already exists."
                )
            team.name = data.name.strip()

        if data.description is not None:
            team.description = data.description.strip() or None

        self.session.add(
            AuditEvent(
                action=AuditAction.UPDATE,
                resource_type="Team",
                resource_id=str(team.id),
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=team.id,
                details={"name": team.name},
            )
        )
        self.session.add(team)
        await self.session.flush()
        await self.session.refresh(team)
        return team

    async def delete_team(self, team_id: uuid.UUID, current_user: User) -> bool:
        """Delete team if no active projects are bound to it."""
        team = await self.team_repo.get_by_id(team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {team_id} does not exist.")

        if current_user.role not in (UserRole.ADMIN, UserRole.PLATFORM_ENGINEER):
            caller_member = await self.team_repo.get_member(team_id, current_user.id)
            if not caller_member or caller_member.role not in ("OWNER", "ADMIN"):
                raise ForbiddenError(
                    f"User {current_user.id} is not authorized to delete team {team_id}."
                )

        # Safety: Check if team has active projects
        _, count = await self.project_repo.list_by_team(team_id, limit=1)
        if count > 0:
            raise BadRequestError(
                f"Cannot delete team '{team.name}' because it contains {count} active project boundary/boundaries. "
                "Please delete or reassign its projects first."
            )

        # Delete all team memberships first
        members = await self.team_repo.list_members(team_id)
        for m in members:
            await self.session.delete(m)

        # Delete team
        await self.team_repo.delete(team)
        self.session.add(
            AuditEvent(
                action=AuditAction.DELETE,
                resource_type="Team",
                resource_id=str(team_id),
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=None,
                details={"name": team.name},
            )
        )
        await self.session.flush()
        return True

    async def add_member(
        self, team_id: uuid.UUID, data: TeamMemberCreate, current_user: User
    ) -> TeamMember:
        """Add user to team enforcing leadership or admin privileges."""
        team = await self.team_repo.get_by_id(team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {team_id} does not exist.")

        if current_user.role != UserRole.ADMIN:
            caller_member = await self.team_repo.get_member(team_id, current_user.id)
            if not caller_member or caller_member.role not in ("OWNER", "LEAD", "ADMIN"):
                raise ForbiddenError(
                    f"User {current_user.id} is not authorized to manage members of team {team_id}."
                )

        # Target user existence
        user = await self.session.get(User, data.user_id)
        if not user:
            raise EntityNotFoundError(f"User with ID {data.user_id} does not exist.")

        member = await self.team_repo.add_member(team_id, data.user_id, data.role)
        self.session.add(
            AuditEvent(
                action=AuditAction.PERMISSION_CHANGE,
                resource_type="TeamMember",
                resource_id=f"{team_id}:{data.user_id}",
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=team_id,
                details={
                    "operation": "add_member",
                    "target_user_id": str(data.user_id),
                    "role": data.role,
                },
            )
        )
        await self.session.flush()
        return member

    async def update_member_role(
        self, team_id: uuid.UUID, user_id: uuid.UUID, role: str, current_user: User
    ) -> TeamMember:
        """Update role of an existing team member."""
        team = await self.team_repo.get_by_id(team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {team_id} does not exist.")

        if current_user.role != UserRole.ADMIN:
            caller_member = await self.team_repo.get_member(team_id, current_user.id)
            if not caller_member or caller_member.role not in ("OWNER", "LEAD", "ADMIN"):
                raise ForbiddenError(
                    f"User {current_user.id} is not authorized to manage members of team {team_id}."
                )

        member = await self.team_repo.get_member(team_id, user_id)
        if not member:
            raise EntityNotFoundError(f"User {user_id} is not a member of team {team_id}.")

        clean_role = role.strip().upper()
        if clean_role not in ("OWNER", "LEAD", "MEMBER", "VIEWER"):
            clean_role = "MEMBER"

        old_role = member.role
        member.role = clean_role
        self.session.add(member)
        self.session.add(
            AuditEvent(
                action=AuditAction.PERMISSION_CHANGE,
                resource_type="TeamMember",
                resource_id=f"{team_id}:{user_id}",
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=team_id,
                details={
                    "operation": "update_member_role",
                    "target_user_id": str(user_id),
                    "previous_role": old_role,
                    "new_role": clean_role,
                },
            )
        )
        await self.session.flush()
        return member

    async def remove_member(
        self, team_id: uuid.UUID, user_id: uuid.UUID, current_user: User
    ) -> bool:
        """Remove user membership from team."""
        team = await self.team_repo.get_by_id(team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {team_id} does not exist.")

        if current_user.role != UserRole.ADMIN and current_user.id != user_id:
            caller_member = await self.team_repo.get_member(team_id, current_user.id)
            if not caller_member or caller_member.role not in ("OWNER", "LEAD", "ADMIN"):
                raise ForbiddenError(
                    f"User {current_user.id} is not authorized to remove members from team {team_id}."
                )

        removed = await self.team_repo.remove_member(team_id, user_id)
        if not removed:
            raise EntityNotFoundError(f"User {user_id} is not a member of team {team_id}.")

        self.session.add(
            AuditEvent(
                action=AuditAction.PERMISSION_CHANGE,
                resource_type="TeamMember",
                resource_id=f"{team_id}:{user_id}",
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=team_id,
                details={
                    "operation": "remove_member",
                    "target_user_id": str(user_id),
                },
            )
        )
        await self.session.flush()
        return True

    async def list_team_members(
        self, team_id: uuid.UUID, current_user: User
    ) -> Sequence[TeamMember]:
        """List members of a team enforcing team isolation."""
        await self.get_team(team_id, current_user)
        return await self.team_repo.list_members(team_id)

    async def create_project(self, data: ProjectCreate, current_user: User) -> Project:
        """Create a new project under a team enforcing membership and unique name."""
        enforce_role_permission(current_user, Action.CREATE_PROJECT)

        team = await self.team_repo.get_by_id(data.team_id)
        if not team:
            raise EntityNotFoundError(f"Team with ID {data.team_id} does not exist.")

        if current_user.role != UserRole.ADMIN:
            is_member = await self.team_repo.is_member(data.team_id, current_user.id)
            if not is_member:
                raise ForbiddenError(
                    f"User {current_user.id} is not a member of team {data.team_id}."
                )

        existing = await self.project_repo.get_by_name(data.team_id, data.name)
        if existing:
            raise EntityAlreadyExistsError(
                f"Project with name '{data.name}' already exists in team {data.team_id}."
            )

        project = Project(
            team_id=data.team_id,
            name=data.name,
            description=data.description,
            created_by=current_user.id,
        )
        self.session.add(project)
        await self.session.flush()

        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Project",
                resource_id=str(project.id),
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=data.team_id,
                details={"team_id": str(data.team_id), "name": data.name},
            )
        )
        await self.session.flush()
        return project

    async def get_project(self, project_id: uuid.UUID, current_user: User) -> Project:
        """Retrieve project by ID enforcing team isolation and multi-team sharing."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.VIEWER,
        )

        return project

    async def update_project(
        self, project_id: uuid.UUID, data: ProjectUpdate, current_user: User
    ) -> Project:
        """Update project name, description, or transfer to another team."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        # ADMIN permission on project required to update or transfer ownership
        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.ADMIN,
        )

        details: dict[str, str] = {}

        # Transfer team ownership
        if data.team_id is not None and data.team_id != project.team_id:
            target_team = await self.team_repo.get_by_id(data.team_id)
            if not target_team:
                raise EntityNotFoundError(f"Target team with ID {data.team_id} does not exist.")

            if current_user.role != UserRole.ADMIN:
                is_member = await self.team_repo.is_member(data.team_id, current_user.id)
                if not is_member:
                    raise ForbiddenError(
                        f"User {current_user.id} is not a member of target team {data.team_id}."
                    )

            target_name = data.name.strip() if data.name and data.name.strip() else project.name
            existing = await self.project_repo.get_by_name(data.team_id, target_name)
            if existing and existing.id != project.id:
                raise EntityAlreadyExistsError(
                    f"A project named '{target_name}' already exists in target team '{target_team.name}'."
                )

            # If target team was previously in project_shares, remove it (owner cannot be in shares)
            await self.project_repo.remove_share(project.id, data.team_id)

            old_team_id = project.team_id
            project.team_id = data.team_id
            details["transfer_from_team"] = str(old_team_id)
            details["transfer_to_team"] = str(data.team_id)

        # Name update
        if data.name is not None and data.name.strip() and data.name.strip() != project.name:
            existing = await self.project_repo.get_by_name(project.team_id, data.name.strip())
            if existing and existing.id != project.id:
                raise EntityAlreadyExistsError(
                    f"Project with name '{data.name.strip()}' already exists in team."
                )
            details["old_name"] = project.name
            project.name = data.name.strip()
            details["new_name"] = project.name

        # Description update
        if data.description is not None:
            project.description = data.description.strip() or None
            details["description_updated"] = "true"

        self.session.add(
            AuditEvent(
                action=AuditAction.UPDATE,
                resource_type="Project",
                resource_id=str(project.id),
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=project.team_id,
                details=details,
            )
        )
        self.session.add(project)
        await self.session.flush()
        await self.session.refresh(project)
        return project

    async def delete_project(self, project_id: uuid.UUID, current_user: User) -> bool:
        """Delete project if user has ADMIN permission."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.ADMIN,
        )

        from sqlalchemy import func, select

        from services.platform_api.src.models.dataset import Dataset
        from services.platform_api.src.models.model import Model

        # Guard: verify project contains no active models or datasets
        stmt_models = select(func.count()).select_from(Model).where(Model.project_id == project.id)
        res_models = await self.session.execute(stmt_models)
        models_count = res_models.scalar() or 0

        stmt_datasets = select(func.count()).select_from(Dataset).where(Dataset.project_id == project.id)
        res_datasets = await self.session.execute(stmt_datasets)
        datasets_count = res_datasets.scalar() or 0

        if models_count > 0 or datasets_count > 0:
            items = []
            if models_count > 0:
                items.append(f"{models_count} model(s)")
            if datasets_count > 0:
                items.append(f"{datasets_count} dataset(s)")
            from services.platform_api.src.core.exceptions import ConflictError
            raise ConflictError(
                f"Cannot delete project '{project.name}' because it contains {' and '.join(items)}. "
                "Delete or reassign these assets before deleting the project."
            )

        self.session.add(
            AuditEvent(
                action=AuditAction.DELETE,
                resource_type="Project",
                resource_id=str(project.id),
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=project.team_id,
                details={"name": project.name},
            )
        )
        await self.project_repo.delete(project)
        await self.session.flush()
        return True

    async def share_project(
        self, project_id: uuid.UUID, data: ProjectShareCreate, current_user: User
    ) -> ProjectShare:
        """Share project with another collaborating team."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.ADMIN,
        )

        if data.team_id == project.team_id:
            raise BadRequestError("Cannot share project with its own primary owner team.")

        target_team = await self.team_repo.get_by_id(data.team_id)
        if not target_team:
            raise EntityNotFoundError(f"Team with ID {data.team_id} does not exist.")

        existing_share = await self.project_repo.get_share(project_id, data.team_id)
        if existing_share:
            raise EntityAlreadyExistsError(
                f"Project '{project.name}' is already shared with team '{target_team.name}'."
            )

        share = await self.project_repo.add_share(
            project_id=project_id,
            team_id=data.team_id,
            permission=data.permission,
            granted_by=current_user.id,
        )

        self.session.add(
            AuditEvent(
                action=AuditAction.PERMISSION_CHANGE,
                resource_type="ProjectShare",
                resource_id=f"{project_id}:{data.team_id}",
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=project.team_id,
                details={
                    "operation": "share_project",
                    "target_team_id": str(data.team_id),
                    "target_team_name": target_team.name,
                    "permission": data.permission.value,
                },
            )
        )
        await self.session.flush()
        return share

    async def update_project_share(
        self,
        project_id: uuid.UUID,
        team_id: uuid.UUID,
        data: ProjectShareUpdate,
        current_user: User,
    ) -> ProjectShare:
        """Update permission granted to a collaborating team."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.ADMIN,
        )

        share = await self.project_repo.get_share(project_id, team_id)
        if not share:
            raise EntityNotFoundError(
                f"No sharing relationship found between project {project_id} and team {team_id}."
            )

        old_perm = share.permission
        share.permission = data.permission
        self.session.add(share)

        self.session.add(
            AuditEvent(
                action=AuditAction.PERMISSION_CHANGE,
                resource_type="ProjectShare",
                resource_id=f"{project_id}:{team_id}",
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=project.team_id,
                details={
                    "operation": "update_share_permission",
                    "old_permission": old_perm.value,
                    "new_permission": data.permission.value,
                },
            )
        )
        await self.session.flush()
        await self.session.refresh(share)
        return share

    async def unshare_project(
        self, project_id: uuid.UUID, team_id: uuid.UUID, current_user: User
    ) -> bool:
        """Revoke project sharing from a collaborating team."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.ADMIN,
        )

        removed = await self.project_repo.remove_share(project_id, team_id)
        if not removed:
            raise EntityNotFoundError(
                f"No sharing relationship found between project {project_id} and team {team_id}."
            )

        self.session.add(
            AuditEvent(
                action=AuditAction.PERMISSION_CHANGE,
                resource_type="ProjectShare",
                resource_id=f"{project_id}:{team_id}",
                user_id=current_user.id,
                user_name=current_user.username,
                team_id=project.team_id,
                details={
                    "operation": "unshare_project",
                    "revoked_team_id": str(team_id),
                },
            )
        )
        await self.session.flush()
        return True

    async def list_project_shares(
        self, project_id: uuid.UUID, current_user: User
    ) -> list[ProjectShareRead]:
        """List all collaborating teams shared with this project."""
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {project_id} does not exist.")

        await self.access_service.check_permission(
            project_id=project_id,
            user=current_user,
            required_permission=ProjectPermission.VIEWER,
        )

        shares = await self.project_repo.get_shares(project_id)
        results: list[ProjectShareRead] = []
        for s in shares:
            team = await self.team_repo.get_by_id(s.team_id)
            results.append(
                ProjectShareRead(
                    project_id=s.project_id,
                    team_id=s.team_id,
                    team_name=team.name if team else None,
                    permission=s.permission,
                    granted_by=s.granted_by,
                    created_at=s.created_at,
                    updated_at=s.updated_at,
                )
            )
        return results

    async def list_projects(
        self,
        current_user: User,
        team_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Project], int]:
        """List projects accessible to caller."""
        if team_id is not None:
            # Check team access
            if current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
                is_member = await self.team_repo.is_member(team_id, current_user.id)
                if not is_member:
                    raise ForbiddenError(
                        f"User {current_user.id} does not have access to team {team_id}."
                    )
            return await self.project_repo.list_by_team(team_id, offset=offset, limit=limit)

        if current_user.role in (UserRole.ADMIN, UserRole.AUDITOR):
            items = await self.project_repo.list(offset=offset, limit=limit)
            total = await self.project_repo.count()
            return items, total

        team_ids = list(await self.team_repo.get_user_team_ids(current_user.id))
        return await self.project_repo.list_by_teams(team_ids, offset=offset, limit=limit)

