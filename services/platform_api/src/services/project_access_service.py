"""Centralized Authorization & Project Access Service.

Provides unified RBAC and Multi-Team isolation validation across
Primary Owner teams and Collaborating Shared teams.
"""

import uuid
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import ForbiddenError
from services.platform_api.src.models.enums import ProjectPermission, UserRole
from services.platform_api.src.models.project import Project, ProjectShare
from services.platform_api.src.models.team import TeamMember
from services.platform_api.src.models.user import User

_PERMISSION_WEIGHTS: Mapping[ProjectPermission, int] = {
    ProjectPermission.VIEWER: 1,
    ProjectPermission.CONTRIBUTOR: 2,
    ProjectPermission.ADMIN: 3,
}


class ProjectAccessService:
    """Centralized authorization service for project-level permissions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_permission(
        self, project_id: uuid.UUID, user: User
    ) -> ProjectPermission | None:
        """Compute the effective ProjectPermission for a given user on a project.

        Hierarchy:
        1. System Administrator (UserRole.ADMIN) -> Full ADMIN
        2. Primary Team (Project.team_id):
           - Role in (OWNER, LEAD, ADMIN) -> ADMIN
           - UserRole in (AUDITOR, VIEWER) -> VIEWER
           - Standard Team Member -> CONTRIBUTOR
        3. Collaborating Shared Teams (project_shares):
           - Highest granted permission among user's shared teams
        4. Global Auditor (UserRole.AUDITOR) -> Read-only VIEWER
        5. Non-members -> None (No access)
        """
        # 1. System Admin bypass
        if user.role == UserRole.ADMIN:
            return ProjectPermission.ADMIN

        # 2. Inspect project primary team
        stmt_proj = select(Project.team_id).where(Project.id == project_id)
        res_proj = await self.session.execute(stmt_proj)
        primary_team_id = res_proj.scalar_one_or_none()
        if not primary_team_id:
            return None

        # Check membership in primary team
        stmt_primary_member = select(TeamMember.role).where(
            TeamMember.team_id == primary_team_id,
            TeamMember.user_id == user.id,
        )
        res_primary = await self.session.execute(stmt_primary_member)
        primary_role = res_primary.scalar_one_or_none()

        if primary_role is not None:
            if primary_role in ("OWNER", "LEAD", "ADMIN"):
                return ProjectPermission.ADMIN
            if user.role in (UserRole.AUDITOR, UserRole.VIEWER):
                return ProjectPermission.VIEWER
            return ProjectPermission.CONTRIBUTOR

        # 3. Check shared teams for this project
        stmt_shares = (
            select(ProjectShare.permission)
            .join(TeamMember, TeamMember.team_id == ProjectShare.team_id)
            .where(
                ProjectShare.project_id == project_id,
                TeamMember.user_id == user.id,
            )
        )
        res_shares = await self.session.execute(stmt_shares)
        shared_perms = [row[0] for row in res_shares.all()]

        if shared_perms:
            # Pick highest permission
            highest = max(shared_perms, key=lambda p: _PERMISSION_WEIGHTS[p])
            # If user has global read-only role (AUDITOR or VIEWER), cap at VIEWER unless ADMIN role
            if user.role in (UserRole.AUDITOR, UserRole.VIEWER):
                return ProjectPermission.VIEWER
            return highest

        # 4. Global Auditor fallback (for cross-cutting compliance inspection)
        if user.role == UserRole.AUDITOR:
            return ProjectPermission.VIEWER

        return None

    async def check_permission(
        self,
        project_id: uuid.UUID,
        user: User,
        required_permission: ProjectPermission = ProjectPermission.VIEWER,
    ) -> bool:
        """Verify that the user possesses at least the required permission.

        Raises:
            ForbiddenError: If user has no access or insufficient permission.
        """
        effective_perm = await self.get_user_permission(project_id, user)
        if effective_perm is None:
            raise ForbiddenError(
                f"User '{user.username}' does not have access to project {project_id}."
            )

        if _PERMISSION_WEIGHTS[effective_perm] < _PERMISSION_WEIGHTS[required_permission]:
            raise ForbiddenError(
                f"User '{user.username}' has '{effective_perm.value}' access to project {project_id}, "
                f"but '{required_permission.value}' permission is required."
            )

        return True

    async def can_view(self, project_id: uuid.UUID, user: User) -> bool:
        """Check if user has at least read-only VIEWER access."""
        try:
            return await self.check_permission(project_id, user, ProjectPermission.VIEWER)
        except ForbiddenError:
            return False

    async def can_contribute(self, project_id: uuid.UUID, user: User) -> bool:
        """Check if user has at least CONTRIBUTOR access."""
        try:
            return await self.check_permission(project_id, user, ProjectPermission.CONTRIBUTOR)
        except ForbiddenError:
            return False

    async def can_admin(self, project_id: uuid.UUID, user: User) -> bool:
        """Check if user has ADMIN access on project."""
        try:
            return await self.check_permission(project_id, user, ProjectPermission.ADMIN)
        except ForbiddenError:
            return False
