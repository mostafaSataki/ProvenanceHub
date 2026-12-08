"""SQLAlchemy models for Model Card Media, References, and Legacy Aliases."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from services.platform_api.src.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDMixin
from services.platform_api.src.models.enums import MediaState


class ModelCardMedia(Base, UUIDMixin, TimestampMixin):
    """Governed image artifact attached to a Model Card."""

    __tablename__ = "model_card_media"

    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("models.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    content_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )
    size_bytes: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )
    sha256: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )
    width: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    height: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    storage_provider: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="rustfs",
    )
    bucket: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )
    object_key: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )
    state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=MediaState.UPLOADING.value,
    )
    reserved_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    upload_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error_code: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
    )

    # Relationships
    model = relationship("Model", foreign_keys=[model_id])
    uploader = relationship("User", foreign_keys=[uploaded_by])
    deleter = relationship("User", foreign_keys=[deleted_by])

    __table_args__ = (
        UniqueConstraint("bucket", "object_key", name="uq_model_card_media_bucket_key"),
        UniqueConstraint("model_id", "id", name="uq_model_card_media_model_id"),
        Index("ix_model_card_media_lookup", "model_id", "state", "created_at", "id"),
        Index("ix_model_card_media_retry", "state", "next_retry_at"),
        Index("ix_model_card_media_sha256", "model_id", "sha256"),
        CheckConstraint("size_bytes IS NULL OR size_bytes > 0", name="ck_model_card_media_size_bytes"),
        CheckConstraint("reserved_bytes >= 0", name="ck_model_card_media_reserved_bytes"),
        CheckConstraint("width IS NULL OR width > 0", name="ck_model_card_media_width"),
        CheckConstraint("height IS NULL OR height > 0", name="ck_model_card_media_height"),
        CheckConstraint(
            "state IN ('UPLOADING', 'READY', 'FAILED', 'DELETE_PENDING', 'DELETED')",
            name="ck_model_card_media_state",
        ),
    )


class ModelCardMediaReference(Base, CreatedAtMixin):
    """Tracks active image references in the currently saved Model Card."""

    __tablename__ = "model_card_media_references"

    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("models.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["model_id", "media_id"],
            ["model_card_media.model_id", "model_card_media.id"],
            name="fk_mcm_ref_media_composite",
            ondelete="RESTRICT",
        ),
        Index("ix_mcm_ref_media_id", "media_id"),
    )


class ModelCardMediaLegacyAlias(Base, UUIDMixin, CreatedAtMixin):
    """Maps legacy card-image filenames to authorized media records for migration."""

    __tablename__ = "model_card_media_legacy_aliases"

    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("models.id", ondelete="RESTRICT"),
        nullable=False,
    )
    legacy_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("model_id", "legacy_filename", name="uq_mcm_alias_model_filename"),
        ForeignKeyConstraint(
            ["model_id", "media_id"],
            ["model_card_media.model_id", "model_card_media.id"],
            name="fk_mcm_alias_media_composite",
            ondelete="RESTRICT",
        ),
        Index("ix_mcm_alias_media_id", "media_id"),
    )
