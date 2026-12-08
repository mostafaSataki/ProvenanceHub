"""Repository implementations for Model and ModelVersion entities."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from services.platform_api.src.models.enums import ModelLifecycleState
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import TeamMember
from services.platform_api.src.repositories.base import BaseRepository


class ModelRepository(BaseRepository[Model]):
    """Data access layer for Model catalog entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Model, session)

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        order_by: Any = None,
        **filters: Any,
    ) -> Sequence[Model]:
        """List models deferring the bulky model_card column for lightweight payload."""
        stmt = select(Model).options(defer(Model.model_card))
        for key, value in filters.items():
            if hasattr(Model, key) and value is not None:
                stmt = stmt.filter(getattr(Model, key) == value)

        if order_by is not None:
            stmt = stmt.order_by(order_by)
        elif hasattr(Model, "created_at"):
            stmt = stmt.order_by(Model.created_at.desc())

        stmt = stmt.offset(offset).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_by_name(self, project_id: uuid.UUID, name: str) -> Model | None:
        """Fetch model by unique (project_id, name) constraint."""
        stmt = select(Model).where(Model.project_id == project_id, Model.name == name)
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


class ModelVersionRepository(BaseRepository[ModelVersion]):
    """Data access layer for ModelVersion entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(ModelVersion, session)

    async def get_by_tag(self, model_id: uuid.UUID, version_tag: str) -> ModelVersion | None:
        """Fetch model version by unique (model_id, version_tag)."""
        stmt = select(ModelVersion).where(
            ModelVersion.model_id == model_id,
            ModelVersion.version_tag == version_tag,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_model(
        self,
        model_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
        lifecycle_state: ModelLifecycleState | None = None,
    ) -> tuple[Sequence[ModelVersion], int]:
        """Fetch paginated model versions for a model with total count."""
        base_query = select(ModelVersion).where(ModelVersion.model_id == model_id)
        count_query = (
            select(func.count()).select_from(ModelVersion).where(ModelVersion.model_id == model_id)
        )

        if lifecycle_state is not None:
            base_query = base_query.where(ModelVersion.lifecycle_state == lifecycle_state)
            count_query = count_query.where(ModelVersion.lifecycle_state == lifecycle_state)

        base_query = base_query.order_by(ModelVersion.created_at.desc()).offset(offset).limit(limit)

        items_res = await self.session.execute(base_query)
        count_res = await self.session.execute(count_query)

        items = items_res.scalars().all()
        total = count_res.scalar() or 0
        return items, total
