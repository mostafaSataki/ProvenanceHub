"""Pydantic schemas for TrainingRun tracking and MLflow integration."""

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.platform_api.src.models.enums import RunStatus

GIT_COMMIT_REGEX = re.compile(r"^[0-9a-fA-F]{40}$")


class TrainingRunCreate(BaseModel):
    """Payload to register a new TrainingRun."""

    model_config = ConfigDict(extra="ignore")

    experiment_id: uuid.UUID = Field(..., description="Target experiment ID")
    run_name: str = Field(
        ..., min_length=1, max_length=128, description="Name for the training run"
    )
    mlflow_run_id: str | None = Field(
        None, max_length=64, description="Optional pre-existing MLflow run ID"
    )
    dataset_version_id: uuid.UUID | None = Field(None, description="Input dataset version ID")
    base_model_version_id: uuid.UUID | None = Field(
        None, description="Base model version if fine-tuning"
    )
    git_repo_url: str = Field(..., min_length=1, max_length=512, description="Git repository URL")
    git_commit_hash: str = Field(..., description="40-character hexadecimal Git commit SHA")
    git_branch: str | None = Field("main", max_length=128, description="Git branch name")
    training_config: dict[str, Any] = Field(
        default_factory=dict, description="Training configuration"
    )
    hyperparameters: dict[str, Any] = Field(
        default_factory=dict, description="Hyperparameter dictionary"
    )
    hardware_info: dict[str, Any] = Field(
        default_factory=dict, description="GPU and host hardware metadata"
    )
    environment_info: dict[str, Any] = Field(
        default_factory=dict, description="Software environment details"
    )

    @field_validator("run_name")
    @classmethod
    def validate_run_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Run name cannot be empty")
        return v

    @field_validator("git_commit_hash")
    @classmethod
    def validate_git_commit(cls, v: str) -> str:
        v = v.strip()
        if not GIT_COMMIT_REGEX.match(v):
            raise ValueError("git_commit_hash must be a valid 40-character hexadecimal commit hash")
        return v.lower()


class TrainingRunRead(BaseModel):
    """Full TrainingRun representation returned by API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    experiment_id: uuid.UUID
    run_name: str
    mlflow_run_id: str | None
    dataset_version_id: uuid.UUID | None
    base_model_version_id: uuid.UUID | None
    git_repo_url: str
    git_commit_hash: str
    git_branch: str | None
    training_config: dict[str, Any]
    hyperparameters: dict[str, Any]
    metrics: dict[str, Any]
    hardware_info: dict[str, Any]
    environment_info: dict[str, Any]
    status: RunStatus
    started_at: datetime | None
    ended_at: datetime | None
    created_by: uuid.UUID
    created_at: datetime
    dataset_name: str | None = None
    dataset_version_tag: str | None = None
    base_model_name: str | None = None


class RunMetricLog(BaseModel):
    """Payload to log metrics for an active run."""

    model_config = ConfigDict(extra="forbid")

    metrics: dict[str, float] = Field(..., description="Key-value dictionary of numeric metrics")
    step: int | None = Field(None, ge=0, description="Optional training step index")
    timestamp: int | None = Field(None, ge=0, description="Optional epoch millisecond timestamp")


class RunArtifactLog(BaseModel):
    """Payload to log an artifact reference for a run."""

    model_config = ConfigDict(extra="forbid")

    artifact_path: str = Field(
        ..., min_length=1, max_length=256, description="Logical artifact path within run"
    )
    storage_uri: str = Field(
        ..., min_length=5, max_length=512, description="Storage URI (s3://...)"
    )
    checksum_sha256: str | None = Field(None, description="Optional SHA-256 checksum of artifact")
    size_bytes: int | None = Field(None, ge=0, description="Optional artifact size in bytes")


class RunStatusUpdate(BaseModel):
    """Payload to update/terminate a training run's status."""

    model_config = ConfigDict(extra="forbid")

    status: RunStatus = Field(..., description="Target status: COMPLETED, FAILED, or KILLED")
    error_message: str | None = Field(None, description="Optional error or failure reason")


class RunMockDataSeed(BaseModel):
    """Payload to seed realistic mock telemetry data into a training run."""

    model_config = ConfigDict(extra="ignore")

    status: RunStatus = Field(default=RunStatus.RUNNING, description="Target run status")
    reset_empty: bool = Field(default=False, description="Reset run to empty PENDING state")

