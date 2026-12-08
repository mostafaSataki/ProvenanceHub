"""Experiment and TrainingRun domain models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDMixin
from services.platform_api.src.models.enums import RunStatus

if TYPE_CHECKING:
    from services.platform_api.src.models.dataset import DatasetVersion
    from services.platform_api.src.models.model import ModelVersion
    from services.platform_api.src.models.project import Project
    from services.platform_api.src.models.user import User


class Experiment(Base, UUIDMixin, TimestampMixin):
    """Experiment entity organizing training runs within a project."""

    __tablename__ = "experiments"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    project: Mapped["Project"] = relationship("Project", back_populates="experiments")
    creator: Mapped["User"] = relationship("User")
    runs: Mapped[list["TrainingRun"]] = relationship(
        "TrainingRun",
        back_populates="experiment",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_project_experiment_name"),
        Index("idx_experiments_project_id", "project_id"),
    )

    def __repr__(self) -> str:
        return f"<Experiment name={self.name!r} project_id={self.project_id}>"


class TrainingRun(Base, UUIDMixin, CreatedAtMixin):
    """Training run tracking code, dataset, MLflow, and hyperparameters."""

    __tablename__ = "training_runs"

    experiment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("experiments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    run_name: Mapped[str] = mapped_column(String(128), nullable=False)
    mlflow_run_id: Mapped[str | None] = mapped_column(
        String(64),
        unique=True,
        nullable=True,
        index=True,
    )
    dataset_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dataset_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    base_model_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("model_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    git_repo_url: Mapped[str] = mapped_column(String(512), nullable=False)
    git_commit_hash: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    git_branch: Mapped[str | None] = mapped_column(String(128), nullable=True)
    training_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    hyperparameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    hardware_info: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    environment_info: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[RunStatus] = mapped_column(
        Enum(RunStatus, name="run_status", native_enum=False),
        default=RunStatus.PENDING,
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    experiment: Mapped["Experiment"] = relationship("Experiment", back_populates="runs")
    dataset_version: Mapped["DatasetVersion | None"] = relationship(
        "DatasetVersion",
        foreign_keys=[dataset_version_id],
    )
    base_model_version: Mapped["ModelVersion | None"] = relationship(
        "ModelVersion",
        foreign_keys=[base_model_version_id],
    )
    creator: Mapped["User"] = relationship("User")

    __table_args__ = (
        Index("idx_training_runs_experiment_id", "experiment_id"),
        Index("idx_training_runs_git_commit", "git_commit_hash"),
    )

    @property
    def dataset_name(self) -> str | None:
        if isinstance(self.training_config, dict) and "dataset_name" in self.training_config:
            return self.training_config["dataset_name"]
        return getattr(self, "_dataset_name", None)

    @dataset_name.setter
    def dataset_name(self, value: str | None) -> None:
        self._dataset_name = value

    @property
    def dataset_version_tag(self) -> str | None:
        if isinstance(self.training_config, dict) and "dataset_version_tag" in self.training_config:
            return self.training_config["dataset_version_tag"]
        return getattr(self, "_dataset_version_tag", None)

    @dataset_version_tag.setter
    def dataset_version_tag(self, value: str | None) -> None:
        self._dataset_version_tag = value

    @property
    def base_model_name(self) -> str | None:
        if isinstance(self.training_config, dict) and "base_model_name" in self.training_config:
            return self.training_config["base_model_name"]
        return getattr(self, "_base_model_name", None)

    @base_model_name.setter
    def base_model_name(self, value: str | None) -> None:
        self._base_model_name = value

    def __repr__(self) -> str:
        return f"<TrainingRun name={self.run_name!r} status={self.status.value}>"
