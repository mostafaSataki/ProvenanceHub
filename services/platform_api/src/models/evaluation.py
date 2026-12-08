"""Evaluation domain model for quality gates."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Enum,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.models.base import Base, CreatedAtMixin, UUIDMixin
from services.platform_api.src.models.enums import EvaluationStatus

if TYPE_CHECKING:
    from services.platform_api.src.models.dataset import DatasetVersion
    from services.platform_api.src.models.model import ModelVersion
    from services.platform_api.src.models.user import User


class Evaluation(Base, UUIDMixin, CreatedAtMixin):
    """Evaluation run results attached to a model version."""

    __tablename__ = "evaluations"

    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    eval_dataset_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dataset_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    evaluator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    eval_type: Mapped[str] = mapped_column(String(64), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    thresholds: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[EvaluationStatus] = mapped_column(
        Enum(EvaluationStatus, name="evaluation_status", native_enum=False),
        nullable=False,
    )
    report_artifact_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)

    model_version: Mapped["ModelVersion"] = relationship(
        "ModelVersion",
        back_populates="evaluations",
    )
    eval_dataset_version: Mapped["DatasetVersion"] = relationship("DatasetVersion")
    evaluator: Mapped["User"] = relationship("User")

    __table_args__ = (
        Index("idx_evaluations_model_version", "model_version_id"),
        Index("idx_evaluations_status", "status"),
    )

    def __repr__(self) -> str:
        return (
            f"<Evaluation type={self.eval_type!r} "
            f"model_version_id={self.model_version_id} status={self.status.value}>"
        )
