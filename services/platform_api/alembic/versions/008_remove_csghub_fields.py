"""008 Remove CSGHub database fields with deterministic data preservation

Revision ID: 008_remove_csghub_fields
Revises: 007_update_storage_provider_default
Create Date: 2026-09-22 13:30:00.000000

Operational & Safety Specification:
-----------------------------------
1. Scope of Schema Modifications:
   - Drops `csghub_repo` (VARCHAR(128)) and `csghub_commit_id` (VARCHAR(128)) from `model_versions`.
   - Drops `csghub_published` (BOOLEAN) from `promotions`.

2. Transitional Backup Table & Zero Silent Swallowing:
   - Prior to column drop, all populated records are archived verbatim into a dedicated transitional table:
     `_alembic_008_csghub_backup (id, entity_type, csghub_repo, csghub_commit_id, csghub_published, original_notes, original_metadata)`.
   - Zero silent exceptions: any failure in archival aborts the migration transaction before any column is dropped.
   - Populated values are also exposed in `model_versions.metadata["legacy_csghub"]` for the 008 runtime state.

3. Non-Destructive Downgrade (Preserving Post-Upgrade User Edits):
   - Re-creates the schema columns (`csghub_repo`, `csghub_commit_id`, `csghub_published`).
   - Reads archived values from `_alembic_008_csghub_backup`.
   - Reconciles `metadata` without wiping any post-upgrade edits made while running on 008 (new keys and edited values are strictly preserved).
   - Reconciles `notes` without wiping any post-upgrade edits made while running on 008.
   - Drops the transitional backup table upon successful restoration.

4. Strict Fail-Safe:
   - In the absence of `_alembic_008_csghub_backup`, downgrade halts immediately with a fatal RuntimeError.
     No heuristic guessing or marker parsing is performed against user data.

5. Decommissioning & Complete Removal Lifecycle:
   - This migration (008) provides reversible schema modification and safe archival.
   - The final physical excision and purge of legacy CSGHub backup data and markers is executed via dedicated versioned migration 009 (`009_purge_csghub_legacy_data.py`).
   - RF-070 remains strictly OPEN (IN_PROGRESS) per architectural directive.
"""

import json

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "008_remove_csghub_fields"
down_revision = "007_update_storage_provider_default"
branch_labels = None
depends_on = None

ARCHIVE_KEY = "legacy_csghub"
BACKUP_TABLE = "_alembic_008_csghub_backup"

PREFIX = "<!--__MIG_008_"
ESCAPE_PREFIX = "<!--__MIG_008_ESC_"

