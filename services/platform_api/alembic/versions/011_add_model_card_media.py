"""011 Add model_card_media, references, and legacy aliases tables

Revision ID: 011_add_model_card_media
Revises: 010_add_model_card
Create Date: 2026-09-23 17:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "011_add_model_card_media"
down_revision = "010_add_model_card"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Create model_card_media table
    op.create_table(
        "model_card_media",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("models.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("storage_provider", sa.String(32), nullable=False, server_default="rustfs"),
        sa.Column("bucket", sa.String(128), nullable=False),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("state", sa.String(32), nullable=False, server_default="UPLOADING"),
        sa.Column("reserved_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("upload_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.UniqueConstraint("bucket", "object_key", name="uq_model_card_media_bucket_key"),
        sa.UniqueConstraint("model_id", "id", name="uq_model_card_media_model_id"),
        sa.CheckConstraint("size_bytes IS NULL OR size_bytes > 0", name="ck_model_card_media_size_bytes"),
        sa.CheckConstraint("reserved_bytes >= 0", name="ck_model_card_media_reserved_bytes"),
        sa.CheckConstraint("width IS NULL OR width > 0", name="ck_model_card_media_width"),
        sa.CheckConstraint("height IS NULL OR height > 0", name="ck_model_card_media_height"),
        sa.CheckConstraint(
            "state IN ('UPLOADING', 'READY', 'FAILED', 'DELETE_PENDING', 'DELETED')",
            name="ck_model_card_media_state",
        ),
    )
    op.create_index("ix_model_card_media_model_id", "model_card_media", ["model_id"])
    op.create_index(
        "ix_model_card_media_lookup",
        "model_card_media",
        ["model_id", "state", "created_at", "id"],
    )
    op.create_index(
        "ix_model_card_media_retry",
        "model_card_media",
        ["state", "next_retry_at"],
    )
    op.create_index(
        "ix_model_card_media_sha256",
        "model_card_media",
        ["model_id", "sha256"],
    )

    # 2. Create model_card_media_references table
    op.create_table(
        "model_card_media_references",
        sa.Column("model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("models.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("model_id", "media_id", name="pk_model_card_media_references"),
        sa.ForeignKeyConstraint(
            ["model_id", "media_id"],
            ["model_card_media.model_id", "model_card_media.id"],
            name="fk_mcm_ref_media_composite",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_mcm_ref_media_id", "model_card_media_references", ["media_id"])

    # 3. Create model_card_media_legacy_aliases table
    op.create_table(
        "model_card_media_legacy_aliases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("models.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("legacy_filename", sa.String(255), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("model_id", "legacy_filename", name="uq_mcm_alias_model_filename"),
        sa.ForeignKeyConstraint(
            ["model_id", "media_id"],
            ["model_card_media.model_id", "model_card_media.id"],
            name="fk_mcm_alias_media_composite",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_mcm_alias_media_id", "model_card_media_legacy_aliases", ["media_id"])


def downgrade() -> None:
    op.drop_table("model_card_media_legacy_aliases")
    op.drop_table("model_card_media_references")
    op.drop_table("model_card_media")
