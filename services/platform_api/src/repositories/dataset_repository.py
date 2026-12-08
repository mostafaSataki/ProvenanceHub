"""Repository implementations for Dataset and DatasetVersion entities."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import DatasetLifecycleState
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import TeamMember
from services.platform_api.src.repositories.base import BaseRepository


class DatasetRepository(BaseRepository[Dataset]):
    """Data access layer for Dataset catalog entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Dataset, session)

    async def get_by_name(self, project_id: uuid.UUID, name: str) -> Dataset | None:
        """Fetch dataset by unique (project_id, name)."""
        stmt = select(Dataset).where(Dataset.project_id == project_id, Dataset.name == name)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_project(self, project_id: uuid.UUID) -> Project | None:
        """Fetch project by ID."""
        return await self.session.get(Project, project_id)

    async def is_user_team_member(self, project_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Verify if a user is a member of the primary team or any shared team of the project."""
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

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        project_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Dataset], int]:
        """List datasets belonging to projects the user is authorized to access."""
        from services.platform_api.src.models.project import ProjectShare

        user_teams_subquery = select(TeamMember.team_id).where(TeamMember.user_id == user_id)
        shared_projects_subquery = select(ProjectShare.project_id).where(
            ProjectShare.team_id.in_(user_teams_subquery)
        )
        accessible_projects_subquery = select(Project.id).where(
            Project.team_id.in_(user_teams_subquery)
            | Project.id.in_(shared_projects_subquery)
        )

        conditions = [Dataset.project_id.in_(accessible_projects_subquery)]
        if project_id is not None:
            conditions.append(Dataset.project_id == project_id)

        stmt = (
            select(Dataset)
            .where(*conditions)
            .order_by(Dataset.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        items = res.scalars().all()

        count_stmt = select(func.count()).select_from(Dataset).where(*conditions)
        c_res = await self.session.execute(count_stmt)
        total = c_res.scalar() or 0

        return items, total


class DatasetVersionRepository(BaseRepository[DatasetVersion]):
    """Data access layer for DatasetVersion entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(DatasetVersion, session)

    async def get_by_tag(self, dataset_id: uuid.UUID, version_tag: str) -> DatasetVersion | None:
        """Fetch dataset version by unique (dataset_id, version_tag)."""
        stmt = select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset_id,
            DatasetVersion.version_tag == version_tag,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_checksum(
        self, dataset_id: uuid.UUID, checksum_sha256: str
    ) -> DatasetVersion | None:
        """Fetch dataset version by checksum within dataset."""
        stmt = select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset_id,
            DatasetVersion.checksum_sha256 == checksum_sha256,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_dataset(
        self,
        dataset_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
        lifecycle_state: DatasetLifecycleState | None = None,
    ) -> tuple[Sequence[DatasetVersion], int]:
        """Fetch paginated dataset versions with total count."""
        base_query = select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id)
        count_query = (
            select(func.count())
            .select_from(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset_id)
        )

        if lifecycle_state is not None:
            base_query = base_query.where(DatasetVersion.lifecycle_state == lifecycle_state)
            count_query = count_query.where(DatasetVersion.lifecycle_state == lifecycle_state)

        base_query = (
            base_query.order_by(DatasetVersion.created_at.desc()).offset(offset).limit(limit)
        )

        items_res = await self.session.execute(base_query)
        count_res = await self.session.execute(count_query)

        items = items_res.scalars().all()
        total = count_res.scalar() or 0
        return items, total
