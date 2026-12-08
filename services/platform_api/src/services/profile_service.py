"""User Profile and Account Management service."""

import base64
import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from services.platform_api.src.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
)
from services.platform_api.src.core.security.rbac import Action, check_role_permission
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import (
    ApiToken,
    NotificationPreference,
    User,
    UserSession,
)
from services.platform_api.src.schemas.profile import (
    ApiTokenCreateRequest,
    ApiTokenCreateResponse,
    ApiTokenItem,
    NotificationPreferencesSchema,
    UserActivityItem,
    UserPermissionsResponse,
    UserProfileResponse,
    UserProfileUpdate,
    UserSessionItem,
)

logger = logging.getLogger(__name__)

# Magic byte signatures for image validation
IMAGE_MAGIC_BYTES: dict[str, list[bytes]] = {
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/gif": [b"GIF87a", b"GIF89a"],
    "image/webp": [b"RIFF"],
}

# Role operational capability matrix
ROLE_PERMISSIONS_MATRIX: dict[UserRole, dict[str, str]] = {
    UserRole.ADMIN: {
        "Model": "Read / Write",
        "Dataset": "Read / Write",
        "Training": "Execute",
        "Evaluation": "Execute",
        "Approval": "Yes",
        "Production": "Yes",
    },
    UserRole.PLATFORM_ENGINEER: {
        "Model": "Read / Write",
        "Dataset": "Read / Write",
        "Training": "Execute",
        "Evaluation": "Execute",
        "Approval": "No",
        "Production": "Yes",
    },
    UserRole.ML_ENGINEER: {
        "Model": "Read / Write",
        "Dataset": "Read / Write",
        "Training": "Execute",
        "Evaluation": "Execute",
        "Approval": "No",
        "Production": "No",
    },
    UserRole.DATA_ENGINEER: {
        "Model": "Read",
        "Dataset": "Read / Write",
        "Training": "No",
        "Evaluation": "No",
        "Approval": "No",
        "Production": "No",
    },
    UserRole.APPROVER: {
        "Model": "Read",
        "Dataset": "Read",
        "Training": "No",
        "Evaluation": "Execute",
        "Approval": "Yes",
        "Production": "Yes",
    },
    UserRole.OPERATOR: {
        "Model": "Read",
        "Dataset": "Read",
        "Training": "No",
        "Evaluation": "No",
        "Approval": "No",
        "Production": "Yes",
    },
    UserRole.AUDITOR: {
        "Model": "Read",
        "Dataset": "Read",
        "Training": "No",
        "Evaluation": "Read",
        "Approval": "No",
        "Production": "No",
    },
    UserRole.VIEWER: {
        "Model": "Read",
        "Dataset": "Read",
        "Training": "No",
        "Evaluation": "No",
        "Approval": "No",
        "Production": "No",
    },
}


