"""004 Add project shares for multi-team collaboration

Revision ID: 004_add_project_shares
Revises: 003_add_storage_artifact_metadata
Create Date: 2026-09-16 12:30:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "004_add_project_shares"
down_revision = "003_add_storage_artifact_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "project_shares",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("team_id", sa.UUID(), nullable=False),
        sa.Column("permission", sa.String(length=32), nullable=False, server_default="viewer"),
        sa.Column("granted_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["granted_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("project_id", "team_id"),
    )
    op.create_index("idx_project_shares_team_id", "project_shares", ["team_id"])


def downgrade() -> None:
    op.drop_index("idx_project_shares_team_id", table_name="project_shares")
    op.drop_table("project_shares")
