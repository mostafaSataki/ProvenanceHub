"""Model and ModelVersion domain models with immutability and lifecycle guards."""

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.core.exceptions import (
    ImmutabilityViolationError,
    StateTransitionError,
)
from services.platform_api.src.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDMixin
from services.platform_api.src.models.enums import (
    FROZEN_MODEL_STATES,
    VALID_MODEL_TRANSITIONS,
    ModelLifecycleState,
)

if TYPE_CHECKING:
    from services.platform_api.src.models.approval import Approval, Promotion
    from services.platform_api.src.models.evaluation import Evaluation
    from services.platform_api.src.models.experiment import TrainingRun
    from services.platform_api.src.models.project import Project
    from services.platform_api.src.models.user import User


class Model(Base, UUIDMixin, TimestampMixin):
    """Model catalog entity."""

    __tablename__ = "models"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    model_card: Mapped[str | None] = mapped_column(Text, nullable=True)
    framework: Mapped[str] = mapped_column(String(64), nullable=False)  # PyTorch, vLLM, etc.
    architecture_family: Mapped[str] = mapped_column(String(128), nullable=False)  # YOLO, Transformer, LayoutLM, etc.
    architecture_class: Mapped[str | None] = mapped_column(String(128), nullable=True)  # LayoutLMv3ForTokenClassification, etc.
    model_variant: Mapped[str | None] = mapped_column(String(128), nullable=True)  # DocLayout-YOLO, YOLO11, etc.
    runtime_engine: Mapped[str | None] = mapped_column(String(64), nullable=True)  # TensorRT, vLLM, Triton, etc.
    model_format: Mapped[str | None] = mapped_column(String(64), nullable=True)  # Safetensors, ONNX, PyTorch, GGUF, etc.
    architecture: Mapped[str | None] = mapped_column(String(128), nullable=True)  # Legacy column for backward compatibility
    parameter_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Backward-compatibility fallback: if architecture passed without architecture_family
        if "architecture" in kwargs and "architecture_family" not in kwargs:
            kwargs["architecture_family"] = kwargs["architecture"]
        if "architecture_family" in kwargs and "architecture" not in kwargs:
            kwargs["architecture"] = kwargs.get("architecture_class") or kwargs["architecture_family"]
        super().__init__(*args, **kwargs)

    project: Mapped["Project"] = relationship("Project", back_populates="models")
    owner: Mapped["User"] = relationship("User")
    versions: Mapped[list["ModelVersion"]] = relationship(
        "ModelVersion",
        back_populates="model",
        cascade="all, delete-orphan",
        foreign_keys="ModelVersion.model_id",
    )

    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_project_model_name"),
        Index("idx_models_project_id", "project_id"),
    )

    @property
    def effective_architecture(self) -> str:
        return self.architecture_class or self.architecture_family

    def __repr__(self) -> str:
        return f"<Model name={self.name!r} family={self.architecture_family!r} class={self.architecture_class!r}>"


class ModelVersion(Base, UUIDMixin, CreatedAtMixin):
    """Specific immutable version release of an AI model."""

    __tablename__ = "model_versions"

    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("models.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    training_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("training_runs.id", ondelete="RESTRICT"),
        nullable=True,
    )
    base_model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    quantization: Mapped[str | None] = mapped_column(String(32), nullable=True)
    storage_provider: Mapped[str] = mapped_column(
        String(32), default="rustfs", server_default=text("'rustfs'"), nullable=False
    )
    bucket: Mapped[str | None] = mapped_column(String(128), nullable=True)
    object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    storage_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    weights_checksum_sha256: Mapped[str] = mapped_column(String(64), default="", nullable=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="READY", nullable=False)
    checksum_calculated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=True,
    )
    lifecycle_state: Mapped[ModelLifecycleState] = mapped_column(
        Enum(ModelLifecycleState, name="model_lifecycle_state", native_enum=False),
        default=ModelLifecycleState.DRAFT,
        nullable=False,
    )
    is_frozen: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON,
        default=dict,
        nullable=False,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    model: Mapped["Model"] = relationship(
        "Model",
        back_populates="versions",
        foreign_keys=[model_id],
    )
    base_model_version: Mapped["ModelVersion | None"] = relationship(
        "ModelVersion",
        remote_side="ModelVersion.id",
        foreign_keys=[base_model_version_id],
    )
    training_run: Mapped["TrainingRun | None"] = relationship(
        "TrainingRun",
        foreign_keys=[training_run_id],
    )
    creator: Mapped["User"] = relationship("User")
    evaluations: Mapped[list["Evaluation"]] = relationship(
        "Evaluation",
        back_populates="model_version",
        cascade="all, delete-orphan",
    )
    approval: Mapped["Approval | None"] = relationship(
        "Approval",
        back_populates="model_version",
        uselist=False,
    )
    promotions: Mapped[list["Promotion"]] = relationship(
        "Promotion",
        back_populates="model_version",
    )

    __table_args__ = (
        UniqueConstraint("model_id", "version_tag", name="uq_model_version_tag"),
        Index("idx_model_versions_model_id", "model_id"),
        Index("idx_model_versions_training_run", "training_run_id"),
        Index("idx_model_versions_state", "lifecycle_state"),
        Index("idx_model_versions_status", "status"),
    )

    def transition_to(self, target_state: ModelLifecycleState, reason: str = "") -> None:
        """Safely transition lifecycle state according to state machine rules."""
        allowed_targets = VALID_MODEL_TRANSITIONS.get(self.lifecycle_state, set())
        if target_state not in allowed_targets:
            raise StateTransitionError(
                f"Invalid transition for ModelVersion {self.id}: "
                f"{self.lifecycle_state.value} -> {target_state.value}"
            )
        self.lifecycle_state = target_state
        if target_state in FROZEN_MODEL_STATES:
            self.is_frozen = True

    def __repr__(self) -> str:
        return f"<ModelVersion tag={self.version_tag!r} state={self.lifecycle_state.value}>"


# Immutability validation hooks for ModelVersion
@event.listens_for(ModelVersion, "before_update")
def validate_model_version_update(mapper: Any, connection: Any, target: ModelVersion) -> None:
    from sqlalchemy.orm import attributes

    history_frozen = attributes.get_history(target, "is_frozen")
    was_already_frozen = bool(history_frozen.unchanged and history_frozen.unchanged[0])

    if was_already_frozen or target.lifecycle_state in FROZEN_MODEL_STATES:
        immutable_fields = [
            "version_tag",
            "weights_checksum_sha256",
            "storage_uri",
            "size_bytes",
            "training_run_id",
            "base_model_version_id",
            "model_id",
        ]
        for field in immutable_fields:
            hist = attributes.get_history(target, field)
            if hist.has_changes():
                # Allow promotion transition from staging to official-models when entering RELEASED state
                if (
                    field == "storage_uri"
                    and target.lifecycle_state == ModelLifecycleState.RELEASED
                    and target.storage_uri.startswith("s3://official-models/")
                ):
                    continue
                raise ImmutabilityViolationError(
                    f"ModelVersion {target.id} is immutable in state {target.lifecycle_state.value}. "
                    f"Field '{field}' cannot be modified."
                )


@event.listens_for(ModelVersion, "before_delete")
def validate_model_version_delete(mapper: Any, connection: Any, target: ModelVersion) -> None:
    if target.is_frozen or target.lifecycle_state != ModelLifecycleState.DRAFT:
        raise ImmutabilityViolationError(
            f"ModelVersion {target.id} is in state {target.lifecycle_state.value} and cannot be deleted."
        )
