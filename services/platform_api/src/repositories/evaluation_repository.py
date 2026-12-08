"""Evaluation repository for quality gate evaluation records."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.enums import EvaluationStatus
from services.platform_api.src.models.evaluation import Evaluation
from services.platform_api.src.repositories.base import BaseRepository


class EvaluationRepository(BaseRepository[Evaluation]):
    """Repository handling database operations for Evaluation entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Evaluation, session)

    async def list_by_model_version(
        self,
        model_version_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Evaluation], int]:
        """Fetch paginated evaluations for a specific model version."""
        count_stmt = (
            select(func.count())
            .select_from(Evaluation)
            .where(Evaluation.model_version_id == model_version_id)
        )
        total_res = await self.session.execute(count_stmt)
        total = total_res.scalar() or 0

        stmt = (
            select(Evaluation)
            .where(Evaluation.model_version_id == model_version_id)
            .order_by(Evaluation.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all(), total

    async def get_all_for_model_version(
        self,
        model_version_id: uuid.UUID,
    ) -> Sequence[Evaluation]:
        """Fetch all evaluation runs associated with a model version."""
        stmt = (
            select(Evaluation)
            .where(Evaluation.model_version_id == model_version_id)
            .order_by(Evaluation.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count_passed_for_model_version(
        self,
        model_version_id: uuid.UUID,
    ) -> int:
        """Count number of passed evaluations for a model version."""
        stmt = (
            select(func.count())
            .select_from(Evaluation)
            .where(
                Evaluation.model_version_id == model_version_id,
                Evaluation.status == EvaluationStatus.PASSED,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0
