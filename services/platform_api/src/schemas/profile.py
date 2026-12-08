"""Pydantic schemas for User Profile and Account Management."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class UserProfileResponse(BaseModel):
    """User profile overview schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    email: str
    full_name: str
    avatar_url: str | None = None
    team: str = "AI Platform"
    role: str
    status: str = "Active"
    last_login: datetime | None = None
    created_at: datetime
    auth_provider: str = "sso"
    is_idp_managed: bool = True


class UserProfileUpdate(BaseModel):
    """Editable profile fields.

    Role, Team, Username, Email, and Status cannot be modified by user.
    """

    model_config = ConfigDict(extra="ignore")

    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    avatar_url: str | None = Field(default=None, max_length=512)
    role: str | None = None
    team: str | None = None


class UserPermissionsResponse(BaseModel):
    """User team, role, projects and active operational permissions."""

    team: str
    role: str
    projects: list[str]
    permissions: dict[str, str]


class UserActivityItem(BaseModel):
    """Recent account activity audit record."""

    id: int
    timestamp: datetime
    action: str
    resource_type: str
    resource_id: str
    description: str
    details: dict[str, Any] = Field(default_factory=dict)


class UserSessionItem(BaseModel):
    """Active session / device entry."""

    id: uuid.UUID
    client_device: str
    ip_address_approx: str | None = None
    created_at: datetime
    last_active_at: datetime
    is_current: bool = False


class ApiTokenCreateRequest(BaseModel):
    """Request payload for personal API token generation."""

    name: str = Field(..., min_length=1, max_length=128, description="Human-readable token name")
    expires_in_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Expiration in days (maximum 365 days; permanent tokens disallowed)",
    )
    scopes: list[str] = Field(
        default_factory=list,
        description="Optional granular permission scopes (cannot exceed user role)",
    )


class ApiTokenCreateResponse(BaseModel):
    """API token generation response. Token secret is returned ONLY ONCE."""

    id: uuid.UUID
    name: str
    token: str
    token_prefix: str
    created_at: datetime
    expires_at: datetime
    scopes: list[str]


class ApiTokenItem(BaseModel):
    """Masked API token item for listing."""

    id: uuid.UUID
    name: str
    token_prefix: str
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None = None
    is_revoked: bool = False
    scopes: list[str] = Field(default_factory=list)


class NotificationPreferencesSchema(BaseModel):
    """Operational notification preferences."""

    model_config = ConfigDict(from_attributes=True)

    training_completed: bool = True
    training_failed: bool = True
    evaluation_completed: bool = True
    model_approval_requested: bool = True
    model_approved: bool = True
    model_rejected: bool = True
    model_deployment_completed: bool = True
    model_deployment_failed: bool = True
    updated_at: datetime | None = None


class AvatarUploadResponse(BaseModel):
    """Avatar upload acknowledgement."""

    avatar_url: str
    message: str = "Profile avatar successfully updated."
