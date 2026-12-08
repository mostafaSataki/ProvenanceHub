"""010 Add model_card column to models table

Revision ID: 010_add_model_card
Revises: 009_purge_csghub_legacy_data
Create Date: 2026-09-23 15:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "010_add_model_card"
down_revision = "009_purge_csghub_legacy_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("models", sa.Column("model_card", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("models", "model_card")
