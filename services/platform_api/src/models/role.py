"""Role and Dynamic Permission domain models."""

from sqlalchemy import JSON, Boolean, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from services.platform_api.src.models.base import Base, TimestampMixin, UUIDMixin


class RoleDefinition(Base, UUIDMixin, TimestampMixin):
    """Dynamic role definition storing configurable platform permissions."""

    __tablename__ = "role_definitions"

    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    __table_args__ = (Index("idx_roles_name", "name"),)

    def __repr__(self) -> str:
        return f"<RoleDefinition name={self.name!r} is_system={self.is_system}>"
