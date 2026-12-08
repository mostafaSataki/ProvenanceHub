"""Pydantic schemas for administrative User management."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from services.platform_api.src.models.enums import UserRole


class UserAdminRead(BaseModel):
    """Administrative detailed user response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    email: str
    full_name: str
    role: str
    status: str = "ACTIVE"
    is_active: bool = True
    auth_provider: str = "local"
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None


class UserAdminCreate(BaseModel):
    """Payload for administrator creating a new platform user."""

    username: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_.-]+$",
        description="Unique username alphanumeric with hyphens, dots, or underscores",
    )
    email: str = Field(..., min_length=5, max_length=255, description="Valid corporate email")
    full_name: str = Field(..., min_length=2, max_length=255, description="Full display name")
    password: str = Field(..., min_length=8, max_length=128, description="Initial user password")
    role: str = Field(default=UserRole.ML_ENGINEER.value, min_length=1, max_length=64, description="Assigned platform role")
    status: str = Field(default="ACTIVE", description="Account status: ACTIVE or SUSPENDED")
    is_active: bool = Field(default=True, description="Whether account is active")


class UserAdminUpdate(BaseModel):
    """Payload for administrator updating an existing platform user."""

    full_name: str | None = Field(None, min_length=2, max_length=255)
    email: str | None = Field(None, min_length=5, max_length=255)
    role: str | None = Field(None, min_length=1, max_length=64, description="New platform role")
    status: str | None = Field(None, description="Account status (ACTIVE, SUSPENDED)")
    is_active: bool | None = Field(None, description="Active status flag")
    password: str | None = Field(None, min_length=8, max_length=128, description="Reset password")
