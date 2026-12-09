"""Append-only audit trail domain model with tamper-evident SHA-256 hash chaining."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Engine,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    event,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.platform_api.src.core.exceptions import ImmutabilityViolationError
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import AuditAction

GENESIS_AUDIT_HASH = "0" * 64


def normalize_audit_timestamp(ts: datetime) -> str:
    """Normalize a timestamp to canonical UTC ISO-8601 with microsecond precision."""
    if ts.tzinfo is None:
        utc_ts = ts.replace(tzinfo=UTC)
    else:
        utc_ts = ts.astimezone(UTC)
    return utc_ts.isoformat(timespec="microseconds")


def compute_audit_event_hash(
    *,
    prev_hash: str,
    event_timestamp: datetime,
    action: AuditAction | str,
    user_id: uuid.UUID | None,
    user_name: str | None,
    team_id: uuid.UUID | None,
    resource_type: str,
    resource_id: str,
    request_ip: str | None,
    user_agent: str | None,
    details: dict[str, Any] | None,
) -> str:
    """Compute deterministic SHA-256 digest linking an audit record to its predecessor."""
    action_value = action.value if isinstance(action, AuditAction) else str(action)
    canonical_payload = {
        "prev_hash": prev_hash,
        "event_timestamp": normalize_audit_timestamp(event_timestamp),
        "action": action_value,
        "user_id": str(user_id) if user_id is not None else None,
        "user_name": user_name,
        "team_id": str(team_id) if team_id is not None else None,
        "resource_type": resource_type,
        "resource_id": str(resource_id),
        "request_ip": request_ip,
        "user_agent": user_agent,
        "details": details or {},
    }
    encoded = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class AuditEvent(Base):
    """Immutable, append-only audit event record."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    event_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction, name="audit_action", native_enum=False),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("teams.id", ondelete="SET NULL"),
        nullable=True,
    )
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    request_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        Index("idx_audit_events_timestamp", "event_timestamp"),
        Index("idx_audit_events_resource", "resource_type", "resource_id"),
        Index("idx_audit_events_user", "user_id"),
        Index("idx_audit_events_event_hash", "event_hash"),
    )

    def __repr__(self) -> str:
        return (
            f"<AuditEvent id={self.id} action={self.action.value} "
            f"resource={self.resource_type}:{self.resource_id}>"
        )


@event.listens_for(AuditEvent, "before_insert")
def populate_audit_hash_chain(mapper: Any, connection: Any, target: AuditEvent) -> None:
    """Populate deterministic timestamp and SHA-256 hash chain before inserting."""
    if target.event_timestamp is None:
        target.event_timestamp = datetime.now(UTC)
    elif target.event_timestamp.tzinfo is None:
        target.event_timestamp = target.event_timestamp.replace(tzinfo=UTC)
    else:
        target.event_timestamp = target.event_timestamp.astimezone(UTC)

    last_hash = connection.info.get("_audit_last_hash")
    if last_hash is None:
        stmt = select(AuditEvent.event_hash).order_by(AuditEvent.id.desc()).limit(1)
        last_hash = connection.execute(stmt).scalar_one_or_none() or GENESIS_AUDIT_HASH

    target.prev_hash = last_hash
    target.event_hash = compute_audit_event_hash(
        prev_hash=last_hash,
        event_timestamp=target.event_timestamp,
        action=target.action,
        user_id=target.user_id,
        user_name=target.user_name,
        team_id=target.team_id,
        resource_type=target.resource_type,
        resource_id=target.resource_id,
        request_ip=target.request_ip,
        user_agent=target.user_agent,
        details=target.details,
    )
    connection.info["_audit_last_hash"] = target.event_hash


@event.listens_for(Engine, "commit")
@event.listens_for(Engine, "rollback")
def clear_audit_hash_cache(conn: Any) -> None:
    """Clear per-transaction audit hash cache on transaction end."""
    conn.info.pop("_audit_last_hash", None)


# Strict append-only immutability enforcement
@event.listens_for(AuditEvent, "before_update")
def validate_audit_update(mapper: Any, connection: Any, target: AuditEvent) -> None:
    raise ImmutabilityViolationError(
        "Audit records are strictly append-only and cannot be updated."
    )


@event.listens_for(AuditEvent, "before_delete")
def validate_audit_delete(mapper: Any, connection: Any, target: AuditEvent) -> None:
    raise ImmutabilityViolationError(
        "Audit records are strictly append-only and cannot be deleted."
    )
