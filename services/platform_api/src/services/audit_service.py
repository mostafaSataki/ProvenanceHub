"""Business service managing append-only audit event logging and secure query inspection."""

import csv
import hashlib
import io
import json
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    EntityNotFoundError,
    ForbiddenError,
)
from services.platform_api.src.models.audit import (
    GENESIS_AUDIT_HASH,
    AuditEvent,
    compute_audit_event_hash,
)
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.audit_repository import AuditRepository
from services.platform_api.src.schemas.audit import AuditChainVerificationResult, AuditEventRead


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

    @staticmethod
    def _enforce_auditor_role(current_user: User) -> None:
        if current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            role_label = getattr(current_user.role, "value", current_user.role)
            raise ForbiddenError(
                f"User '{current_user.username}' with role '{role_label}' "
                "is not authorized to inspect audit logs. Requires ADMIN or AUDITOR role."
            )

    async def verify_chain(self, current_user: User) -> AuditChainVerificationResult:
        """Verify the cryptographic SHA-256 hash chain across all audit events."""
        self._enforce_auditor_role(current_user)
        events = await self.audit_repo.get_all_events_ordered()

        total_events = len(events)
        verified_events = 0
        legacy_unchained = 0
        chain_started = False
        expected_prev = GENESIS_AUDIT_HASH
        head_hash: str | None = None

        for ev in events:
            if not chain_started and ev.prev_hash is None and ev.event_hash is None:
                legacy_unchained += 1
                continue

            chain_started = True
            if ev.prev_hash is None or ev.event_hash is None:
                return AuditChainVerificationResult(
                    is_valid=False,
                    total_events=total_events,
                    verified_events=verified_events,
                    legacy_unchained_events=legacy_unchained,
                    head_hash=head_hash,
                    broken_at_id=ev.id,
                    failure_reason="Missing prev_hash or event_hash on chained audit record.",
                )

            if ev.prev_hash != expected_prev:
                return AuditChainVerificationResult(
                    is_valid=False,
                    total_events=total_events,
                    verified_events=verified_events,
                    legacy_unchained_events=legacy_unchained,
                    head_hash=head_hash,
                    broken_at_id=ev.id,
                    failure_reason=(
                        f"prev_hash mismatch (expected {expected_prev[:12]}..., "
                        f"found {ev.prev_hash[:12]}...)."
                    ),
                )

            expected_hash = compute_audit_event_hash(
                prev_hash=ev.prev_hash,
                event_timestamp=ev.event_timestamp,
                action=ev.action,
                user_id=ev.user_id,
                user_name=ev.user_name,
                team_id=ev.team_id,
                resource_type=ev.resource_type,
                resource_id=ev.resource_id,
                request_ip=ev.request_ip,
                user_agent=ev.user_agent,
                details=ev.details,
            )
            if ev.event_hash != expected_hash:
                return AuditChainVerificationResult(
                    is_valid=False,
                    total_events=total_events,
                    verified_events=verified_events,
                    legacy_unchained_events=legacy_unchained,
                    head_hash=head_hash,
                    broken_at_id=ev.id,
                    failure_reason="event_hash digest mismatch (record payload was modified).",
                )

            verified_events += 1
            expected_prev = ev.event_hash
            head_hash = ev.event_hash

        return AuditChainVerificationResult(
            is_valid=True,
            total_events=total_events,
            verified_events=verified_events,
            legacy_unchained_events=legacy_unchained,
            head_hash=head_hash,
        )

    async def get_stats(self, current_user: User) -> dict[str, Any]:
        """Retrieve exact database-wide audit statistics and live hash-chain validity."""
        self._enforce_auditor_role(current_user)
        stats = await self.audit_repo.get_stats()
        chain_status = await self.verify_chain(current_user)
        return {
            "totalEvents": stats["total_events"],
            "securityMutations": stats["security_mutations"],
            "approvalsRecorded": stats["approvals_recorded"],
            "tamperProofChainValid": chain_status.is_valid,
            "headHash": chain_status.head_hash,
        }

    async def export_events(
        self,
        current_user: User,
        *,
        export_format: str = "jsonl",
        action: AuditAction | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: uuid.UUID | None = None,
        team_id: uuid.UUID | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        limit: int = 5000,
    ) -> tuple[str, str, str]:
        """Export filtered audit events as JSONL or CSV with SHA-256 integrity digest."""
        self._enforce_auditor_role(current_user)
        events = await self.audit_repo.query_events_for_export(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            team_id=team_id,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
        )

        if export_format == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf, lineterminator="\n")
            writer.writerow(
                [
                    "id",
                    "event_timestamp",
                    "action",
                    "user_id",
                    "user_name",
                    "team_id",
                    "resource_type",
                    "resource_id",
                    "request_ip",
                    "user_agent",
                    "details",
                ]
            )
            for ev in events:
                item = AuditEventRead.model_validate(ev)
                writer.writerow(
                    [
                        item.id,
                        item.event_timestamp.isoformat(),
                        item.action.value,
                        str(item.user_id) if item.user_id else "",
                        item.user_name or "",
                        str(item.team_id) if item.team_id else "",
                        item.resource_type,
                        item.resource_id,
                        item.request_ip or "",
                        item.user_agent or "",
                        json.dumps(item.details, sort_keys=True),
                    ]
                )
            body = buf.getvalue()
            media_type = "text/csv; charset=utf-8"
        else:
            lines = [AuditEventRead.model_validate(ev).model_dump_json() for ev in events]
            body = ("\n".join(lines) + "\n") if lines else ""
            media_type = "application/x-ndjson; charset=utf-8"

        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        return body, media_type, digest
