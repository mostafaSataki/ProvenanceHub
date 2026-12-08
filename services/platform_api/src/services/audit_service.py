"""Business service managing append-only audit event logging and secure query inspection."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    EntityNotFoundError,
    ForbiddenError,
)
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.audit_repository import AuditRepository


class AuditService:
    """Service encapsulating immutable audit event generation, persistence, and RBAC query inspection."""

    def __init__(
        self,
        session: AsyncSession,
        audit_repo: AuditRepository | None = None,
    ) -> None:
        self.session = session
        self.audit_repo = audit_repo or AuditRepository(session)

    async def record_event(
        self,
        *,
        action: AuditAction,
        resource_type: str,
        resource_id: str,
        user_id: uuid.UUID | None = None,
        user_name: str | None = None,
        team_id: uuid.UUID | None = None,
        request_ip: str | None = None,
        user_agent: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        """Record an immutable audit event record in the audit trail."""
        event = AuditEvent(
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            user_id=user_id,
            user_name=user_name,
            team_id=team_id,
            request_ip=request_ip,
            user_agent=user_agent,
            details=details or {},
        )
        return await self.audit_repo.record(event)

    async def list_events(
        self,
        current_user: User,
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
        """Query paginated audit trail events. Strictly limited to ADMIN and AUDITOR roles."""
        if current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            raise ForbiddenError(
                f"User '{current_user.username}' with role '{current_user.role.value}' "
                "is not authorized to inspect audit logs. Requires ADMIN or AUDITOR role."
            )

        return await self.audit_repo.query_events(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            team_id=team_id,
            start_time=start_time,
            end_time=end_time,
            offset=offset,
            limit=limit,
        )

    async def get_event(self, event_id: int, current_user: User) -> AuditEvent:
        """Fetch a specific audit trail event by its ID. Strictly limited to ADMIN and AUDITOR roles."""
        if current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            raise ForbiddenError(
                f"User '{current_user.username}' with role '{current_user.role.value}' "
                "is not authorized to inspect audit logs. Requires ADMIN or AUDITOR role."
            )

        event = await self.audit_repo.get_by_id(event_id)
        if not event:
            raise EntityNotFoundError(f"AuditEvent with ID {event_id} does not exist.")

        return event
