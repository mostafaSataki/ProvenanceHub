"""002 Add synthetic data lineage

Revision ID: 002_add_synthetic_data_lineage
Revises: 001_initial_schema
Create Date: 2026-09-09 14:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "002_add_synthetic_data_lineage"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("dataset_versions") as batch_op:
        batch_op.add_column(sa.Column("source_model_version_id", sa.UUID(), nullable=True))
        batch_op.add_column(sa.Column("generation_run_id", sa.UUID(), nullable=True))
        batch_op.create_foreign_key(
            "fk_dataset_versions_source_model",
            "model_versions",
            ["source_model_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_dataset_versions_generation_run",
            "training_runs",
            ["generation_run_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "idx_dataset_versions_source_model",
            ["source_model_version_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("dataset_versions") as batch_op:
        batch_op.drop_index("idx_dataset_versions_source_model")
        batch_op.drop_constraint("fk_dataset_versions_generation_run", type_="foreignkey")
        batch_op.drop_constraint("fk_dataset_versions_source_model", type_="foreignkey")
        batch_op.drop_column("generation_run_id")
        batch_op.drop_column("source_model_version_id")
