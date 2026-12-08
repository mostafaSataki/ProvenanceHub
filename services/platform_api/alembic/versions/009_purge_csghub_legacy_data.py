"""009 Purge legacy CSGHub backup table and provenance-proven residual metadata/markers

Revision ID: 009_purge_csghub_legacy_data
Revises: 008_remove_csghub_fields
Create Date: 2026-09-22 14:40:00.000000

Operational & Safety Specification:
-----------------------------------
1. Provenance-Enforced Cleansing & Conflict Safety:
   - Cleansing ONLY targets entities whose origin is verified in `_alembic_008_csghub_backup`.
   - If a backed-up model version's `metadata["legacy_csghub"]` was modified or removed post-upgrade,
     migration 009 halts with an explicit RuntimeError BEFORE dropping the backup table,
     preserving the baseline and preventing loss of provenance.
   - If a backed-up promotion's notes were modified post-upgrade (diverging from the expected 008 transformed format),
     migration 009 halts with an explicit RuntimeError BEFORE dropping the backup table,
     preserving the baseline and preventing loss of provenance.
   - Unbacked entities (model versions or promotions created outside the 008 migration) are never touched.
   - Custom keys such as `_migrated_pre_008_legacy_csghub` are never deleted as they are not authored by migration 008.
   - The backup table `_alembic_008_csghub_backup` is dropped ONLY after all provenance-proven records are successfully cleansed.

2. Irreversibility & Explicit Downgrade Halt:
   - Migration 009 represents the permanent physical excision of CSGHub legacy data.
   - Downgrade does NOT create fake empty backup tables.
   - Downgrade halts immediately with an explicit RuntimeError to protect database integrity.
"""

import json

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "009_purge_csghub_legacy_data"
down_revision = "008_remove_csghub_fields"
branch_labels = None
depends_on = None

BACKUP_TABLE = "_alembic_008_csghub_backup"
ARCHIVE_KEY = "legacy_csghub"

PREFIX = "<!--__MIG_008_"
ESCAPE_PREFIX = "<!--__MIG_008_ESC_"

