"""Repository implementations for Experiment and TrainingRun entities."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.enums import RunStatus
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import TeamMember
from services.platform_api.src.repositories.base import BaseRepository


class ExperimentRepository(BaseRepository[Experiment]):
    """Data access layer for Experiment entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Experiment, session)

    async def get_by_project_and_name(self, project_id: uuid.UUID, name: str) -> Experiment | None:
        """Fetch experiment by unique (project_id, name)."""
        stmt = select(Experiment).where(
            Experiment.project_id == project_id, Experiment.name == name
        )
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


class TrainingRunRepository(BaseRepository[TrainingRun]):
    """Data access layer for TrainingRun entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(TrainingRun, session)

    async def get_by_mlflow_run_id(self, mlflow_run_id: str) -> TrainingRun | None:
        """Fetch training run by unique mlflow_run_id."""
        stmt = select(TrainingRun).where(TrainingRun.mlflow_run_id == mlflow_run_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_experiment(
        self,
        experiment_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
        status: RunStatus | None = None,
    ) -> tuple[Sequence[TrainingRun], int]:
        """Fetch paginated training runs for an experiment with total count."""
        base_query = select(TrainingRun).where(TrainingRun.experiment_id == experiment_id)
        count_query = (
            select(func.count())
            .select_from(TrainingRun)
            .where(TrainingRun.experiment_id == experiment_id)
        )

        if status is not None:
            base_query = base_query.where(TrainingRun.status == status)
            count_query = count_query.where(TrainingRun.status == status)

        base_query = base_query.order_by(TrainingRun.created_at.desc()).offset(offset).limit(limit)

        items_res = await self.session.execute(base_query)
        count_res = await self.session.execute(count_query)

        items = items_res.scalars().all()
        total = count_res.scalar() or 0
        return items, total

    async def list_all(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        status: RunStatus | None = None,
    ) -> tuple[Sequence[TrainingRun], int]:
        """Fetch paginated training runs across all experiments with total count."""
        base_query = select(TrainingRun)
        count_query = select(func.count()).select_from(TrainingRun)

        if status is not None:
            base_query = base_query.where(TrainingRun.status == status)
            count_query = count_query.where(TrainingRun.status == status)

        base_query = base_query.order_by(TrainingRun.created_at.desc()).offset(offset).limit(limit)

        items_res = await self.session.execute(base_query)
        count_res = await self.session.execute(count_query)

        items = items_res.scalars().all()
        total = count_res.scalar() or 0
        return items, total

