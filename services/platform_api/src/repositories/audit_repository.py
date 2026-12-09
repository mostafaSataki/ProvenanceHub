"""Data access layer for append-only AuditEvent records."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import AuditAction
from services.platform_api.src.repositories.base import BaseRepository


class AuditRepository(BaseRepository[AuditEvent]):
    """Repository managing append-only persistence and query filtering for AuditEvent records."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(AuditEvent, session)

    async def record(self, event: AuditEvent) -> AuditEvent:
        """Append an audit event record to the immutable audit log."""
        self.session.add(event)
        await self.session.flush()
        return event

    @staticmethod
    def _build_conditions(
        *,
        action: AuditAction | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: uuid.UUID | None = None,
        team_id: uuid.UUID | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[Any]:
        conditions: list[Any] = []
        if action is not None:
            conditions.append(AuditEvent.action == action)
        if resource_type is not None:
            conditions.append(AuditEvent.resource_type == resource_type)
        if resource_id is not None:
            conditions.append(AuditEvent.resource_id == resource_id)
        if user_id is not None:
            conditions.append(AuditEvent.user_id == user_id)
        if team_id is not None:
            conditions.append(AuditEvent.team_id == team_id)
        if start_time is not None:
            conditions.append(AuditEvent.event_timestamp >= start_time)
        if end_time is not None:
            conditions.append(AuditEvent.event_timestamp <= end_time)
        return conditions

    async def query_events(
        self,
        *,
        action: AuditAction | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: uuid.UUID | None = None,
        team_id: uuid.UUID | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[AuditEvent], int]:
        """Query audit trail records with multi-attribute filtering, ordering, and pagination."""
        stmt = select(AuditEvent)
        count_stmt = select(func.count()).select_from(AuditEvent)

        conditions = self._build_conditions(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            team_id=team_id,
            start_time=start_time,
            end_time=end_time,
        )

        if conditions:
            stmt = stmt.where(*conditions)
            count_stmt = count_stmt.where(*conditions)

        # Count total matching rows
        count_res = await self.session.execute(count_stmt)
        total = count_res.scalar() or 0

        # Fetch paginated slice ordered descending by timestamp and id
        stmt = stmt.order_by(AuditEvent.event_timestamp.desc(), AuditEvent.id.desc())
        stmt = stmt.offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        items = result.scalars().all()

        return items, total

    async def get_stats(self) -> dict[str, int]:
        """Compute exact aggregate counts across all audit_events rows."""
        total_res = await self.session.execute(select(func.count()).select_from(AuditEvent))
        sec_res = await self.session.execute(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.action.in_([AuditAction.PERMISSION_CHANGE, AuditAction.DELETE]))
        )
        app_res = await self.session.execute(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.action.in_([AuditAction.APPROVE, AuditAction.REJECT]))
        )
        return {
            "total_events": int(total_res.scalar() or 0),
            "security_mutations": int(sec_res.scalar() or 0),
            "approvals_recorded": int(app_res.scalar() or 0),
        }

    async def query_events_for_export(
        self,
        *,
        action: AuditAction | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: uuid.UUID | None = None,
        team_id: uuid.UUID | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        limit: int = 5000,
    ) -> Sequence[AuditEvent]:
        """Query filtered audit events in chronological order for verifiable export."""
        stmt = select(AuditEvent)
        conditions = self._build_conditions(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            team_id=team_id,
            start_time=start_time,
            end_time=end_time,
        )
        if conditions:
            stmt = stmt.where(*conditions)
        stmt = stmt.order_by(AuditEvent.event_timestamp.asc(), AuditEvent.id.asc()).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_all_events_ordered(self) -> Sequence[AuditEvent]:
        """Fetch all audit events ordered strictly by ascending sequence ID."""
        stmt = (
            select(AuditEvent)
            .order_by(AuditEvent.id.asc())
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