MARKER_PUB_TRUE = "<!--__MIG_008_CSGHUB_PUB_TRUE__-->"
MARKER_PUB_TRUE_NULL_NOTES = "<!--__MIG_008_CSGHUB_PUB_TRUE_NULL_NOTES__-->"
MARKER_PUB_FALSE_COLLISION = "<!--__MIG_008_CSGHUB_PUB_FALSE_COLLISION__-->"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # Pre-flight check: provenance verification requires the 008 backup table
    if BACKUP_TABLE not in existing_tables:
        raise RuntimeError(
            f"Migration 009 ('009_purge_csghub_legacy_data') aborted: "
            f"transitional backup table '{BACKUP_TABLE}' does not exist. "
            "Safe physical purge requires the 008 backup table to establish exact origin "
            "provenance and prevent unintentional deletion of user data."
        )

    backup_table = sa.Table(
        BACKUP_TABLE,
        sa.MetaData(),
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("csghub_repo", sa.String(length=128)),
        sa.Column("csghub_commit_id", sa.String(length=128)),
        sa.Column("csghub_published", sa.Boolean()),
        sa.Column("original_notes", sa.String()),
        sa.Column("original_metadata", sa.JSON()),
    )

    # Step 1: Provenance-verified cleansing of model_versions with conflict halting
    if "model_versions" in existing_tables:
        model_versions_table = sa.Table(
            "model_versions",
            sa.MetaData(),
            sa.Column("id", sa.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(), primary_key=True),
            sa.Column("metadata", sa.JSON()),
        )

        select_mv_backups = sa.select(
            backup_table.c.id,
            backup_table.c.csghub_repo,
            backup_table.c.csghub_commit_id,
        ).where(backup_table.c.entity_type == "model_version")

        for brow in bind.execute(select_mv_backups).fetchall():
            target_id = brow.id
            if bind.dialect.name == "postgresql":
                import uuid
                target_id = uuid.UUID(target_id)

            try:
                curr_row = bind.execute(
                    sa.select(model_versions_table.c.metadata)
                    .where(model_versions_table.c.id == target_id)
                ).fetchone()
            except Exception as err:
                raise RuntimeError(
                    f"Upgrade conflict in model_version '{target_id}': "
                    f"metadata is unparseable or corrupted in database: {err}. "
                    "Migration 009 halted before dropping backup table to preserve data integrity."
                ) from err

            if not curr_row:
                # Record was genuinely deleted post-upgrade
                continue

            raw_meta = curr_row.metadata
            if raw_meta is None:
                raise RuntimeError(
                    f"Upgrade conflict in model_version '{target_id}': "
                    "record exists but metadata is NULL, conflicting with 008 baseline. "
                    "Migration 009 halted before dropping backup table to preserve data integrity."
                )

            if isinstance(raw_meta, str):
                try:
                    curr_meta = json.loads(raw_meta)
                except Exception as err:
                    raise RuntimeError(
                        f"Upgrade conflict in model_version '{target_id}': "
                        f"metadata is unparseable JSON string: {err}. "
                        "Migration 009 halted before dropping backup table to preserve data integrity."
                    ) from err
            elif isinstance(raw_meta, dict):
                curr_meta = dict(raw_meta)
            else:
                raise RuntimeError(
                    f"Upgrade conflict in model_version '{target_id}': "
                    f"metadata is of invalid type '{type(raw_meta).__name__}', expected JSON object. "
                    "Migration 009 halted before dropping backup table to preserve data integrity."
                )

            if not isinstance(curr_meta, dict):
                raise RuntimeError(
                    f"Upgrade conflict in model_version '{target_id}': "
                    f"parsed metadata is of type '{type(curr_meta).__name__}', expected JSON object. "
                    "Migration 009 halted before dropping backup table to preserve data integrity."
                )

            # Deterministic 008 archival structure created during 008 upgrade:
            expected_008_csghub = {
                "repo": brow.csghub_repo,
                "commit_id": brow.csghub_commit_id,
                "_migrated_by": "008_remove_csghub_fields",
            }

            actual_csghub = curr_meta.get(ARCHIVE_KEY)

            # Halt with explicit error if post-upgrade edit conflicted with 008 baseline
            if actual_csghub != expected_008_csghub:
                raise RuntimeError(
                    f"Upgrade conflict in model_version '{target_id}': "
                    f"metadata['{ARCHIVE_KEY}'] was modified post-upgrade "
                    f"(current: {actual_csghub}, expected: {expected_008_csghub}). "
                    "Migration 009 halted before dropping backup table to preserve origin provenance and prevent data loss."
                )

            curr_meta.pop(ARCHIVE_KEY, None)
            bind.execute(
                model_versions_table.update()
                .where(model_versions_table.c.id == target_id)
                .values(metadata=curr_meta)
            )

    # Step 2: Provenance-verified cleansing of promotions.notes with conflict halting
    if "promotions" in existing_tables:
        promotions_table = sa.Table(
            "promotions",
            sa.MetaData(),
            sa.Column("id", sa.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(), primary_key=True),
            sa.Column("notes", sa.String()),
        )

        select_promo_backups = sa.select(
            backup_table.c.id,
            backup_table.c.csghub_published,
            backup_table.c.original_notes,
        ).where(backup_table.c.entity_type == "promotion")

        for brow in bind.execute(select_promo_backups).fetchall():
            target_id = brow.id
            if bind.dialect.name == "postgresql":
                import uuid
                target_id = uuid.UUID(target_id)

            curr_prow = bind.execute(
                sa.select(promotions_table.c.notes)
                .where(promotions_table.c.id == target_id)
            ).fetchone()
            if not curr_prow:
                continue

            curr_notes = curr_prow.notes

            # Calculate expected upgraded notes format created by 008:
            is_pub = bool(brow.csghub_published)
            orig_notes = brow.original_notes
            has_prefix = (PREFIX in orig_notes) if (orig_notes is not None) else False

            if orig_notes is None:
                expected_notes = MARKER_PUB_TRUE_NULL_NOTES if is_pub else None
            else:
                escaped = orig_notes.replace(PREFIX, ESCAPE_PREFIX) if has_prefix else orig_notes
                if is_pub:
                    expected_notes = f"{escaped}{MARKER_PUB_TRUE}"
                elif has_prefix:
                    expected_notes = f"{escaped}{MARKER_PUB_FALSE_COLLISION}"
                else:
                    expected_notes = orig_notes

            # Halt with explicit error if post-upgrade edit conflicted with 008 transformed format
            if curr_notes != expected_notes:
                raise RuntimeError(
                    f"Upgrade conflict in promotion '{target_id}': "
                    f"notes were modified post-upgrade "
                    f"(current: '{curr_notes}', expected: '{expected_notes}'). "
                    "Migration 009 halted before dropping backup table to preserve origin provenance and prevent data loss."
                )

            bind.execute(
                promotions_table.update()
                .where(promotions_table.c.id == target_id)
                .values(notes=orig_notes)
            )

    # Step 3: Permanently drop the transitional backup table
    op.drop_table(BACKUP_TABLE)


def downgrade() -> None:
    raise RuntimeError(
        "Irreversible migration: revision 009 ('009_purge_csghub_legacy_data') "
        "permanently dropped the transitional backup table '_alembic_008_csghub_backup' "
        "and purged legacy CSGHub fields. Physical data cannot be restored. "
        "Downgrade aborted to protect database consistency."
    )
