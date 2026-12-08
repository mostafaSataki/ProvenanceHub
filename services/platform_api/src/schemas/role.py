"""Pydantic schemas for Role Definitions and Dynamic RBAC Permissions."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PermissionDescriptor(BaseModel):
    """Metadata describing a configurable platform operation permission."""

    action: str
    label: str
    category: str
    description: str


class RoleRead(BaseModel):
    """Schema representing an active platform role with its granted permissions."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    display_name: str
    description: str
    is_system: bool
    permissions: list[str]
    users_count: int = 0
    created_at: datetime
    updated_at: datetime | None = None


class RoleCreate(BaseModel):
    """Payload for creating a custom platform role."""

    name: str = Field(
        ...,
        min_length=2,
        max_length=64,
        pattern=r"^[A-Za-z0-9_]+$",
        description="Unique role identifier (e.g. AI_RESEARCHER, DATA_STEWARD)",
    )
    display_name: str = Field(..., min_length=2, max_length=128, description="Human-readable title")
    description: str = Field(default="", max_length=512, description="Role purpose explanation")
    permissions: list[str] = Field(default_factory=list, description="Granted Action names")


class RoleUpdate(BaseModel):
    """Payload for modifying an existing role's permissions or metadata."""

    display_name: str | None = Field(None, min_length=2, max_length=128)
    description: str | None = Field(None, max_length=512)
    permissions: list[str] | None = Field(None, description="Updated list of Action names")
