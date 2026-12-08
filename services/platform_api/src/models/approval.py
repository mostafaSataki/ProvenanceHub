"""Approval and Promotion governance domain models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.models.base import Base, CreatedAtMixin, UUIDMixin
from services.platform_api.src.models.enums import (
    ApprovalDecision,
    ModelLifecycleState,
)

if TYPE_CHECKING:
    from services.platform_api.src.models.model import ModelVersion
    from services.platform_api.src.models.user import User


class Approval(Base, UUIDMixin, CreatedAtMixin):
    """Formal governance approval record for model version release."""

    __tablename__ = "approvals"

    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    decision: Mapped[ApprovalDecision] = mapped_column(
        Enum(ApprovalDecision, name="approval_decision", native_enum=False),
        default=ApprovalDecision.PENDING,
        nullable=False,
    )
    decision_notes: Mapped[str | None] = mapped_column(String, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    model_version: Mapped["ModelVersion"] = relationship(
        "ModelVersion",
        back_populates="approval",
    )
    requester: Mapped["User"] = relationship("User", foreign_keys=[requested_by])
    approver: Mapped["User | None"] = relationship("User", foreign_keys=[approver_id])

    __table_args__ = (
        UniqueConstraint("model_version_id", name="uq_model_version_approval"),
        Index("idx_approvals_model_version", "model_version_id"),
        Index("idx_approvals_decision", "decision"),
    )

    @property
    def lifecycle_state(self) -> ModelLifecycleState:
        if self.decision == ApprovalDecision.APPROVED:
            return ModelLifecycleState.APPROVED
        elif self.decision == ApprovalDecision.REJECTED:
            return ModelLifecycleState.REJECTED
        return ModelLifecycleState.PENDING_APPROVAL

    def decide(self, approver_id: uuid.UUID, decision: ApprovalDecision, notes: str = "") -> None:
        """Record formal decision by authorized approver."""
        self.approver_id = approver_id
        self.decision = decision
        self.decision_notes = notes
        self.decided_at = datetime.now()

    def __repr__(self) -> str:
        return f"<Approval model_version_id={self.model_version_id} decision={self.decision.value}>"


class Promotion(Base, UUIDMixin):
    """Model promotion event across lifecycle environments."""

    __tablename__ = "promotions"

    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    from_stage: Mapped[ModelLifecycleState] = mapped_column(
        Enum(ModelLifecycleState, name="model_lifecycle_state", native_enum=False),
        nullable=False,
    )
    to_stage: Mapped[ModelLifecycleState] = mapped_column(
        Enum(ModelLifecycleState, name="model_lifecycle_state", native_enum=False),
        nullable=False,
    )
    promoted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    promoted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    model_version: Mapped["ModelVersion"] = relationship(
        "ModelVersion",
        back_populates="promotions",
    )
    promoter: Mapped["User"] = relationship("User")

    __table_args__ = (Index("idx_promotions_model_version", "model_version_id"),)

    def __repr__(self) -> str:
        return f"<Promotion model_version_id={self.model_version_id} from={self.from_stage.value} to={self.to_stage.value}>"
