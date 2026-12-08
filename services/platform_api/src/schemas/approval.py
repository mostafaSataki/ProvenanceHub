"""Pydantic schemas for formal model approval and promotion governance."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from services.platform_api.src.models.enums import (
    ApprovalDecision,
    ModelLifecycleState,
)


class ApprovalRequestCreate(BaseModel):
    """Payload to request formal governance review for a model version."""

    model_config = ConfigDict(extra="ignore")

    model_version_id: uuid.UUID = Field(..., description="Target model version ID")
    notes: str | None = Field(None, description="Optional request notes or justification")


class ApprovalDecisionCreate(BaseModel):
    """Payload submitted by authorized approver to approve or reject a model."""

    model_config = ConfigDict(extra="forbid")

    decision: ApprovalDecision = Field(..., description="Decision: APPROVED or REJECTED")
    notes: str = Field(default="", description="Approver comments or justification")


class ApprovalRead(BaseModel):
    """Full representation of a model version approval record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_version_id: uuid.UUID
    requested_by: uuid.UUID
    approver_id: uuid.UUID | None
    decision: ApprovalDecision
    decision_notes: str | None
    decided_at: datetime | None
    created_at: datetime
    lifecycle_state: ModelLifecycleState | None = None


class PromotionCreate(BaseModel):
    """Payload to promote an approved model version to a target stage."""

    model_config = ConfigDict(extra="forbid")

    to_stage: ModelLifecycleState = Field(
        ..., description="Target environment stage (e.g. RELEASED, DEPLOYED)"
    )
    notes: str | None = Field(None, description="Promotion justification or deployment notes")


class PromotionRead(BaseModel):
    """Full representation of a model version promotion event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_version_id: uuid.UUID
    from_stage: ModelLifecycleState
    to_stage: ModelLifecycleState
    promoted_by: uuid.UUID
    notes: str | None
    promoted_at: datetime
