"""Administrative User management service handling CRUD, RBAC guardrails, and audit logging."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    BadRequestError,
    ConflictException,
    EntityNotFoundError,
)
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.role import RoleDefinition
from services.platform_api.src.models.user import ApiToken, User, UserSession
from services.platform_api.src.schemas.user import UserAdminCreate, UserAdminUpdate
from services.platform_api.src.services.audit_service import AuditService
from services.platform_api.src.services.auth_service import AuthService


class UserService:
    """Service encapsulating administrative user account operations."""

    def __init__(
        self,
        session: AsyncSession,
        audit_service: AuditService | None = None,
    ) -> None:
        self.session = session
        self.audit_service = audit_service or AuditService(session)

    async def _validate_role_exists(self, role_str: str) -> None:
        """Ensure role exists as a built-in UserRole or in RoleDefinition."""
        try:
            UserRole(role_str)
            return
        except ValueError:
            pass

        stmt = select(RoleDefinition).where(RoleDefinition.name == role_str)
        res = await self.session.execute(stmt)
        if not res.scalars().first():
            raise BadRequestError(
                f"Role '{role_str}' is neither a recognized system role nor a defined custom role."
            )

    async def list_users(
        self,
        offset: int = 0,
        limit: int = 50,
        search: str | None = None,
        role: str | None = None,
        status: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[list[User], int]:
        """List users with filtering, search, and pagination."""
        stmt = select(User)
        count_stmt = select(func.count(User.id))

        if search:
            s = f"%{search.strip().lower()}%"
            filter_cond = or_(
                func.lower(User.username).like(s),
                func.lower(User.email).like(s),
                func.lower(User.full_name).like(s),
            )
            stmt = stmt.where(filter_cond)
            count_stmt = count_stmt.where(filter_cond)

        if role:
            stmt = stmt.where(User.role == role)
            count_stmt = count_stmt.where(User.role == role)

        if status:
            stmt = stmt.where(User.status == status)
            count_stmt = count_stmt.where(User.status == status)

        if is_active is not None:
            stmt = stmt.where(User.is_active == is_active)
            count_stmt = count_stmt.where(User.is_active == is_active)

        # Ordering: active first, then created desc
        stmt = stmt.order_by(User.created_at.desc()).offset(offset).limit(limit)

        total_res = await self.session.execute(count_stmt)
        total = total_res.scalar_one()

        res = await self.session.execute(stmt)
        users = list(res.scalars().all())

        return users, total

    async def get_user_by_id(self, user_id: uuid.UUID) -> User:
        """Retrieve user by UUID or raise 404."""
        user = await self.session.get(User, user_id)
        if not user:
            raise EntityNotFoundError(f"User with ID '{user_id}' does not exist.")
        return user

    async def create_user(
        self,
        data: UserAdminCreate,
        admin_user: User,
    ) -> User:
        """Create a new platform user by administrator."""
        # Uniqueness checks
        stmt = select(User).where(
            or_(User.username == data.username.strip(), User.email == data.email.strip().lower())
        )
        res = await self.session.execute(stmt)
        existing = res.scalars().first()
        if existing:
            if existing.username == data.username.strip():
                raise ConflictException(f"Username '{data.username}' is already registered.")
            raise ConflictException(f"Email '{data.email}' is already registered.")

        role_str = (data.role.value if hasattr(data.role, "value") else str(data.role)).strip().upper()
        await self._validate_role_exists(role_str)

        password_hash = AuthService.hash_password(data.password)

        new_user = User(
            username=data.username.strip(),
            email=data.email.strip().lower(),
            full_name=data.full_name.strip(),
            role=role_str,
            status=data.status,
            is_active=data.is_active,
            auth_provider="local",
            password_hash=password_hash,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

        self.session.add(new_user)
        await self.session.commit()
        await self.session.refresh(new_user)

        # Record audit event
        role_logged = new_user.role.value if hasattr(new_user.role, "value") else str(new_user.role)
        await self.audit_service.record_event(
            action=AuditAction.CREATE,
            resource_type="USER",
            resource_id=str(new_user.id),
            user_id=admin_user.id,
            user_name=admin_user.username,
            details={
                "username": new_user.username,
                "email": new_user.email,
                "role": role_logged,
                "status": new_user.status,
                "created_by_admin": admin_user.username,
            },
        )

        return new_user

    async def update_user(
        self,
        user_id: uuid.UUID,
        data: UserAdminUpdate,
        admin_user: User,
    ) -> User:
        """Update user properties with self-lockout prevention."""
        user = await self.get_user_by_id(user_id)
        changes: dict[str, Any] = {}

        # Self-lockout guards for the operating admin
        if user.id == admin_user.id:
            if data.is_active is False or (data.status and data.status != "ACTIVE"):
                raise ConflictException("Administrators cannot deactivate or suspend their own account.")
            if data.role:
                req_role = (data.role.value if hasattr(data.role, "value") else str(data.role)).strip().upper()
                if req_role != UserRole.ADMIN.value:
                    # Ensure at least one other active admin remains
                    admin_count_stmt = select(func.count(User.id)).where(
                        User.role == UserRole.ADMIN,
                        User.is_active.is_(True),
                        User.id != user.id,
                    )
                    admin_count_res = await self.session.execute(admin_count_stmt)
                    other_admins = admin_count_res.scalar_one()
                    if other_admins == 0:
                        raise ConflictException("Cannot demote the only remaining active administrator.")

        # Check email uniqueness if changing
        if data.email and data.email.strip().lower() != user.email:
            email_stmt = select(User).where(
                User.email == data.email.strip().lower(),
                User.id != user.id,
            )
            email_res = await self.session.execute(email_stmt)
            if email_res.scalars().first():
                raise ConflictException(f"Email '{data.email}' is already in use by another user.")
            user.email = data.email.strip().lower()
            changes["email"] = user.email

        if data.full_name is not None and data.full_name.strip() != user.full_name:
            user.full_name = data.full_name.strip()
            changes["full_name"] = user.full_name

        if data.role is not None:
            new_role_str = (data.role.value if hasattr(data.role, "value") else str(data.role)).strip().upper()
            curr_role_str = (user.role.value if hasattr(user.role, "value") else str(user.role)).strip().upper()
            if new_role_str != curr_role_str:
                await self._validate_role_exists(new_role_str)
                changes["previous_role"] = curr_role_str
                user.role = new_role_str
                changes["new_role"] = new_role_str

        if data.status is not None and data.status != user.status:
            user.status = data.status
            changes["status"] = user.status

        if data.is_active is not None and data.is_active != user.is_active:
            user.is_active = data.is_active
            changes["is_active"] = user.is_active
            if not user.is_active:
                user.status = "SUSPENDED"

        if data.password:
            user.password_hash = AuthService.hash_password(data.password)
            changes["password_reset"] = True

        user.updated_at = datetime.now(UTC)
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        # Audit logging
        audit_action = (
            AuditAction.PERMISSION_CHANGE if "new_role" in changes else AuditAction.UPDATE
        )
        await self.audit_service.record_event(
            action=audit_action,
            resource_type="USER",
            resource_id=str(user.id),
            user_id=admin_user.id,
            user_name=admin_user.username,
            details={
                "target_username": user.username,
                "changes": changes,
            },
        )

        return user

    async def delete_user(
        self,
        user_id: uuid.UUID,
        admin_user: User,
    ) -> User:
        """Deactivate/suspend user and revoke active sessions and API tokens."""
        user = await self.get_user_by_id(user_id)

        if user.id == admin_user.id:
            raise ConflictException("Administrators cannot delete or deactivate their own account.")

        # Deactivate user
        user.is_active = False
        user.status = "SUSPENDED"
        user.updated_at = datetime.now(UTC)

        # Revoke all active API tokens
        tokens_stmt = select(ApiToken).where(ApiToken.user_id == user.id, ApiToken.is_revoked.is_(False))
        tokens_res = await self.session.execute(tokens_stmt)
        for token in tokens_res.scalars().all():
            token.is_revoked = True
            self.session.add(token)

        # Terminate all active sessions
        sessions_stmt = select(UserSession).where(
            UserSession.user_id == user.id, UserSession.is_revoked.is_(False)
        )
        sessions_res = await self.session.execute(sessions_stmt)
        for session_item in sessions_res.scalars().all():
            session_item.is_revoked = True
            self.session.add(session_item)

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)

        # Record audit event
        await self.audit_service.record_event(
            action=AuditAction.DELETE_REQUEST,
            resource_type="USER",
            resource_id=str(user.id),
            user_id=admin_user.id,
            user_name=admin_user.username,
            details={
                "target_username": user.username,
                "status": "SUSPENDED",
                "sessions_revoked": True,
            },
        )

        return user
