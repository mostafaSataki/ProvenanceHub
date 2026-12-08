"""Dataset and DatasetVersion domain models with immutability guards."""

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    event,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.core.exceptions import (
    ImmutabilityViolationError,
    StateTransitionError,
)
from services.platform_api.src.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDMixin
from services.platform_api.src.models.enums import (
    FROZEN_DATASET_STATES,
    VALID_DATASET_TRANSITIONS,
    DatasetLifecycleState,
)

if TYPE_CHECKING:
    from services.platform_api.src.models.experiment import TrainingRun
    from services.platform_api.src.models.model import ModelVersion
    from services.platform_api.src.models.project import Project
    from services.platform_api.src.models.user import User


class Dataset(Base, UUIDMixin, TimestampMixin):
    """Dataset catalog entity."""

    __tablename__ = "datasets"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    format: Mapped[str] = mapped_column(String(64), nullable=False)  # parquet, jsonl, etc.
    lakefs_repo: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    project: Mapped["Project"] = relationship("Project", back_populates="datasets")
    creator: Mapped["User"] = relationship("User")
    versions: Mapped[list["DatasetVersion"]] = relationship(
        "DatasetVersion",
        back_populates="dataset",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_project_dataset_name"),
        Index("idx_datasets_project_id", "project_id"),
    )

    def __repr__(self) -> str:
        return f"<Dataset name={self.name!r} format={self.format!r}>"


class DatasetVersion(Base, UUIDMixin, CreatedAtMixin):
    """Immutable version snapshot of a dataset."""

    __tablename__ = "dataset_versions"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    lakefs_repo: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lakefs_branch: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lakefs_commit_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    storage_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    record_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source_model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    generation_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("training_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    lifecycle_state: Mapped[DatasetLifecycleState] = mapped_column(
        Enum(DatasetLifecycleState, name="dataset_lifecycle_state", native_enum=False),
        default=DatasetLifecycleState.REGISTERED,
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

    dataset: Mapped["Dataset"] = relationship("Dataset", back_populates="versions")
    creator: Mapped["User"] = relationship("User")
    source_model_version: Mapped["ModelVersion | None"] = relationship(
        "ModelVersion", foreign_keys=[source_model_version_id]
    )
    generation_run: Mapped["TrainingRun | None"] = relationship(
        "TrainingRun", foreign_keys=[generation_run_id]
    )

    __table_args__ = (
        UniqueConstraint("dataset_id", "version_tag", name="uq_dataset_version"),
        Index("idx_dataset_versions_dataset_id", "dataset_id"),
        Index("idx_dataset_versions_checksum", "checksum_sha256"),
        Index("idx_dataset_versions_source_model", "source_model_version_id"),
    )

    def transition_to(self, target_state: DatasetLifecycleState, reason: str = "") -> None:
        """Safely transition lifecycle state according to state machine rules."""
        allowed_targets = VALID_DATASET_TRANSITIONS.get(self.lifecycle_state, set())
        if target_state not in allowed_targets:
            raise StateTransitionError(
                f"Invalid transition for DatasetVersion {self.id}: "
                f"{self.lifecycle_state.value} -> {target_state.value}"
            )
        self.lifecycle_state = target_state
        if target_state in FROZEN_DATASET_STATES:
            self.is_frozen = True

    def freeze(self) -> None:
        """Freeze dataset version making it completely immutable."""
        self.is_frozen = True
        if self.lifecycle_state == DatasetLifecycleState.REGISTERED:
            self.lifecycle_state = DatasetLifecycleState.VERSIONED

    def __repr__(self) -> str:
        return f"<DatasetVersion tag={self.version_tag!r} state={self.lifecycle_state.value}>"


# Immutability validation hooks for DatasetVersion
@event.listens_for(DatasetVersion, "before_update")
def validate_dataset_version_update(mapper: Any, connection: Any, target: DatasetVersion) -> None:
    from sqlalchemy.orm import attributes

    # If already frozen, deny modifications to core lineage and payload fields
    history_frozen = attributes.get_history(target, "is_frozen")
    was_already_frozen = bool(history_frozen.unchanged and history_frozen.unchanged[0])

    if was_already_frozen or target.is_frozen or target.lifecycle_state in FROZEN_DATASET_STATES:
        immutable_fields = [
            "version_tag",
            "checksum_sha256",
            "storage_uri",
            "size_bytes",
            "lakefs_commit_id",
            "dataset_id",
        ]
        for field in immutable_fields:
            hist = attributes.get_history(target, field)
            if hist.has_changes():
                raise ImmutabilityViolationError(
                    f"DatasetVersion {target.id} is frozen in state {target.lifecycle_state.value}. "
                    f"Field '{field}' cannot be modified."
                )


@event.listens_for(DatasetVersion, "before_delete")
def validate_dataset_version_delete(mapper: Any, connection: Any, target: DatasetVersion) -> None:
    if target.is_frozen or target.lifecycle_state != DatasetLifecycleState.REGISTERED:
        raise ImmutabilityViolationError(
            f"DatasetVersion {target.id} is in state {target.lifecycle_state.value} and cannot be deleted."
        )
