"""012 Add prev_hash and event_hash columns for tamper-evident audit chain

Revision ID: 012_add_audit_hash_chain
Revises: 011_add_model_card_media
Create Date: 2026-12-09 11:40:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "012_add_audit_hash_chain"
down_revision = "011_add_model_card_media"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_events", sa.Column("prev_hash", sa.String(64), nullable=True))
    op.add_column("audit_events", sa.Column("event_hash", sa.String(64), nullable=True))
    op.create_index("idx_audit_events_event_hash", "audit_events", ["event_hash"])


def downgrade() -> None:
    op.drop_index("idx_audit_events_event_hash", table_name="audit_events")
    op.drop_column("audit_events", "event_hash")
    op.drop_column("audit_events", "prev_hash")
