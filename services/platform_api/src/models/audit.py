"""Append-only audit trail domain model."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from services.platform_api.src.core.exceptions import ImmutabilityViolationError
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import AuditAction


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

    __table_args__ = (
        Index("idx_audit_events_timestamp", "event_timestamp"),
        Index("idx_audit_events_resource", "resource_type", "resource_id"),
        Index("idx_audit_events_user", "user_id"),
    )

    def __repr__(self) -> str:
        return (
            f"<AuditEvent id={self.id} action={self.action.value} "
            f"resource={self.resource_type}:{self.resource_id}>"
        )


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
