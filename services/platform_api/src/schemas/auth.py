"""Pydantic schemas for authentication, token exchange, and user profiles."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from services.platform_api.src.models.enums import UserRole


class UserRead(BaseModel):
    """User profile response representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None


class TokenRequest(BaseModel):
    """Login and token issuance request payload."""

    username: str = Field(..., min_length=1, description="Username or email identifier")
    password: str = Field(..., min_length=1, description="User password")
    grant_type: str = Field(default="password", description="OAuth2 grant type")


class TokenResponse(BaseModel):
    """Token exchange response payload."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class UserRegisterRequest(BaseModel):
    """Local user account registration payload."""

    username: str = Field(
        ...,
        min_length=3,
        max_length=64,
        pattern=r"^[a-zA-Z0-9_-]+$",
        description="Unique username alphanumeric/hyphen/underscore",
    )
    email: str = Field(..., min_length=5, max_length=255, description="Valid user corporate email")
    full_name: str = Field(..., min_length=2, max_length=255, description="User full display name")
    password: str = Field(..., min_length=8, max_length=128, description="Secure account password")
    role: str = Field(default=UserRole.ML_ENGINEER.value, description="Initial platform role")


class UserRegisterResponse(TokenResponse):
    """Successful registration response with access token and user info."""


class TokenVerifyRequest(BaseModel):
    """Token verification request payload."""

    token: str = Field(..., min_length=1, description="JWT token to verify")


class TokenVerifyResponse(BaseModel):
    """Token verification result payload."""

    valid: bool
    claims: dict[str, Any] = Field(default_factory=dict)
    user_id: UUID | None = None
    username: str | None = None
    role: str | None = None
    detail: str | None = None


class AuthConfigResponse(BaseModel):
    """Air-gapped authentication provider configuration."""

    auth_enabled: bool
    auth_provider: str
    keycloak_endpoint_url: str
    keycloak_realm: str
    keycloak_client_id: str
    ldap_enabled: bool
