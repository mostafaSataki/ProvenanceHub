"""007 Update storage_provider default to rustfs

Revision ID: 007_update_storage_provider_default
Revises: 006_refactor_model_architecture_metadata
Create Date: 2026-09-22 09:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "007_update_storage_provider_default"
down_revision = "006_refactor_model_architecture_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("model_versions") as batch_op:
        batch_op.alter_column(
            "storage_provider",
            existing_type=sa.String(length=32),
            nullable=False,
            server_default=sa.text("'rustfs'"),
        )


def downgrade() -> None:
    with op.batch_alter_table("model_versions") as batch_op:
        batch_op.alter_column(
            "storage_provider",
            existing_type=sa.String(length=32),
            nullable=False,
            server_default=sa.text("'minio'"),
        )