MARKER_PUB_TRUE = "<!--__MIG_008_CSGHUB_PUB_TRUE__-->"
MARKER_PUB_TRUE_NULL_NOTES = "<!--__MIG_008_CSGHUB_PUB_TRUE_NULL_NOTES__-->"
MARKER_PUB_FALSE_COLLISION = "<!--__MIG_008_CSGHUB_PUB_FALSE_COLLISION__-->"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    existing_tables = set(inspector.get_table_names())
    mv_cols = {c["name"] for c in inspector.get_columns("model_versions")}
    promo_cols = {c["name"] for c in inspector.get_columns("promotions")}

    # Step 1: Create dedicated non-colliding backup table to guarantee 100% exact restoration
    if BACKUP_TABLE not in existing_tables:
        op.create_table(
            BACKUP_TABLE,
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("entity_type", sa.String(length=32), nullable=False),
            sa.Column("csghub_repo", sa.String(length=128), nullable=True),
            sa.Column("csghub_commit_id", sa.String(length=128), nullable=True),
            sa.Column("csghub_published", sa.Boolean(), nullable=True),
            sa.Column("original_notes", sa.String(), nullable=True),
            sa.Column("original_metadata", sa.JSON(), nullable=True),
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

    # Step 2: Archive model_versions deterministically
    if "csghub_repo" in mv_cols or "csghub_commit_id" in mv_cols:
        model_versions_table = sa.Table(
            "model_versions",
            sa.MetaData(),
            sa.Column("id", sa.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(), primary_key=True),
            sa.Column("csghub_repo", sa.String()),
            sa.Column("csghub_commit_id", sa.String()),
            sa.Column("metadata", sa.JSON()),
        )

        select_mv = sa.select(
            model_versions_table.c.id,
            model_versions_table.c.csghub_repo,
            model_versions_table.c.csghub_commit_id,
            model_versions_table.c.metadata,
        ).where(
            sa.or_(
                model_versions_table.c.csghub_repo.isnot(None),
                model_versions_table.c.csghub_commit_id.isnot(None),
            )
        )
        mv_rows = bind.execute(select_mv).fetchall()
        for row in mv_rows:
            raw_meta = row.metadata
            if isinstance(raw_meta, str):
                orig_meta = json.loads(raw_meta)
            elif isinstance(raw_meta, dict):
                orig_meta = dict(raw_meta)
            else:
                orig_meta = {}

            # Back up original record verbatim into backup table
            bind.execute(
                backup_table.insert().values(
                    id=str(row.id),
                    entity_type="model_version",
                    csghub_repo=row.csghub_repo,
                    csghub_commit_id=row.csghub_commit_id,
                    csghub_published=None,
                    original_notes=None,
                    original_metadata=orig_meta,
                )
            )

            # Update model_versions.metadata to expose legacy_csghub during 008 state
            meta = dict(orig_meta)
            meta[ARCHIVE_KEY] = {
                "repo": row.csghub_repo,
                "commit_id": row.csghub_commit_id,
                "_migrated_by": "008_remove_csghub_fields",
            }
            bind.execute(
                model_versions_table.update()
                .where(model_versions_table.c.id == row.id)
                .values(metadata=meta)
            )

    # Step 3: Archive promotions published state deterministically
    if "csghub_published" in promo_cols:
        promotions_table = sa.Table(
            "promotions",
            sa.MetaData(),
            sa.Column("id", sa.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(), primary_key=True),
            sa.Column("csghub_published", sa.Boolean()),
            sa.Column("notes", sa.String()),
        )
        select_promo = sa.select(
            promotions_table.c.id,
            promotions_table.c.csghub_published,
            promotions_table.c.notes,
        )
        promo_rows = bind.execute(select_promo).fetchall()
        for prow in promo_rows:
            is_pub = bool(prow.csghub_published)
            notes = prow.notes
            has_prefix = (PREFIX in notes) if (notes is not None) else False

            # Back up original promotion record verbatim if it was published or contained prefix
            if is_pub or has_prefix:
                bind.execute(
                    backup_table.insert().values(
                        id=str(prow.id),
                        entity_type="promotion",
                        csghub_repo=None,
                        csghub_commit_id=None,
                        csghub_published=is_pub,
                        original_notes=notes,
                        original_metadata=None,
                    )
                )

            if notes is None:
                if is_pub:
                    bind.execute(
                        promotions_table.update()
                        .where(promotions_table.c.id == prow.id)
                        .values(notes=MARKER_PUB_TRUE_NULL_NOTES)
                    )
            else:
                escaped_notes = notes.replace(PREFIX, ESCAPE_PREFIX) if has_prefix else notes

                if is_pub:
                    new_notes = f"{escaped_notes}{MARKER_PUB_TRUE}"
                    bind.execute(
                        promotions_table.update()
                        .where(promotions_table.c.id == prow.id)
                        .values(notes=new_notes)
                    )
                elif has_prefix:
                    new_notes = f"{escaped_notes}{MARKER_PUB_FALSE_COLLISION}"
                    bind.execute(
                        promotions_table.update()
                        .where(promotions_table.c.id == prow.id)
                        .values(notes=new_notes)
                    )

    # Step 4: Drop the columns from the schema
    with op.batch_alter_table("model_versions") as batch_op:
        if "csghub_repo" in mv_cols:
            batch_op.drop_column("csghub_repo")
        if "csghub_commit_id" in mv_cols:
            batch_op.drop_column("csghub_commit_id")

    with op.batch_alter_table("promotions") as batch_op:
        if "csghub_published" in promo_cols:
            batch_op.drop_column("csghub_published")


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # Step 0: Pre-flight fail-safe: halt BEFORE executing any DDL or table changes
    if BACKUP_TABLE not in existing_tables:
        raise RuntimeError(
            f"Downgrade of revision 008 ('008_remove_csghub_fields') aborted: "
            f"transitional backup table '{BACKUP_TABLE}' does not exist. "
            "Reversible downgrade requires this backup table to guarantee data preservation. "
            "Halting before executing any schema modifications to ensure database integrity."
        )

    # Step 1: Re-create the columns in the schema
    with op.batch_alter_table("promotions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "csghub_published",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            )
        )

    with op.batch_alter_table("model_versions") as batch_op:
        batch_op.add_column(
            sa.Column("csghub_repo", sa.String(length=128), nullable=True)
        )
        batch_op.add_column(
            sa.Column("csghub_commit_id", sa.String(length=128), nullable=True)
        )

    model_versions_table = sa.Table(
        "model_versions",
        sa.MetaData(),
        sa.Column("id", sa.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(), primary_key=True),
        sa.Column("csghub_repo", sa.String(length=128)),
        sa.Column("csghub_commit_id", sa.String(length=128)),
        sa.Column("metadata", sa.JSON()),
    )

    promotions_table = sa.Table(
        "promotions",
        sa.MetaData(),
        sa.Column("id", sa.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(), primary_key=True),
        sa.Column("csghub_published", sa.Boolean()),
        sa.Column("notes", sa.String()),
    )

    # Step 2: Exact restoration using backup table with conflict detection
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

    # Restore model_versions without wiping post-upgrade user edits
    select_mv_backups = sa.select(
        backup_table.c.id,
        backup_table.c.csghub_repo,
        backup_table.c.csghub_commit_id,
        backup_table.c.original_metadata,
    ).where(backup_table.c.entity_type == "model_version")

    for brow in bind.execute(select_mv_backups).fetchall():
        orig_meta = brow.original_metadata
        if isinstance(orig_meta, str):
            orig_meta = json.loads(orig_meta)
        elif orig_meta is None:
            orig_meta = {}

        target_id = brow.id
        if bind.dialect.name == "postgresql":
            import uuid
            target_id = uuid.UUID(target_id)

        # Retrieve CURRENT row to preserve any post-upgrade edits made while on 008
        curr_row = bind.execute(
            sa.select(model_versions_table.c.metadata)
            .where(model_versions_table.c.id == target_id)
        ).fetchone()
        curr_meta_raw = curr_row.metadata if curr_row else {}
        if isinstance(curr_meta_raw, str):
            curr_meta = json.loads(curr_meta_raw)
        elif isinstance(curr_meta_raw, dict):
            curr_meta = dict(curr_meta_raw)
        else:
            curr_meta = {}

        # Expected 008 archival structure created during upgrade:
        expected_008_csghub = {
            "repo": brow.csghub_repo,
            "commit_id": brow.csghub_commit_id,
            "_migrated_by": "008_remove_csghub_fields",
        }
        actual_csghub = curr_meta.get(ARCHIVE_KEY)

        # Detect conflict: did a user modify legacy_csghub post-upgrade to conflicting custom data?
        if actual_csghub is not None and actual_csghub != expected_008_csghub:
            raise RuntimeError(
                f"Downgrade conflict in model_version '{target_id}': "
                f"metadata['{ARCHIVE_KEY}'] was modified post-upgrade to {actual_csghub}, "
                "conflicting with pre-upgrade state. Downgrade halted with explicit error."
            )

        # Reconcile metadata: preserve post-upgrade user edits, only restore legacy_csghub state
        if ARCHIVE_KEY in orig_meta:
            curr_meta[ARCHIVE_KEY] = orig_meta[ARCHIVE_KEY]
        else:
            curr_meta.pop(ARCHIVE_KEY, None)

        bind.execute(
            model_versions_table.update()
            .where(model_versions_table.c.id == target_id)
            .values(
                csghub_repo=brow.csghub_repo,
                csghub_commit_id=brow.csghub_commit_id,
                metadata=curr_meta,
            )
        )

    # Restore promotions without wiping post-upgrade user edits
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
        curr_notes = curr_prow.notes if curr_prow else None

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

        # Check if notes were modified post-upgrade:
        if curr_notes == expected_notes:
            # Unmodified: restore exact original notes
            restored_notes = orig_notes
        else:
            # User modified notes post-upgrade!
            # Check for ambiguous marker conflict:
            if curr_notes is not None and (
                curr_notes.endswith(MARKER_PUB_TRUE)
                or curr_notes.endswith(MARKER_PUB_FALSE_COLLISION)
                or curr_notes == MARKER_PUB_TRUE_NULL_NOTES
            ):
                raise RuntimeError(
                    f"Downgrade conflict in promotion '{target_id}': "
                    f"notes were edited post-upgrade but end with an ambiguous migration marker: '{curr_notes}'. "
                    "Downgrade halted with explicit error to prevent corrupting user text."
                )
            # User edited notes to unambiguous normal text: preserve user edits!
            restored_notes = curr_notes

        bind.execute(
            promotions_table.update()
            .where(promotions_table.c.id == target_id)
            .values(
                csghub_published=is_pub,
                notes=restored_notes,
            )
        )

    # Drop transitional backup table
    op.drop_table(BACKUP_TABLE)





