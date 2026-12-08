"""Repositories for model approval governance and promotion events."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.approval import Approval, Promotion
from services.platform_api.src.models.enums import ApprovalDecision
from services.platform_api.src.repositories.base import BaseRepository


class ApprovalRepository(BaseRepository[Approval]):
    """Repository handling database operations for Approval entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Approval, session)

    async def get_by_model_version_id(self, model_version_id: uuid.UUID) -> Approval | None:
        """Fetch formal approval record by model version ID."""
        stmt = select(Approval).where(Approval.model_version_id == model_version_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_pending(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Approval], int]:
        """Fetch paginated pending approval requests."""
        count_stmt = (
            select(func.count())
            .select_from(Approval)
            .where(Approval.decision == ApprovalDecision.PENDING)
        )
        total_res = await self.session.execute(count_stmt)
        total = total_res.scalar() or 0

        stmt = (
            select(Approval)
            .where(Approval.decision == ApprovalDecision.PENDING)
            .order_by(Approval.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all(), total

    async def list_all(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Approval], int]:
        """Fetch all paginated approval requests."""
        count_stmt = select(func.count()).select_from(Approval)
        total_res = await self.session.execute(count_stmt)
        total = total_res.scalar() or 0

        stmt = select(Approval).order_by(Approval.created_at.desc()).offset(offset).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all(), total



class PromotionRepository(BaseRepository[Promotion]):
    """Repository handling database operations for Promotion entities."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Promotion, session)

    async def list_by_model_version(
        self,
        model_version_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Promotion], int]:
        """Fetch paginated promotion history for a specific model version."""
        count_stmt = (
            select(func.count())
            .select_from(Promotion)
            .where(Promotion.model_version_id == model_version_id)
        )
        total_res = await self.session.execute(count_stmt)
        total = total_res.scalar() or 0

        stmt = (
            select(Promotion)
            .where(Promotion.model_version_id == model_version_id)
            .order_by(Promotion.promoted_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all(), total