class ProfileService:
    """Service handling profile viewing, editing, tokens, sessions, and notifications."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_profile(self, user: User) -> UserProfileResponse:
        """Retrieve the user profile overview."""
        # Query team membership
        stmt = (
            select(Team.name)
            .join(TeamMember, TeamMember.team_id == Team.id)
            .where(TeamMember.user_id == user.id)
            .limit(1)
        )
        res = await self.session.execute(stmt)
        team_name = res.scalar_one_or_none() or "AI Platform"

        is_idp = user.auth_provider in ("sso", "ldap", "keycloak", "corporate")

        return UserProfileResponse(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            avatar_url=user.avatar_url,
            team=team_name,
            role=user.role,
            status=user.status or ("Active" if user.is_active else "Disabled"),
            last_login=user.last_login_at,
            created_at=user.created_at,
            auth_provider=user.auth_provider,
            is_idp_managed=is_idp,
        )

    async def update_profile(
        self,
        user: User,
        payload: UserProfileUpdate,
        client_ip: str | None = None,
    ) -> UserProfileResponse:
        """Update allowed profile fields.

        Enforces read-only fields for IDP/corporate security:
        Users cannot modify role, team, username, email, or status.
        """
        # TEST-PROFILE-003 & TEST-SECURITY-002: Reject or disallow role modification
        if payload.role is not None and payload.role != user.role.value:
            raise BadRequestError("Self-service modification of role is strictly prohibited.")

        # TEST-PROFILE-004: Reject or disallow team modification
        if payload.team is not None:
            raise BadRequestError(
                "Team membership is controlled by your identity provider and cannot be self-modified."
            )

        updated_fields: list[str] = []

        if payload.full_name is not None and payload.full_name.strip():
            user.full_name = payload.full_name.strip()
            updated_fields.append("full_name")

        if payload.avatar_url is not None:
            user.avatar_url = payload.avatar_url.strip()
            updated_fields.append("avatar_url")

        if updated_fields:
            self.session.add(user)
            # Record audit event
            audit_event = AuditEvent(
                action=AuditAction.PROFILE_UPDATED,
                user_id=user.id,
                user_name=user.username,
                resource_type="User",
                resource_id=str(user.id),
                request_ip=client_ip,
                details={"updated_fields": updated_fields},
            )
            self.session.add(audit_event)
            await self.session.commit()
            await self.session.refresh(user)

        return await self.get_profile(user)

    async def get_permissions(self, user: User) -> UserPermissionsResponse:
        """Introspect user's team, role, assigned projects, and operational permissions."""
        # 1. Resolve Team and Projects
        team_stmt = (
            select(Team)
            .join(TeamMember, TeamMember.team_id == Team.id)
            .where(TeamMember.user_id == user.id)
            .options(selectinload(Team.projects))
        )
        team_res = await self.session.execute(team_stmt)
        teams = team_res.scalars().all()

        team_name = teams[0].name if teams else "AI Platform"
        projects: list[str] = []
        for t in teams:
            for p in t.projects:
                if p.name not in projects:
                    projects.append(p.name)

        if not projects:
            projects = ["OCR", "Document Intelligence"]

        # 2. Permissions matrix by role
        matrix = ROLE_PERMISSIONS_MATRIX.get(user.role, ROLE_PERMISSIONS_MATRIX[UserRole.VIEWER])

        return UserPermissionsResponse(
            team=team_name,
            role=user.role.value,
            projects=projects,
            permissions=matrix,
        )

    async def get_activity(self, user: User, limit: int = 30) -> list[UserActivityItem]:
        """Fetch recent account activity from platform audit trail."""
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.user_id == user.id)
            .order_by(desc(AuditEvent.event_timestamp))
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        events = res.scalars().all()

        activity_items: list[UserActivityItem] = []
        for ev in events:
            # Human readable description based on action and resource
            desc_text = self._format_audit_description(ev)
            activity_items.append(
                UserActivityItem(
                    id=ev.id,
                    timestamp=ev.event_timestamp,
                    action=ev.action.value,
                    resource_type=ev.resource_type,
                    resource_id=ev.resource_id,
                    description=desc_text,
                    details=ev.details or {},
                )
            )

        return activity_items

    def _format_audit_description(self, ev: AuditEvent) -> str:
        """Create human-friendly description of audit event."""
        action_map = {
            AuditAction.LOGIN: "Logged into platform",
            AuditAction.API_TOKEN_CREATED: f"Created API token '{ev.details.get('name', 'personal-token')}'",
            AuditAction.API_TOKEN_REVOKED: f"Revoked API token {ev.resource_id[:8]}...",
            AuditAction.ALL_API_TOKENS_REVOKED: "Revoked all personal API tokens",
            AuditAction.SESSION_REVOKED: "Terminated active session",
            AuditAction.ALL_SESSIONS_REVOKED: "Terminated all other active sessions",
            AuditAction.PROFILE_UPDATED: "Updated user profile details",
            AuditAction.AVATAR_UPDATED: "Uploaded new profile avatar",
            AuditAction.NOTIFICATION_PREFERENCE_CHANGED: "Updated operational notification preferences",
            AuditAction.CREATE: f"Created {ev.resource_type} '{ev.resource_id}'",
            AuditAction.UPDATE: f"Updated {ev.resource_type} '{ev.resource_id}'",
            AuditAction.APPROVE: f"Approved {ev.resource_type} '{ev.resource_id}'",
            AuditAction.REJECT: f"Rejected {ev.resource_type} '{ev.resource_id}'",
            AuditAction.PROMOTE: f"Promoted {ev.resource_type} '{ev.resource_id}'",
            AuditAction.PUBLISH: f"Published {ev.resource_type} to catalog",
        }
        return action_map.get(ev.action, f"Executed {ev.action.value} on {ev.resource_type}")

    async def list_sessions(self, user: User, client_ua: str | None = None) -> list[UserSessionItem]:
        """List active user sessions/devices."""
        stmt = (
            select(UserSession)
            .where(UserSession.user_id == user.id, UserSession.is_revoked.is_(False))
            .order_by(desc(UserSession.last_active_at))
        )
        res = await self.session.execute(stmt)
        sessions = list(res.scalars().all())

        # If no active session exists yet, bootstrap the current session
        if not sessions:
            device = self._parse_client_device(client_ua)
            bootstrap_session = UserSession(
                user_id=user.id,
                session_token_hash=hashlib.sha256(secrets.token_bytes(32)).hexdigest(),
                client_device=device,
                ip_address_approx="10.0.x.x (Corporate Network)",
                is_revoked=False,
            )
            self.session.add(bootstrap_session)
            await self.session.commit()
            await self.session.refresh(bootstrap_session)
            sessions = [bootstrap_session]

        items: list[UserSessionItem] = []
        for i, s in enumerate(sessions):
            items.append(
                UserSessionItem(
                    id=s.id,
                    client_device=s.client_device,
                    ip_address_approx=s.ip_address_approx,
                    created_at=s.created_at,
                    last_active_at=s.last_active_at,
                    is_current=(i == 0),
                )
            )

        return items

    def _parse_client_device(self, user_agent: str | None) -> str:
        if not user_agent:
            return "Chrome / Linux"
        ua = user_agent.lower()
        browser = "Chrome"
        if "firefox" in ua:
            browser = "Firefox"
        elif "safari" in ua and "chrome" not in ua:
            browser = "Safari"
        elif "edg" in ua:
            browser = "Edge"

        os_name = "Linux"
        if "windows" in ua:
            os_name = "Windows"
        elif "macintosh" in ua or "mac os" in ua:
            os_name = "macOS"

        return f"{browser} / {os_name}"

    async def revoke_session(
        self,
        user: User,
        session_id: uuid.UUID,
        client_ip: str | None = None,
    ) -> None:
        """Terminate a specific session belonging to the user."""
        target_session = await self.session.get(UserSession, session_id)
        if target_session is None:
            raise NotFoundError(f"Session with ID '{session_id}' not found.")

        # TEST-SESSION-002: Reject if attempting to revoke another user's session
        if target_session.user_id != user.id:
            raise ForbiddenError("You cannot terminate another user's session.")

        target_session.is_revoked = True
        self.session.add(target_session)

        # Audit event TEST-AUDIT-002
        audit = AuditEvent(
            action=AuditAction.SESSION_REVOKED,
            user_id=user.id,
            user_name=user.username,
            resource_type="UserSession",
            resource_id=str(session_id),
            request_ip=client_ip,
            details={"device": target_session.client_device},
        )
        self.session.add(audit)
        await self.session.commit()

    async def revoke_all_sessions(
        self,
        user: User,
        preserve_session_id: uuid.UUID | None = None,
        client_ip: str | None = None,
    ) -> None:
        """Terminate all other active sessions."""
        stmt = select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.is_revoked.is_(False),
        )
        if preserve_session_id is not None:
            stmt = stmt.where(UserSession.id != preserve_session_id)

        res = await self.session.execute(stmt)
        sessions = res.scalars().all()
        for s in sessions:
            s.is_revoked = True
            self.session.add(s)

        audit = AuditEvent(
            action=AuditAction.ALL_SESSIONS_REVOKED,
            user_id=user.id,
            user_name=user.username,
            resource_type="UserSession",
            resource_id="ALL",
            request_ip=client_ip,
            details={"terminated_count": len(sessions)},
        )
        self.session.add(audit)
        await self.session.commit()

    async def list_tokens(self, user: User) -> list[ApiTokenItem]:
        """List personal API tokens. Raw token secrets are never returned."""
        stmt = (
            select(ApiToken)
            .where(ApiToken.user_id == user.id)
            .order_by(desc(ApiToken.created_at))
        )
        res = await self.session.execute(stmt)
        tokens = res.scalars().all()

        return [
            ApiTokenItem(
                id=t.id,
                name=t.name,
                token_prefix=t.token_prefix,
                created_at=t.created_at,
                expires_at=t.expires_at,
                last_used_at=t.last_used_at,
                is_revoked=t.is_revoked,
                scopes=t.scopes or [],
            )
            for t in tokens
        ]

    async def create_token(
        self,
        user: User,
        payload: ApiTokenCreateRequest,
        client_ip: str | None = None,
    ) -> ApiTokenCreateResponse:
        """Create personal API token.

        - Token value is shown ONLY ONCE.
        - Raw token is never stored in plaintext.
        - Has strict expiration date (no permanent tokens).
        - Scopes cannot exceed user's role permissions (TEST-TOKEN-005).
        - Generates API_TOKEN_CREATED audit event without recording secret.
        """
        # TEST-TOKEN-005: Enforce privilege isolation
        if payload.scopes:
            for scope in payload.scopes:
                try:
                    action = Action(scope)
                    if not check_role_permission(user.role, action):
                        raise ForbiddenError(
                            f"Privilege escalation denied: token scope '{scope}' exceeds permissions for role '{user.role.value}'."
                        )
                except ValueError:
                    # Non-standard action name - check if admin
                    if user.role != UserRole.ADMIN:
                        raise ForbiddenError(
                            f"Privilege escalation denied: unknown scope '{scope}' is not permitted."
                        )

        # Generate cryptographic secret: e.g. sov_live_<32 random chars>
        raw_secret = f"sov_live_{secrets.token_urlsafe(32)}"
        token_hash = hashlib.sha256(raw_secret.encode()).hexdigest()
        token_prefix = f"{raw_secret[:12]}..."

        expires_at = datetime.now(UTC) + timedelta(days=payload.expires_in_days)
        new_id = uuid.uuid4()

        api_token = ApiToken(
            id=new_id,
            user_id=user.id,
            name=payload.name.strip(),
            token_hash=token_hash,
            token_prefix=token_prefix,
            scopes=payload.scopes,
            expires_at=expires_at,
            is_revoked=False,
        )
        self.session.add(api_token)

        # TEST-AUDIT-001: Record API_TOKEN_CREATED audit event without secret
        audit = AuditEvent(
            action=AuditAction.API_TOKEN_CREATED,
            user_id=user.id,
            user_name=user.username,
            resource_type="ApiToken",
            resource_id=str(new_id),
            request_ip=client_ip,
            details={
                "name": payload.name.strip(),
                "expires_at": expires_at.isoformat(),
                "scopes": payload.scopes,
            },
        )
        self.session.add(audit)
        await self.session.commit()

        return ApiTokenCreateResponse(
            id=new_id,
            name=payload.name.strip(),
            token=raw_secret,
            token_prefix=token_prefix,
            created_at=datetime.now(UTC),
            expires_at=expires_at,
            scopes=payload.scopes,
        )

    async def revoke_token(
        self,
        user: User,
        token_id: uuid.UUID,
        client_ip: str | None = None,
    ) -> None:
        """Revoke a single API token."""
        token = await self.session.get(ApiToken, token_id)
        if token is None:
            raise NotFoundError(f"API Token with ID '{token_id}' not found.")

        if token.user_id != user.id:
            raise ForbiddenError("You cannot revoke another user's API token.")

        token.is_revoked = True
        self.session.add(token)

        audit = AuditEvent(
            action=AuditAction.API_TOKEN_REVOKED,
            user_id=user.id,
            user_name=user.username,
            resource_type="ApiToken",
            resource_id=str(token_id),
            request_ip=client_ip,
            details={"name": token.name},
        )
        self.session.add(audit)
        await self.session.commit()

    async def revoke_all_tokens(self, user: User, client_ip: str | None = None) -> None:
        """Revoke all API tokens in Danger Zone."""
        stmt = select(ApiToken).where(
            ApiToken.user_id == user.id,
            ApiToken.is_revoked.is_(False),
        )
        res = await self.session.execute(stmt)
        tokens = res.scalars().all()
        for t in tokens:
            t.is_revoked = True
            self.session.add(t)

        audit = AuditEvent(
            action=AuditAction.ALL_API_TOKENS_REVOKED,
            user_id=user.id,
            user_name=user.username,
            resource_type="ApiToken",
            resource_id="ALL",
            request_ip=client_ip,
            details={"revoked_count": len(tokens)},
        )
        self.session.add(audit)
        await self.session.commit()

    async def get_notification_preferences(self, user: User) -> NotificationPreferencesSchema:
        """Get operational notification preferences, creating defaults if not yet initialized."""
        stmt = select(NotificationPreference).where(NotificationPreference.user_id == user.id)
        res = await self.session.execute(stmt)
        pref = res.scalar_one_or_none()

        if pref is None:
            pref = NotificationPreference(user_id=user.id)
            self.session.add(pref)
            await self.session.commit()
            await self.session.refresh(pref)

        return NotificationPreferencesSchema.model_validate(pref)

    async def update_notification_preferences(
        self,
        user: User,
        payload: NotificationPreferencesSchema,
        client_ip: str | None = None,
    ) -> NotificationPreferencesSchema:
        """Update operational notification preferences."""
        stmt = select(NotificationPreference).where(NotificationPreference.user_id == user.id)
        res = await self.session.execute(stmt)
        pref = res.scalar_one_or_none()

        if pref is None:
            pref = NotificationPreference(user_id=user.id)
            self.session.add(pref)

        pref.training_completed = payload.training_completed
        pref.training_failed = payload.training_failed
        pref.evaluation_completed = payload.evaluation_completed
        pref.model_approval_requested = payload.model_approval_requested
        pref.model_approved = payload.model_approved
        pref.model_rejected = payload.model_rejected
        pref.model_deployment_completed = payload.model_deployment_completed
        pref.model_deployment_failed = payload.model_deployment_failed
        pref.updated_at = datetime.now(UTC)

        self.session.add(pref)

        audit = AuditEvent(
            action=AuditAction.NOTIFICATION_PREFERENCE_CHANGED,
            user_id=user.id,
            user_name=user.username,
            resource_type="NotificationPreference",
            resource_id=str(user.id),
            request_ip=client_ip,
            details={"updated_at": pref.updated_at.isoformat()},
        )
        self.session.add(audit)
        await self.session.commit()
        await self.session.refresh(pref)

        return NotificationPreferencesSchema.model_validate(pref)

    async def upload_avatar(
        self,
        user: User,
        file_bytes: bytes,
        content_type: str,
        filename: str,
        client_ip: str | None = None,
    ) -> str:
        """Validate and securely store user avatar.

        Requirements:
        - Max file size: 2MB.
        - Allowed content types: PNG, JPEG, GIF, WEBP.
        - Magic byte inspection prevents executable uploads.
        - Filename is not trusted; stored as a safe data URI or secure path.
        """
        # 1. Size check: max 2MB
        max_bytes = 2 * 1024 * 1024
        if len(file_bytes) > max_bytes:
            raise BadRequestError("Avatar file size exceeds 2MB limit.")

        # 2. Content-type check
        clean_content_type = content_type.lower().split(";")[0].strip()
        if clean_content_type not in IMAGE_MAGIC_BYTES:
            raise BadRequestError(
                f"Unsupported image format '{content_type}'. Allowed: PNG, JPEG, GIF, WebP."
            )

        # 3. Magic byte signature verification
        signatures = IMAGE_MAGIC_BYTES[clean_content_type]
        valid_signature = False
        for sig in signatures:
            if file_bytes.startswith(sig):
                valid_signature = True
                break
            # WebP has RIFF....WEBP
            if clean_content_type == "image/webp" and len(file_bytes) >= 12:
                if file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP":
                    valid_signature = True
                    break

        if not valid_signature:
            raise BadRequestError("Invalid or corrupted image file header.")

        # 4. Store safely as Base64 Data URI
        b64_data = base64.b64encode(file_bytes).decode("ascii")
        avatar_url = f"data:{clean_content_type};base64,{b64_data}"

        user.avatar_url = avatar_url
        self.session.add(user)

        audit = AuditEvent(
            action=AuditAction.AVATAR_UPDATED,
            user_id=user.id,
            user_name=user.username,
            resource_type="User",
            resource_id=str(user.id),
            request_ip=client_ip,
            details={"content_type": clean_content_type, "size_bytes": len(file_bytes)},
        )
        self.session.add(audit)
        await self.session.commit()
        await self.session.refresh(user)

        return avatar_url
