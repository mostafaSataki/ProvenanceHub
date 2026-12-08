"""Pydantic schemas for model quality gate evaluations."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.platform_api.src.models.enums import EvaluationStatus


class EvaluationCreate(BaseModel):
    """Payload to create an evaluation for a model version."""

    model_config = ConfigDict(extra="forbid")

    model_version_id: uuid.UUID = Field(..., description="Target model version ID to evaluate")
    eval_dataset_version_id: uuid.UUID = Field(
        ..., description="Immutable dataset version ID used as evaluation benchmark"
    )
    eval_type: str = Field(
        ..., min_length=1, max_length=64, description="Evaluation category or framework"
    )
    metrics: dict[str, Any] = Field(
        ..., description="Computed metric key-value pairs (e.g. {'accuracy': 0.94})"
    )
    thresholds: dict[str, Any] = Field(
        default_factory=dict,
        description="Required acceptance thresholds (e.g. {'accuracy': 0.90})",
    )
    report_artifact_uri: str | None = Field(
        None, max_length=512, description="Optional object storage URI to detailed report"
    )

    @field_validator("eval_type")
    @classmethod
    def validate_eval_type(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("eval_type cannot be empty")
        return v


class EvaluationRead(BaseModel):
    """Full representation of an Evaluation record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_version_id: uuid.UUID
    eval_dataset_version_id: uuid.UUID
    evaluator_id: uuid.UUID
    eval_type: str
    metrics: dict[str, Any]
    thresholds: dict[str, Any]
    status: EvaluationStatus
    report_artifact_uri: str | None
    created_at: datetime


class EvaluationListItem(BaseModel):
    """Brief summary of an Evaluation in listing endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_version_id: uuid.UUID
    eval_dataset_version_id: uuid.UUID
    evaluator_id: uuid.UUID
    eval_type: str
    status: EvaluationStatus
    metrics: dict[str, Any] = Field(default_factory=dict)
    thresholds: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

