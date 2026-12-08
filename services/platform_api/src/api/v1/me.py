"""FastAPI user profile, identity, and account management endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status

from services.platform_api.src.api.deps import get_current_user, get_profile_service
from services.platform_api.src.core.exceptions import BadRequestError
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.profile import (
    ApiTokenCreateRequest,
    ApiTokenCreateResponse,
    ApiTokenItem,
    AvatarUploadResponse,
    NotificationPreferencesSchema,
    UserActivityItem,
    UserPermissionsResponse,
    UserProfileResponse,
    UserProfileUpdate,
    UserSessionItem,
)
from services.platform_api.src.services.profile_service import ProfileService

router = APIRouter(prefix="/me", tags=["User Profile & Account Management"])


def _extract_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


# 1. Profile Information
@router.get(
    "",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user profile overview",
)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> UserProfileResponse:
    """Return user personal info, corporate identity provider status, role, and team."""
    return await profile_service.get_profile(current_user)


@router.patch(
    "",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Update allowed profile fields",
)
async def update_my_profile(
    payload: UserProfileUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> UserProfileResponse:
    """Update editable fields (Full Name, Avatar URL).

    Rejects attempts to change corporate-managed fields (Role, Team, Username, Email).
    """
    client_ip = _extract_client_ip(request)
    return await profile_service.update_profile(current_user, payload, client_ip=client_ip)


# 2. Team & Access Permissions
@router.get(
    "/permissions",
    response_model=UserPermissionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get user team, role, projects, and active operational permissions",
)
async def get_my_permissions(
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> UserPermissionsResponse:
    """Introspect user's operational access matrix across models, datasets, and training."""
    return await profile_service.get_permissions(current_user)


# 3. Recent Activity
@router.get(
    "/activity",
    response_model=list[UserActivityItem],
    status_code=status.HTTP_200_OK,
    summary="Get user's recent account activity from audit trail",
)
async def get_my_activity(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> list[UserActivityItem]:
    """Retrieve chronologically ordered user activity from platform audit events."""
    return await profile_service.get_activity(current_user, limit=limit)


# 4. Active Sessions
@router.get(
    "/sessions",
    response_model=list[UserSessionItem],
    status_code=status.HTTP_200_OK,
    summary="List active user sessions and devices",
)
async def list_my_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> list[UserSessionItem]:
    """Return active client devices and sessions for authenticated user."""
    ua = request.headers.get("User-Agent")
    return await profile_service.list_sessions(current_user, client_ua=ua)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Terminate an active session",
)
async def revoke_my_session(
    session_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> None:
    """Terminate a specific active session owned by the authenticated user."""
    client_ip = _extract_client_ip(request)
    await profile_service.revoke_session(current_user, session_id, client_ip=client_ip)


@router.delete(
    "/sessions",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Terminate all other active sessions (Danger Zone)",
)
async def revoke_all_my_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> None:
    """Terminate all other active sessions for this user."""
    client_ip = _extract_client_ip(request)
    await profile_service.revoke_all_sessions(current_user, client_ip=client_ip)


# 5. Personal API Tokens
@router.get(
    "/tokens",
    response_model=list[ApiTokenItem],
    status_code=status.HTTP_200_OK,
    summary="List user personal API tokens",
)
async def list_my_tokens(
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> list[ApiTokenItem]:
    """Return personal API tokens. Raw secret values are never exposed."""
    return await profile_service.list_tokens(current_user)


@router.post(
    "/tokens",
    response_model=ApiTokenCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new personal API token",
)
async def create_my_token(
    payload: ApiTokenCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> ApiTokenCreateResponse:
    """Generate scoped API token. Raw secret value is displayed ONLY ONCE."""
    client_ip = _extract_client_ip(request)
    return await profile_service.create_token(current_user, payload, client_ip=client_ip)


@router.delete(
    "/tokens/{token_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an API token",
)
async def revoke_my_token(
    token_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> None:
    """Revoke a specific personal API token."""
    client_ip = _extract_client_ip(request)
    await profile_service.revoke_token(current_user, token_id, client_ip=client_ip)


@router.delete(
    "/tokens",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke all personal API tokens (Danger Zone)",
)
async def revoke_all_my_tokens(
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> None:
    """Revoke all personal API tokens for this user."""
    client_ip = _extract_client_ip(request)
    await profile_service.revoke_all_tokens(current_user, client_ip=client_ip)


# 6. Operational Notification Preferences
@router.get(
    "/notifications",
    response_model=NotificationPreferencesSchema,
    status_code=status.HTTP_200_OK,
    summary="Get operational notification preferences",
)
async def get_my_notifications(
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> NotificationPreferencesSchema:
    """Return user's operational notification switches."""
    return await profile_service.get_notification_preferences(current_user)


@router.patch(
    "/notifications",
    response_model=NotificationPreferencesSchema,
    status_code=status.HTTP_200_OK,
    summary="Update operational notification preferences",
)
async def update_my_notifications(
    payload: NotificationPreferencesSchema,
    request: Request,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> NotificationPreferencesSchema:
    """Toggle operational event alerts (training, evaluation, approvals, deployments)."""
    client_ip = _extract_client_ip(request)
    return await profile_service.update_notification_preferences(
        current_user, payload, client_ip=client_ip
    )


# 7. Avatar Upload
@router.post(
    "/avatar",
    response_model=AvatarUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload profile avatar image",
)
async def upload_my_avatar(
    file: UploadFile = File(...),
    request: Request = None,
    current_user: User = Depends(get_current_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> AvatarUploadResponse:
    """Upload and validate user profile avatar image (PNG, JPEG, WebP, GIF, max 2MB)."""
    if not file.filename:
        raise BadRequestError("Uploaded file must have a filename.")

    content = await file.read()
    content_type = file.content_type or "application/octet-stream"
    client_ip = _extract_client_ip(request) if request else None

    avatar_url = await profile_service.upload_avatar(
        user=current_user,
        file_bytes=content,
        content_type=content_type,
        filename=file.filename,
        client_ip=client_ip,
    )
    return AvatarUploadResponse(avatar_url=avatar_url)
