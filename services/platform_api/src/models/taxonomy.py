"""Taxonomy and Task Type domain models for ML lifecycle categorization."""

from sqlalchemy import JSON, Boolean, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from services.platform_api.src.models.base import Base, TimestampMixin, UUIDMixin


class TaskType(Base, UUIDMixin, TimestampMixin):
    """Configurable ML/AI Task Type taxonomy entity."""

    __tablename__ = "task_types"

    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    icon_type: Mapped[str] = mapped_column(String(64), default="generic", nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("idx_task_types_slug", "slug"),
        Index("idx_task_types_category", "category"),
        Index("idx_task_types_is_active", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<TaskType slug={self.slug!r} category={self.category!r} active={self.is_active}>"


class ArchitectureFamily(Base, UUIDMixin, TimestampMixin):
    """Configurable ML/AI Architecture Family taxonomy entity."""

    __tablename__ = "architecture_families"

    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    default_framework: Mapped[str] = mapped_column(String(64), default="PyTorch", nullable=False)
    supported_tasks: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    architecture_classes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("idx_arch_families_slug", "slug"),
        Index("idx_arch_families_category", "category"),
        Index("idx_arch_families_is_active", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<ArchitectureFamily slug={self.slug!r} name={self.name!r} active={self.is_active}>"


class TaxonomyCategory(Base, UUIDMixin, TimestampMixin):
    """Configurable ML/AI Domain & Category taxonomy entity."""

    __tablename__ = "taxonomy_categories"

    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    color: Mapped[str] = mapped_column(String(32), default="#3b82f6", nullable=False)
    bg_color: Mapped[str] = mapped_column(String(64), default="rgba(59, 130, 246, 0.12)", nullable=False)
    icon_type: Mapped[str] = mapped_column(String(64), default="layers", nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("idx_taxonomy_categories_slug", "slug"),
        Index("idx_taxonomy_categories_is_active", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<TaxonomyCategory slug={self.slug!r} name={self.name!r} active={self.is_active}>"


class FrameworkTaxonomy(Base, UUIDMixin, TimestampMixin):
    """Configurable Machine Learning Framework taxonomy entity."""

    __tablename__ = "framework_taxonomies"

    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    website_url: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    color: Mapped[str] = mapped_column(String(32), default="#3b82f6", nullable=False)
    icon_type: Mapped[str] = mapped_column(String(64), default="cpu", nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("idx_framework_taxonomies_slug", "slug"),
        Index("idx_framework_taxonomies_is_active", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<FrameworkTaxonomy slug={self.slug!r} name={self.name!r} active={self.is_active}>"

