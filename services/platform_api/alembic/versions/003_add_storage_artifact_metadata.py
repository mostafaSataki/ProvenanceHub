"""003 Add storage artifact metadata and registration state

Revision ID: 003_add_storage_artifact_metadata
Revises: 002_add_synthetic_data_lineage
Create Date: 2026-09-13 10:30:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "003_add_storage_artifact_metadata"
down_revision = "002_add_synthetic_data_lineage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("model_versions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "storage_provider",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'minio'"),
            )
        )
        batch_op.add_column(sa.Column("bucket", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("object_key", sa.String(length=512), nullable=True))
        batch_op.add_column(
            sa.Column(
                "status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'READY'"),
            )
        )
        batch_op.add_column(
            sa.Column("checksum_calculated_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("error_message", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=True,
            )
        )
        batch_op.alter_column("weights_checksum_sha256", existing_type=sa.String(length=64), nullable=True)
        batch_op.alter_column("size_bytes", existing_type=sa.BigInteger(), nullable=True)
        batch_op.create_index("idx_model_versions_status", ["status"])


def downgrade() -> None:
    with op.batch_alter_table("model_versions") as batch_op:
        batch_op.drop_index("idx_model_versions_status")
        batch_op.alter_column("size_bytes", existing_type=sa.BigInteger(), nullable=False)
        batch_op.alter_column("weights_checksum_sha256", existing_type=sa.String(length=64), nullable=False)
        batch_op.drop_column("updated_at")
        batch_op.drop_column("error_message")
        batch_op.drop_column("checksum_calculated_at")
        batch_op.drop_column("status")
        batch_op.drop_column("object_key")
        batch_op.drop_column("bucket")
        batch_op.drop_column("storage_provider")
