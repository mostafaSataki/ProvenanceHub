"""Pydantic schemas for append-only audit trail logging and queries."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from services.platform_api.src.models.enums import AuditAction


class AuditEventRead(BaseModel):
    """Full representation of an immutable audit trail record."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Unique incremental audit sequence identifier")
    event_timestamp: datetime = Field(..., description="UTC timestamp of the audited operation")
    action: AuditAction = Field(..., description="Audit action category")
    user_id: uuid.UUID | None = Field(None, description="UUID of user initiating the action")
    user_name: str | None = Field(None, description="Human-readable username of the initiator")
    team_id: uuid.UUID | None = Field(None, description="Associated team UUID if scoped to a team")
    resource_type: str = Field(..., description="Entity category (e.g. Model, Dataset, Approval)")
    resource_id: str = Field(..., description="Identifier or primary key of the target resource")
    request_ip: str | None = Field(None, description="Remote IP address of the client request")
    user_agent: str | None = Field(None, description="HTTP User-Agent of the calling client")
    details: dict[str, Any] = Field(
        default_factory=dict, description="Contextual action metadata and payload snapshot"
    )
    prev_hash: str | None = Field(None, description="SHA-256 hash of the preceding audit event")
    event_hash: str | None = Field(None, description="SHA-256 digest of this audit event")


class AuditChainVerificationResult(BaseModel):
    """Cryptographic verification report for the append-only audit hash chain."""

    is_valid: bool
    total_events: int
    verified_events: int
    legacy_unchained_events: int = 0
    head_hash: str | None = None
    broken_at_id: int | None = None
    failure_reason: str | None = None


class AuditEventCreate(BaseModel):
    """Payload to record an append-only audit event."""

    model_config = ConfigDict(extra="forbid")

    action: AuditAction = Field(..., description="Audit action category")
    resource_type: str = Field(..., min_length=1, max_length=64, description="Target resource type")
    resource_id: str = Field(..., min_length=1, max_length=128, description="Target resource ID")
    user_id: uuid.UUID | None = Field(None, description="Optional initiating user UUID")
    user_name: str | None = Field(None, max_length=64, description="Optional initiator username")
    team_id: uuid.UUID | None = Field(None, description="Optional team scope UUID")
    request_ip: str | None = Field(None, max_length=45, description="Client IP address")
    user_agent: str | None = Field(None, description="Client User-Agent header")
    details: dict[str, Any] = Field(
        default_factory=dict, description="Structured contextual metadata"
    )
