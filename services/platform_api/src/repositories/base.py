"""Base generic repository for SQLAlchemy models."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.base import Base


class BaseRepository[ModelT: Base]:
    """Generic async repository providing standardized CRUD operations."""

    def __init__(self, model_cls: type[ModelT], session: AsyncSession) -> None:
        self.model_cls = model_cls
        self.session = session

    async def get_by_id(self, entity_id: uuid.UUID | int) -> ModelT | None:
        """Fetch entity by primary key ID."""
        return await self.session.get(self.model_cls, entity_id)

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        order_by: Any = None,
        **filters: Any,
    ) -> Sequence[ModelT]:
        """List entities matching optional filter kwargs with pagination."""
        stmt = select(self.model_cls)
        for key, value in filters.items():
            if hasattr(self.model_cls, key) and value is not None:
                stmt = stmt.filter(getattr(self.model_cls, key) == value)

        if order_by is not None:
            stmt = stmt.order_by(order_by)
        elif hasattr(self.model_cls, "created_at"):
            stmt = stmt.order_by(self.model_cls.created_at.desc())  # type: ignore[attr-defined]

        stmt = stmt.offset(offset).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count(self, **filters: Any) -> int:
        """Count total entities matching optional filter kwargs."""
        stmt = select(func.count()).select_from(self.model_cls)
        for key, value in filters.items():
            if hasattr(self.model_cls, key) and value is not None:
                stmt = stmt.filter(getattr(self.model_cls, key) == value)

        result = await self.session.execute(stmt)
        count_val = result.scalar()
        return count_val if count_val is not None else 0

    async def create(self, entity: ModelT) -> ModelT:
        """Add and flush entity into active session."""
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def delete(self, entity: ModelT | Any) -> None:
        """Delete entity from session. Supports both model instance or primary key ID."""
        target: ModelT | None
        if not isinstance(entity, self.model_cls):
            target = await self.get_by_id(entity)
            if target is None:
                return
        else:
            target = entity
        await self.session.delete(target)
        await self.session.flush()
