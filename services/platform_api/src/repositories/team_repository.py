"""Data access layer for Team, TeamMember, and Project entities."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from services.platform_api.src.models.enums import ProjectPermission
from services.platform_api.src.models.project import Project, ProjectShare
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.repositories.base import BaseRepository


class TeamRepository(BaseRepository[Team]):
    """Data access layer for Team organizational units and memberships."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Team, session)

    async def get_by_name(self, name: str) -> Team | None:
        """Fetch team by unique name."""
        stmt = select(Team).where(Team.name == name)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_user_teams(self, user_id: uuid.UUID) -> Sequence[Team]:
        """Fetch all teams that the given user belongs to."""
        stmt = (
            select(Team)
            .join(TeamMember, Team.id == TeamMember.team_id)
            .where(TeamMember.user_id == user_id)
            .order_by(Team.name)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_user_team_ids(self, user_id: uuid.UUID) -> set[uuid.UUID]:
        """Fetch set of team IDs for which user is an active member."""
        stmt = select(TeamMember.team_id).where(TeamMember.user_id == user_id)
        result = await self.session.execute(stmt)
        return set(result.scalars().all())

    async def is_member(self, team_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Check if user has an active membership in the team."""
        stmt = (
            select(func.count())
            .select_from(TeamMember)
            .where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        count = result.scalar()
        return bool(count and count > 0)

    async def get_member(self, team_id: uuid.UUID, user_id: uuid.UUID) -> TeamMember | None:
        """Fetch a specific TeamMember relationship."""
        stmt = (
            select(TeamMember)
            .options(joinedload(TeamMember.user))
            .where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_members(self, team_id: uuid.UUID) -> Sequence[TeamMember]:
        """List all members of a team with user details eagerly loaded."""
        stmt = (
            select(TeamMember)
            .options(joinedload(TeamMember.user))
            .where(TeamMember.team_id == team_id)
            .order_by(TeamMember.joined_at)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def add_member(
        self, team_id: uuid.UUID, user_id: uuid.UUID, role: str = "MEMBER"
    ) -> TeamMember:
        """Add a user as a member of a team."""
        existing = await self.get_member(team_id, user_id)
        if existing:
            existing.role = role
            self.session.add(existing)
            await self.session.flush()
            return existing

        member = TeamMember(team_id=team_id, user_id=user_id, role=role)
        self.session.add(member)
        await self.session.flush()
        return member

    async def remove_member(self, team_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Remove a user membership from a team."""
        member = await self.get_member(team_id, user_id)
        if not member:
            return False
        await self.session.delete(member)
        await self.session.flush()
        return True


class ProjectRepository(BaseRepository[Project]):
    """Data access layer for Project entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Project, session)

    async def get_by_name(self, team_id: uuid.UUID, name: str) -> Project | None:
        """Fetch project by unique (team_id, name)."""
        stmt = select(Project).where(Project.team_id == team_id, Project.name == name)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_team(
        self, team_id: uuid.UUID, offset: int = 0, limit: int = 50
    ) -> tuple[Sequence[Project], int]:
        """List projects belonging to a team."""
        stmt = (
            select(Project)
            .where(Project.team_id == team_id)
            .order_by(Project.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        count_stmt = select(func.count()).select_from(Project).where(Project.team_id == team_id)
        result = await self.session.execute(stmt)
        count_res = await self.session.execute(count_stmt)
        return result.scalars().all(), count_res.scalar() or 0

    async def list_by_teams(
        self, team_ids: list[uuid.UUID], offset: int = 0, limit: int = 50
    ) -> tuple[Sequence[Project], int]:
        """List projects belonging to or shared with any of the specified teams."""
        if not team_ids:
            return [], 0
        from services.platform_api.src.models.project import ProjectShare

        shared_subq = select(ProjectShare.project_id).where(ProjectShare.team_id.in_(team_ids))
        condition = or_(
            Project.team_id.in_(team_ids),
            Project.id.in_(shared_subq),
        )
        stmt = (
            select(Project)
            .where(condition)
            .order_by(Project.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        count_stmt = select(func.count()).select_from(Project).where(condition)
        result = await self.session.execute(stmt)
        count_res = await self.session.execute(count_stmt)
        return result.scalars().all(), count_res.scalar() or 0

    async def is_user_team_member(self, project_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Check if user belongs to the primary team or any shared team for the specified project."""
        from services.platform_api.src.models.project import ProjectShare

        team_subquery = (
            select(Project.team_id)
            .where(Project.id == project_id)
            .union(
                select(ProjectShare.team_id).where(ProjectShare.project_id == project_id)
            )
        )
        stmt = (
            select(func.count())
            .select_from(TeamMember)
            .where(
                TeamMember.user_id == user_id,
                TeamMember.team_id.in_(team_subquery),
            )
        )
        result = await self.session.execute(stmt)
        count = result.scalar()
        return bool(count and count > 0)

    async def get_shares(self, project_id: uuid.UUID) -> Sequence[ProjectShare]:
        """Fetch all shares for a given project."""
        from services.platform_api.src.models.project import ProjectShare

        stmt = (
            select(ProjectShare)
            .where(ProjectShare.project_id == project_id)
            .order_by(ProjectShare.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_share(self, project_id: uuid.UUID, team_id: uuid.UUID) -> ProjectShare | None:
        """Fetch single share record."""
        from services.platform_api.src.models.project import ProjectShare

        stmt = select(ProjectShare).where(
            ProjectShare.project_id == project_id,
            ProjectShare.team_id == team_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def add_share(
        self,
        project_id: uuid.UUID,
        team_id: uuid.UUID,
        permission: ProjectPermission,
        granted_by: uuid.UUID | None = None,
    ) -> ProjectShare:
        """Add a project share association."""
        from services.platform_api.src.models.project import ProjectShare

        share = ProjectShare(
            project_id=project_id,
            team_id=team_id,
            permission=permission,
            granted_by=granted_by,
        )
        self.session.add(share)
        await self.session.flush()
        await self.session.refresh(share)
        return share

    async def remove_share(self, project_id: uuid.UUID, team_id: uuid.UUID) -> bool:
        """Remove a project share association."""
        share = await self.get_share(project_id, team_id)
        if not share:
            return False
        await self.session.delete(share)
        await self.session.flush()
        return True

