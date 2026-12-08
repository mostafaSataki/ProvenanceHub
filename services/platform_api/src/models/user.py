"""User and Account Management domain models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, String, TypeDecorator, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from services.platform_api.src.models.base import Base, TimestampMixin, UUIDMixin
from services.platform_api.src.models.enums import UserRole

if TYPE_CHECKING:
    from services.platform_api.src.models.team import TeamMember


class RoleStr(str):
    """String subclass exposing .value property for backward compatibility with Enum callers."""

    @property
    def value(self) -> str:
        return str(self)


class RoleType(TypeDecorator):
    """SQLAlchemy column type supporting both standard UserRole and custom dynamic roles."""

    impl = String(64)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        if hasattr(value, "value"):
            return str(value.value)
        return str(value)

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        val_str = str(value)
        try:
            return UserRole(val_str)
        except ValueError:
            return RoleStr(val_str)


class User(Base, UUIDMixin, TimestampMixin):
    """User account entity."""

    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole | str] = mapped_column(
        RoleType(),
        nullable=False,
        default=UserRole.VIEWER,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(32), default="sso", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    @validates("role")
    def _validate_role(self, key: str, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, UserRole):
            return value
        try:
            return UserRole(str(value))
        except ValueError:
            return RoleStr(str(value))

    team_memberships: Mapped[list["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[list["UserSession"]] = relationship(
        "UserSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    api_tokens: Mapped[list["ApiToken"]] = relationship(
        "ApiToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    notification_preferences: Mapped["NotificationPreference | None"] = relationship(
        "NotificationPreference",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (Index("idx_users_role", "role"),)

    def __repr__(self) -> str:
        return f"<User username={self.username!r} role={self.role.value}>"


class UserSession(Base, UUIDMixin):
    """User active device / web session entity."""

    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    client_device: Mapped[str] = mapped_column(String(128), default="Chrome / Linux", nullable=False)
    ip_address_approx: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="sessions")

    def __repr__(self) -> str:
        return f"<UserSession id={self.id} user_id={self.user_id} device={self.client_device}>"


class ApiToken(Base, UUIDMixin):
    """Personal API Token for programmatic automation access."""

    __tablename__ = "api_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="api_tokens")

    def __repr__(self) -> str:
        return f"<ApiToken id={self.id} name={self.name!r} prefix={self.token_prefix}>"


class NotificationPreference(Base, UUIDMixin):
    """User operational notification preferences."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    training_completed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    training_failed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evaluation_completed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    model_approval_requested: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    model_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    model_rejected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    model_deployment_completed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    model_deployment_failed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="notification_preferences")

    def __repr__(self) -> str:
        return f"<NotificationPreference user_id={self.user_id}>"
