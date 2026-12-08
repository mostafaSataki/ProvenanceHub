import json
import os

from alembic import command
from alembic.config import Config

from services.platform_api.src.core.config import get_settings


def test_alembic_migrations_upgrade_and_downgrade(tmp_path):
    """Verify that Alembic runs 001_initial_schema upgrade to head and downgrade to base on fresh SQLite."""
    db_file = tmp_path / "test_migration.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # Test full reversible lifecycle up to revision 008
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")
        assert db_file.exists()

        command.downgrade(alembic_cfg, "base")
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # Upgrade to 011 (head)
        command.upgrade(alembic_cfg, "head")

        # Downgrade 011 to 010 and re-upgrade to head (011)
        command.downgrade(alembic_cfg, "010_add_model_card")
        command.upgrade(alembic_cfg, "head")

        # Downgrade 011 to 009 and re-upgrade to 011
        command.downgrade(alembic_cfg, "009_purge_csghub_legacy_data")
        command.upgrade(alembic_cfg, "head")

        # Irreversible migration 009: downgrade MUST halt with explicit RuntimeError
        import pytest
        with pytest.raises(RuntimeError) as exc_info:
            command.downgrade(alembic_cfg, "008_remove_csghub_fields")
        assert "Irreversible migration" in str(exc_info.value)
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def _seed_and_verify_migration_008_preservation(engine, alembic_cfg):
    """Core verification logic for migration 008 data preservation and exact restoration.

    Seeds diverse records including all collision scenarios, takes a snapshot before upgrade,
    upgrades to 008, verifies schema and archival, downgrades to 007, and asserts 100% exact equality.
    """
    import uuid

    import sqlalchemy as sa

    with engine.begin() as conn:
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())

        conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 'test@test.com', 'Tester', 'ADMIN')"))
        conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
        conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'test-proj', '{team_id}', '{user_id}')"))
        conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'test-model', '{project_id}', 'pytorch', 'llama', '{user_id}')"))

        # MV1: Standard populated csghub fields
        mv1_id = str(uuid.uuid4())
        mv1_meta = json.dumps({"framework_version": "2.4.0", "author": "developer-1"})

        # MV2: Adversarial collision test:
        # Pre-existing metadata["_migrated_pre_008_legacy_csghub"] AND
        # metadata["legacy_csghub"] containing _migrated_by: "008_remove_csghub_fields"
        # with populated CSGHub columns.
        mv2_id = str(uuid.uuid4())
        mv2_meta = json.dumps({
            "author": "developer-2",
            "_migrated_pre_008_legacy_csghub": "pre_existing_custom_backup_val",
            "legacy_csghub": {
                "_migrated_by": "008_remove_csghub_fields",
                "custom_field": "do_not_clobber_me",
            },
        })

        # MV3: Adversarial unpopulated collision test:
        # Unpopulated CSGHub columns, but metadata["legacy_csghub"] happens to contain
        # _migrated_by: "008_remove_csghub_fields" typed by the user. Must remain 100% untouched!
        mv3_id = str(uuid.uuid4())
        mv3_meta = json.dumps({
            "author": "developer-3",
            "legacy_csghub": {
                "_migrated_by": "008_remove_csghub_fields",
                "user_note": "typed_by_user",
            },
        })

        # MV4: Null CSGHub fields, standard metadata
        mv4_id = str(uuid.uuid4())
        mv4_meta = json.dumps({"author": "developer-4"})

        conn.execute(sa.text("""
            INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
            VALUES (:id, :model_id, :tag, 'rustfs', :uri, :state, :frozen, :repo, :commit, :metadata, :created_by)
        """), [
            {"id": mv1_id, "model_id": model_id, "tag": "v1.0.0", "uri": "s3://official-models/m/1/", "state": "RELEASED", "frozen": True, "repo": "sovereign-org/qwen-persian", "commit": "commit-sha-aaaa", "metadata": mv1_meta, "created_by": user_id},
            {"id": mv2_id, "model_id": model_id, "tag": "v2.0.0", "uri": "s3://official-models/m/2/", "state": "RELEASED", "frozen": True, "repo": "sovereign-org/qwen-persian-v2", "commit": "commit-sha-bbbb", "metadata": mv2_meta, "created_by": user_id},
            {"id": mv3_id, "model_id": model_id, "tag": "v3.0.0", "uri": "s3://official-models/m/3/", "state": "TRAINED", "frozen": False, "repo": None, "commit": None, "metadata": mv3_meta, "created_by": user_id},
            {"id": mv4_id, "model_id": model_id, "tag": "v4.0.0", "uri": "s3://official-models/m/4/", "state": "TRAINED", "frozen": False, "repo": None, "commit": None, "metadata": mv4_meta, "created_by": user_id},
        ])

        # Seed test promotions covering all combinations of published and notes collisions:
        p1_id = str(uuid.uuid4())
        p2_id = str(uuid.uuid4())
        p3_id = str(uuid.uuid4())
        p4_id = str(uuid.uuid4())
        p5_id = str(uuid.uuid4())
        p6_id = str(uuid.uuid4())
        p7_id = str(uuid.uuid4())
        p8_id = str(uuid.uuid4())
        p9_id = str(uuid.uuid4())

        conn.execute(sa.text("""
            INSERT INTO promotions (id, model_version_id, from_stage, to_stage, promoted_by, csghub_published, notes)
            VALUES (:id, :mv_id, :from_s, :to_s, :by, :pub, :notes)
        """), [
            # P1: published=True, notes=text
            {"id": p1_id, "mv_id": mv1_id, "from_s": "APPROVED", "to_s": "RELEASED", "by": user_id, "pub": True, "notes": "Approved for production"},
            # P2: published=True, notes=None
            {"id": p2_id, "mv_id": mv2_id, "from_s": "APPROVED", "to_s": "RELEASED", "by": user_id, "pub": True, "notes": None},
            # P3: published=False, notes=text
            {"id": p3_id, "mv_id": mv3_id, "from_s": "EVALUATED", "to_s": "APPROVED", "by": user_id, "pub": False, "notes": "Ready for QA"},
            # P4: published=False, notes=None
            {"id": p4_id, "mv_id": mv4_id, "from_s": "DRAFT", "to_s": "TRAINED", "by": user_id, "pub": False, "notes": None},
            # P5: published=True, notes already contains marker text
            {"id": p5_id, "mv_id": mv1_id, "from_s": "DRAFT", "to_s": "TRAINED", "by": user_id, "pub": True, "notes": "Published note with <!--__MIG_008_CSGHUB_PUB_TRUE__--> in body"},
            # P6: published=False, notes contains marker text (must NOT be marked published upon downgrade!)
            {"id": p6_id, "mv_id": mv2_id, "from_s": "DRAFT", "to_s": "TRAINED", "by": user_id, "pub": False, "notes": "Unpublished note with <!--__MIG_008_CSGHUB_PUB_TRUE__--> in body"},
            # P7: published=False, notes contains exact NULL marker
            {"id": p7_id, "mv_id": mv3_id, "from_s": "DRAFT", "to_s": "TRAINED", "by": user_id, "pub": False, "notes": "<!--__MIG_008_CSGHUB_PUB_TRUE_NULL_NOTES__-->"},
            # P8: Adversarial collision test: published=False, notes contains <!--__MIG_008_ESC_CSGHUB_ marker originally
            {"id": p8_id, "mv_id": mv4_id, "from_s": "DRAFT", "to_s": "TRAINED", "by": user_id, "pub": False, "notes": "Adversarial note containing <!--__MIG_008_ESC_CSGHUB_marker and <!--__MIG_008_CSGHUB_marker typed by user"},
            # P9: Adversarial collision test: published=True, notes contains <!--__MIG_008_ESC_CSGHUB_ marker originally
            {"id": p9_id, "mv_id": mv1_id, "from_s": "DRAFT", "to_s": "TRAINED", "by": user_id, "pub": True, "notes": "Adversarial published note containing <!--__MIG_008_ESC_CSGHUB_marker and <!--__MIG_008_CSGHUB_marker typed by user"},
        ])

    # 1. Capture EXACT snapshot of all records at revision 007 prior to upgrade
    with engine.connect() as conn:
        pre_mvs = {
            str(row.id): {
                "csghub_repo": row.csghub_repo,
                "csghub_commit_id": row.csghub_commit_id,
                "metadata": json.loads(row.metadata) if isinstance(row.metadata, str) else row.metadata,
                "lifecycle_state": row.lifecycle_state,
                "version_tag": row.version_tag,
            }
            for row in conn.execute(sa.text("SELECT id, csghub_repo, csghub_commit_id, metadata, lifecycle_state, version_tag FROM model_versions")).fetchall()
        }
        pre_promos = {
            str(row.id): {
                "csghub_published": bool(row.csghub_published),
                "notes": row.notes,
                "from_stage": row.from_stage,
                "to_stage": row.to_stage,
            }
            for row in conn.execute(sa.text("SELECT id, csghub_published, notes, from_stage, to_stage FROM promotions")).fetchall()
        }

    # 2. Upgrade to 008_remove_csghub_fields
    command.upgrade(alembic_cfg, "008_remove_csghub_fields")

    # Verify schema: columns must be absent
    inspector = sa.inspect(engine)
    mv_cols = {c["name"] for c in inspector.get_columns("model_versions")}
    promo_cols = {c["name"] for c in inspector.get_columns("promotions")}
    assert "csghub_repo" not in mv_cols
    assert "csghub_commit_id" not in mv_cols
    assert "csghub_published" not in promo_cols
    assert "_alembic_008_csghub_backup" in set(inspector.get_table_names())

    # Verify archival integrity during 008 state
    with engine.connect() as conn:
        mv1_row = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id='{mv1_id}'")).fetchone()
        mv1_m = json.loads(mv1_row.metadata) if isinstance(mv1_row.metadata, str) else mv1_row.metadata
        assert "legacy_csghub" in mv1_m
        assert mv1_m["legacy_csghub"]["repo"] == "sovereign-org/qwen-persian"
        assert mv1_m["legacy_csghub"]["commit_id"] == "commit-sha-aaaa"

        # Check collision case in MV2: populated, repo and commit are exposed in legacy_csghub
        mv2_row = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id='{mv2_id}'")).fetchone()
        mv2_m = json.loads(mv2_row.metadata) if isinstance(mv2_row.metadata, str) else mv2_row.metadata
        assert mv2_m["legacy_csghub"]["repo"] == "sovereign-org/qwen-persian-v2"

        # Check unpopulated case in MV3: completely untouched even with exact marker in user metadata
        mv3_row = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id='{mv3_id}'")).fetchone()
        mv3_m = json.loads(mv3_row.metadata) if isinstance(mv3_row.metadata, str) else mv3_row.metadata
        assert mv3_m["legacy_csghub"] == {"_migrated_by": "008_remove_csghub_fields", "user_note": "typed_by_user"}

    # 3. Downgrade back to 007_update_storage_provider_default
    command.downgrade(alembic_cfg, "007_update_storage_provider_default")

    # Verify schema: columns must be re-added and backup table dropped
    inspector = sa.inspect(engine)
    mv_cols = {c["name"] for c in inspector.get_columns("model_versions")}
    promo_cols = {c["name"] for c in inspector.get_columns("promotions")}
    assert "csghub_repo" in mv_cols
    assert "csghub_commit_id" in mv_cols
    assert "csghub_published" in promo_cols
    assert "_alembic_008_csghub_backup" not in set(inspector.get_table_names())

    # 4. EXACT VALUE COMPARISON: Every single row must match pre-upgrade snapshot 100%
    with engine.connect() as conn:
        post_mvs = {
            str(row.id): {
                "csghub_repo": row.csghub_repo,
                "csghub_commit_id": row.csghub_commit_id,
                "metadata": json.loads(row.metadata) if isinstance(row.metadata, str) else row.metadata,
                "lifecycle_state": row.lifecycle_state,
                "version_tag": row.version_tag,
            }
            for row in conn.execute(sa.text("SELECT id, csghub_repo, csghub_commit_id, metadata, lifecycle_state, version_tag FROM model_versions")).fetchall()
        }
        post_promos = {
            str(row.id): {
                "csghub_published": bool(row.csghub_published),
                "notes": row.notes,
                "from_stage": row.from_stage,
                "to_stage": row.to_stage,
            }
            for row in conn.execute(sa.text("SELECT id, csghub_published, notes, from_stage, to_stage FROM promotions")).fetchall()
        }

    # Assert 100% exact equality of all model_versions
    assert post_mvs == pre_mvs, f"Model versions mismatch!\nBefore: {pre_mvs}\nAfter: {post_mvs}"

    # Assert 100% exact equality of all promotions
    assert post_promos == pre_promos, f"Promotions mismatch!\nBefore: {pre_promos}\nAfter: {post_promos}"

    # 5. Re-upgrade cleanly to head
    command.upgrade(alembic_cfg, "head")


def test_migration_008_data_preservation_and_exact_recovery(tmp_path):
    """Verify that migration 008 preserves populated data, handles all collision edge cases,

    and restores 100% identical values upon downgrade (SQLite test).
    """
    import sqlalchemy as sa

    db_file = tmp_path / "test_data_preservation.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # Migrate up to revision 007 (prior to 008)
        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        _seed_and_verify_migration_008_preservation(engine, alembic_cfg)
        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_alembic_migrations_postgresql_optional():
    """Verify clean Alembic migration 008 upgrade, data preservation, and exact recovery

    on an isolated PostgreSQL database when TEST_POSTGRESQL_URL is explicitly provided.
    Does NOT use default host credentials, does NOT require superuser privileges,
    and protects active databases by enforcing an explicit test database URL that is confirmed empty.
    """
    import pytest
    import sqlalchemy as sa

    test_url = os.environ.get("TEST_POSTGRESQL_URL")
    if not test_url:
        pytest.skip("TEST_POSTGRESQL_URL environment variable not set; skipping optional PostgreSQL test")

    url_obj = sa.engine.make_url(test_url)
    if url_obj.database in ("platform_db", "postgres"):
        pytest.skip("TEST_POSTGRESQL_URL must point to an isolated test database (e.g. test_platform_db), not platform_db or postgres")

    # Strict isolation check: Target database MUST be verified empty before any migration runs
    engine_check = sa.create_engine(test_url)
    inspector = sa.inspect(engine_check)
    existing_tables = set(inspector.get_table_names())
    engine_check.dispose()

    if existing_tables:
        pytest.skip(
            f"TEST_POSTGRESQL_URL database '{url_obj.database}' is not empty (contains tables: {sorted(existing_tables)}). "
            "Optional PostgreSQL test requires a clean, empty database to guarantee complete isolation."
        )

    test_async_url = url_obj.set(drivername="postgresql+asyncpg").render_as_string(hide_password=False)

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", test_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = test_url
        os.environ["DATABASE_URL"] = test_async_url
        get_settings.cache_clear()

        # Migrate up to 007
        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(test_url)
        _seed_and_verify_migration_008_preservation(engine, alembic_cfg)

        # Verify alembic_version table is at head (009)
        with engine.connect() as conn:
            row = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
            assert row == "009_purge_csghub_legacy_data"
        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_008_downgrade_preserves_post_upgrade_edits(tmp_path):
    """Verify that downgrade of migration 008 preserves any edits made to metadata

    or notes while the application was running on revision 008, rather than blindly
    overwriting them with stale pre-upgrade snapshots.
    """
    import uuid

    import sqlalchemy as sa

    db_file = tmp_path / "test_post_upgrade_edits.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # 1. Upgrade to 007
        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        with engine.begin() as conn:
            user_id = str(uuid.uuid4())
            team_id = str(uuid.uuid4())
            project_id = str(uuid.uuid4())
            model_id = str(uuid.uuid4())
            mv_id = str(uuid.uuid4())
            promo_id = str(uuid.uuid4())

            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 'test@test.com', 'Tester', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'test-proj', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'test-model', '{project_id}', 'pytorch', 'llama', '{user_id}')"))

            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, 'sovereign-org/qwen-persian', 'commit-sha-aaaa', :metadata, :created_by)
            """), {"id": mv_id, "model_id": model_id, "metadata": json.dumps({"framework_version": "2.4.0", "description": "Original pre-upgrade description"}), "created_by": user_id})

            conn.execute(sa.text("""
                INSERT INTO promotions (id, model_version_id, from_stage, to_stage, promoted_by, csghub_published, notes)
                VALUES (:id, :mv_id, 'APPROVED', 'RELEASED', :by, 1, 'Original pre-upgrade notes')
            """), {"id": promo_id, "mv_id": mv_id, "by": user_id})

        # 2. Upgrade to 008_remove_csghub_fields
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # 3. Simulate post-upgrade user edits while the system is running on revision 008
        with engine.begin() as conn:
            # User modifies metadata: adds new key, updates description, adds dict
            conn.execute(sa.text("""
                UPDATE model_versions
                SET metadata = :new_metadata
                WHERE id = :id
            """), {
                "id": mv_id,
                "new_metadata": json.dumps({
                    "framework_version": "2.4.0",
                    "description": "Updated post-upgrade description",
                    "post_upgrade_tag": "prod-ready-2026",
                    "eval_metrics": {"accuracy": 0.99},
                    "legacy_csghub": {"repo": "sovereign-org/qwen-persian", "commit_id": "commit-sha-aaaa", "_migrated_by": "008_remove_csghub_fields"},
                }),
            })

            # User modifies promotion notes to unambiguous normal text
            conn.execute(sa.text("""
                UPDATE promotions
                SET notes = 'Updated post-upgrade notes by user'
                WHERE id = :id
            """), {"id": promo_id})

        # 4. Downgrade back to 007
        command.downgrade(alembic_cfg, "007_update_storage_provider_default")

        # 5. Verify that post-upgrade edits were NOT wiped by downgrade
        with engine.connect() as conn:
            row_mv = conn.execute(sa.text(f"SELECT csghub_repo, csghub_commit_id, metadata FROM model_versions WHERE id = '{mv_id}'")).fetchone()
            assert row_mv.csghub_repo == "sovereign-org/qwen-persian"
            assert row_mv.csghub_commit_id == "commit-sha-aaaa"
            restored_meta = json.loads(row_mv.metadata) if isinstance(row_mv.metadata, str) else row_mv.metadata

            # Post-upgrade edits are preserved!
            assert restored_meta["description"] == "Updated post-upgrade description"
            assert restored_meta["post_upgrade_tag"] == "prod-ready-2026"
            assert restored_meta["eval_metrics"] == {"accuracy": 0.99}
            assert "legacy_csghub" not in restored_meta

            row_promo = conn.execute(sa.text(f"SELECT csghub_published, notes FROM promotions WHERE id = '{promo_id}'")).fetchone()
            assert bool(row_promo.csghub_published) is True
            # Post-upgrade edited notes are preserved!
            assert row_promo.notes == "Updated post-upgrade notes by user"

        # 6. Re-upgrade cleanly to head
        command.upgrade(alembic_cfg, "head")
        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_008_downgrade_halts_without_backup_table(tmp_path):
    """Verify that downgrade of migration 008 halts with an explicit RuntimeError

    when the backup table is absent, and that it halts BEFORE executing any DDL or modifying the schema.
    """
    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_missing_backup.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # Upgrade to 008_remove_csghub_fields
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # Manually drop the backup table to simulate missing table scenario
        engine = sa.create_engine(db_url)
        with engine.begin() as conn:
            conn.execute(sa.text("DROP TABLE IF EXISTS _alembic_008_csghub_backup"))
        engine.dispose()

        # Attempting downgrade MUST raise RuntimeError
        with pytest.raises(RuntimeError) as exc_info:
            command.downgrade(alembic_cfg, "007_update_storage_provider_default")

        assert "transitional backup table '_alembic_008_csghub_backup' does not exist" in str(exc_info.value)

        # Assert pre-flight check halted BEFORE modifying the schema (no columns were added back)
        engine_check = sa.create_engine(db_url)
        insp = sa.inspect(engine_check)
        mv_cols = {c["name"] for c in insp.get_columns("model_versions")}
        promo_cols = {c["name"] for c in insp.get_columns("promotions")}
        assert "csghub_repo" not in mv_cols
        assert "csghub_commit_id" not in mv_cols
        assert "csghub_published" not in promo_cols
        engine_check.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_008_downgrade_halts_on_post_upgrade_legacy_csghub_conflict(tmp_path):
    """Verify that downgrade of migration 008 halts with an explicit RuntimeError

    when metadata['legacy_csghub'] was modified post-upgrade to conflicting custom data.
    """
    import uuid

    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_csghub_conflict.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, 'sovereign-org/qwen', 'sha-1111', '{}', :created_by)
            """), {"id": mv_id, "model_id": model_id, "created_by": user_id})

        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # User modifies metadata['legacy_csghub'] post-upgrade to conflicting custom values
        with engine.begin() as conn:
            conn.execute(sa.text("""
                UPDATE model_versions
                SET metadata = :new_meta
                WHERE id = :id
            """), {
                "id": mv_id,
                "new_meta": json.dumps({
                    "legacy_csghub": {"repo": "custom-user-repo", "commit_id": "custom-sha", "_migrated_by": "user_edit"}
                }),
            })

        with pytest.raises(RuntimeError) as exc_info:
            command.downgrade(alembic_cfg, "007_update_storage_provider_default")

        assert "Downgrade conflict in model_version" in str(exc_info.value)
        assert "metadata['legacy_csghub'] was modified post-upgrade" in str(exc_info.value)
        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_008_downgrade_halts_on_post_upgrade_notes_marker_conflict(tmp_path):
    """Verify that downgrade of migration 008 halts with an explicit RuntimeError

    when notes were edited post-upgrade but end with an ambiguous migration marker.
    """
    import uuid

    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_notes_conflict.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_id = str(uuid.uuid4())
        promo_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, NULL, NULL, '{}', :created_by)
            """), {"id": mv_id, "model_id": model_id, "created_by": user_id})
            conn.execute(sa.text("""
                INSERT INTO promotions (id, model_version_id, from_stage, to_stage, promoted_by, csghub_published, notes)
                VALUES (:id, :mv_id, 'APPROVED', 'RELEASED', :by, 1, 'Initial notes')
            """), {"id": promo_id, "mv_id": mv_id, "by": user_id})

        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # User modifies notes post-upgrade, and the edited text ends with the migration marker
        with engine.begin() as conn:
            conn.execute(sa.text("""
                UPDATE promotions
                SET notes = 'User typed notes that happened to end with marker <!--__MIG_008_CSGHUB_PUB_TRUE__-->'
                WHERE id = :id
            """), {"id": promo_id})

        with pytest.raises(RuntimeError) as exc_info:
            command.downgrade(alembic_cfg, "007_update_storage_provider_default")

        assert "Downgrade conflict in promotion" in str(exc_info.value)
        assert "notes were edited post-upgrade but end with an ambiguous migration marker" in str(exc_info.value)
        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_final_purge_and_cleansing(tmp_path):
    """Verify that migration 009 permanently drops the CSGHub backup table,

    cleanses residual metadata and notes markers ONLY for records whose origin is proven
    by the 008 backup table, and strictly preserves unbacked user data.
    """
    import uuid

    import sqlalchemy as sa

    db_file = tmp_path / "test_purge_009.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # 1. Start at 007 and populate records with CSGHub data
        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_id = str(uuid.uuid4())
        promo_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, 'sovereign-org/qwen', 'sha-abc', '{"custom": "data"}', :created_by)
            """), {"id": mv_id, "model_id": model_id, "created_by": user_id})
            conn.execute(sa.text("""
                INSERT INTO promotions (id, model_version_id, from_stage, to_stage, promoted_by, csghub_published, notes)
                VALUES (:id, :mv_id, 'APPROVED', 'RELEASED', :by, 1, 'Clean release notes')
            """), {"id": promo_id, "mv_id": mv_id, "by": user_id})

        # 2. Upgrade to 008: backup table is populated with mv_id and promo_id
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" in insp.get_table_names()
            row_mv = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{mv_id}'")).fetchone()
            meta = json.loads(row_mv.metadata)
            assert "legacy_csghub" in meta
            row_promo = conn.execute(sa.text(f"SELECT notes FROM promotions WHERE id = '{promo_id}'")).fetchone()
            assert "<!--__MIG_008_CSGHUB_PUB_TRUE__-->" in row_promo.notes

        # 3. Simulate unbacked records created on 008 (NOT in _alembic_008_csghub_backup):
        # A new model version with custom legacy_csghub metadata, and a promotion with marker-like text
        unbacked_mv_id = str(uuid.uuid4())
        unbacked_promo_id = str(uuid.uuid4())
        with engine.begin() as conn:
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, metadata, created_by)
                VALUES (:id, :model_id, 'v2.0.0', 'rustfs', 's3://official-models/m/2/', 'DRAFT', 0, :meta, :created_by)
            """), {
                "id": unbacked_mv_id,
                "model_id": model_id,
                "meta": json.dumps({"author": "user-dev", "legacy_csghub": {"repo": "custom-user-repo", "user_tag": "preserve_me"}}),
                "created_by": user_id,
            })
            conn.execute(sa.text("""
                INSERT INTO promotions (id, model_version_id, from_stage, to_stage, promoted_by, notes)
                VALUES (:id, :mv_id, 'DRAFT', 'STAGING', :by, 'Unbacked user note with <!--__MIG_008_CSGHUB_PUB_TRUE__-->')
            """), {"id": unbacked_promo_id, "mv_id": unbacked_mv_id, "by": user_id})

        # 4. Upgrade to 009:
        # Proven-origin records (mv_id, promo_id) are cleansed.
        # Unbacked user records (unbacked_mv_id, unbacked_promo_id) MUST be strictly preserved!
        command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" not in insp.get_table_names()

            # Proven-origin model version: legacy_csghub purged!
            row_mv = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{mv_id}'")).fetchone()
            meta = json.loads(row_mv.metadata)
            assert "legacy_csghub" not in meta
            assert meta == {"custom": "data"}

            # Proven-origin promotion: marker cleansed, notes restored to original!
            row_promo = conn.execute(sa.text(f"SELECT notes FROM promotions WHERE id = '{promo_id}'")).fetchone()
            assert row_promo.notes == "Clean release notes"

            # Unbacked model version: user's legacy_csghub is 100% PRESERVED!
            row_unbacked_mv = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{unbacked_mv_id}'")).fetchone()
            meta_unbacked = json.loads(row_unbacked_mv.metadata)
            assert meta_unbacked["legacy_csghub"] == {"repo": "custom-user-repo", "user_tag": "preserve_me"}

            # Unbacked promotion: user's marker-containing notes is 100% PRESERVED!
            row_unbacked_promo = conn.execute(sa.text(f"SELECT notes FROM promotions WHERE id = '{unbacked_promo_id}'")).fetchone()
            assert row_unbacked_promo.notes == "Unbacked user note with <!--__MIG_008_CSGHUB_PUB_TRUE__-->"

        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_downgrade_is_irreversible_and_halts(tmp_path):
    """Verify that downgrade of migration 009 halts with an explicit RuntimeError

    declaring the migration irreversible because physical data has been purged.
    """
    import pytest

    db_file = tmp_path / "test_purge_irreversible.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # Upgrade to 009 (head)
        command.upgrade(alembic_cfg, "head")

        # Downgrade MUST raise RuntimeError declaring it irreversible
        with pytest.raises(RuntimeError) as exc_info:
            command.downgrade(alembic_cfg, "008_remove_csghub_fields")

        assert "Irreversible migration" in str(exc_info.value)
        assert "permanently dropped the transitional backup table" in str(exc_info.value)
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_halts_if_backup_table_is_missing(tmp_path):
    """Verify that migration 009 upgrade halts with an explicit RuntimeError

    if _alembic_008_csghub_backup is missing, because origin provenance cannot be established.
    """
    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_purge_missing_backup.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # Upgrade to 008
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # Manually drop backup table to simulate missing table scenario
        engine = sa.create_engine(db_url)
        with engine.begin() as conn:
            conn.execute(sa.text("DROP TABLE IF EXISTS _alembic_008_csghub_backup"))
        engine.dispose()

        # Attempting upgrade to 009 MUST raise RuntimeError
        with pytest.raises(RuntimeError) as exc_info:
            command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        assert "transitional backup table '_alembic_008_csghub_backup' does not exist" in str(exc_info.value)
        assert "Safe physical purge requires the 008 backup table to establish exact origin provenance" in str(exc_info.value)
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_upgrade_halts_on_post_upgrade_legacy_csghub_conflict_and_preserves_backup_table(tmp_path):
    """Verify that migration 009 upgrade halts with an explicit RuntimeError

    when a backed-up model_version's metadata['legacy_csghub'] was modified post-upgrade,
    and guarantees that _alembic_008_csghub_backup AND the data are NOT dropped.
    """
    import uuid

    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_purge_mv_conflict.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, 'sovereign-org/qwen', 'sha-original', '{"user_key": "val"}', :created_by)
            """), {"id": mv_id, "model_id": model_id, "created_by": user_id})

        # Upgrade to 008: creates backup in _alembic_008_csghub_backup
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # User modifies metadata['legacy_csghub'] post-upgrade to conflicting content
        with engine.begin() as conn:
            conn.execute(sa.text("""
                UPDATE model_versions
                SET metadata = :new_meta
                WHERE id = :id
            """), {
                "id": mv_id,
                "new_meta": json.dumps({
                    "user_key": "val",
                    "legacy_csghub": {"repo": "modified-by-user-post-008", "commit_id": "sha-modified", "_migrated_by": "008_remove_csghub_fields"},
                }),
            })

        # Attempting upgrade to 009 MUST fail with explicit RuntimeError before dropping the backup table
        with pytest.raises(RuntimeError) as exc_info:
            command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        assert "Upgrade conflict in model_version" in str(exc_info.value)
        assert "Migration 009 halted before dropping backup table to preserve origin provenance" in str(exc_info.value)

        # Assert _alembic_008_csghub_backup table STILL EXISTS and was NOT dropped
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" in insp.get_table_names()
            # Assert user's modified metadata was NOT overwritten or dropped
            row = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{mv_id}'")).fetchone()
            meta = json.loads(row.metadata)
            assert meta["legacy_csghub"]["repo"] == "modified-by-user-post-008"

        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_upgrade_halts_on_post_upgrade_notes_conflict_and_preserves_backup_table(tmp_path):
    """Verify that migration 009 upgrade halts with an explicit RuntimeError

    when a backed-up promotion's notes were modified post-upgrade,
    and guarantees that _alembic_008_csghub_backup AND the data are NOT dropped.
    """
    import uuid

    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_purge_promo_conflict.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_id = str(uuid.uuid4())
        promo_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, NULL, NULL, '{}', :created_by)
            """), {"id": mv_id, "model_id": model_id, "created_by": user_id})
            conn.execute(sa.text("""
                INSERT INTO promotions (id, model_version_id, from_stage, to_stage, promoted_by, csghub_published, notes)
                VALUES (:id, :mv_id, 'APPROVED', 'RELEASED', :by, 1, 'Initial notes before 008')
            """), {"id": promo_id, "mv_id": mv_id, "by": user_id})

        # Upgrade to 008: creates backup in _alembic_008_csghub_backup
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # User modifies notes post-upgrade
        with engine.begin() as conn:
            conn.execute(sa.text("""
                UPDATE promotions
                SET notes = 'User modified these notes post-upgrade'
                WHERE id = :id
            """), {"id": promo_id})

        # Attempting upgrade to 009 MUST fail with explicit RuntimeError before dropping the backup table
        with pytest.raises(RuntimeError) as exc_info:
            command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        assert "Upgrade conflict in promotion" in str(exc_info.value)
        assert "Migration 009 halted before dropping backup table to preserve origin provenance" in str(exc_info.value)

        # Assert _alembic_008_csghub_backup table STILL EXISTS and was NOT dropped
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" in insp.get_table_names()
            row = conn.execute(sa.text(f"SELECT notes FROM promotions WHERE id = '{promo_id}'")).fetchone()
            assert row.notes == "User modified these notes post-upgrade"

        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_preserves_custom_pre_008_keys(tmp_path):
    """Verify that migration 009 cleanses legacy_csghub but strictly preserves

    any custom pre-008 keys (such as _migrated_pre_008_legacy_csghub) because
    they were not authored by migration 008.
    """
    import uuid

    import sqlalchemy as sa

    db_file = tmp_path / "test_purge_pre_008_key.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            conn.execute(sa.text("""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                VALUES (:id, :model_id, 'v1.0.0', 'rustfs', 's3://official-models/m/1/', 'RELEASED', 1, 'sovereign-org/qwen', 'sha-pre', :meta, :created_by)
            """), {
                "id": mv_id,
                "model_id": model_id,
                "meta": json.dumps({
                    "user_author": "developer-pre",
                    "_migrated_pre_008_legacy_csghub": "pre_existing_custom_val",
                }),
                "created_by": user_id,
            })

        # Upgrade to 008
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # Upgrade to 009: cleanses legacy_csghub, but strictly preserves _migrated_pre_008_legacy_csghub
        command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        with engine.connect() as conn:
            row = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{mv_id}'")).fetchone()
            meta = json.loads(row.metadata)
            assert "legacy_csghub" not in meta
            assert meta["user_author"] == "developer-pre"
            assert meta["_migrated_pre_008_legacy_csghub"] == "pre_existing_custom_val"

        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()


def test_migration_009_upgrade_distinguishes_deleted_from_invalid_metadata_and_halts(tmp_path):
    """Verify that migration 009 distinguishes between a genuinely deleted model_version

    (which is safely skipped) versus an existing record with NULL or unparseable metadata
    (which halts with an explicit RuntimeError BEFORE dropping _alembic_008_csghub_backup).
    """
    import uuid

    import pytest
    import sqlalchemy as sa

    db_file = tmp_path / "test_purge_invalid_metadata.db"
    db_url = f"sqlite:///{db_file}"

    alembic_cfg = Config("services/platform_api/alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    old_sync_url = os.environ.get("DATABASE_SYNC_URL")
    old_async_url = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_SYNC_URL"] = db_url
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file}"
        get_settings.cache_clear()

        # Seed 3 records before 008:
        # mv_null: will have metadata set to NULL
        # mv_corrupt: will have metadata set to unparseable JSON
        # mv_deleted: will be genuinely deleted from model_versions post-upgrade
        command.upgrade(alembic_cfg, "007_update_storage_provider_default")

        engine = sa.create_engine(db_url)
        user_id = str(uuid.uuid4())
        team_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        model_id = str(uuid.uuid4())
        mv_null_id = str(uuid.uuid4())
        mv_corrupt_id = str(uuid.uuid4())
        mv_deleted_id = str(uuid.uuid4())

        with engine.begin() as conn:
            conn.execute(sa.text(f"INSERT INTO users (id, username, email, full_name, role) VALUES ('{user_id}', 'tester', 't@t.com', 'T', 'ADMIN')"))
            conn.execute(sa.text(f"INSERT INTO teams (id, name) VALUES ('{team_id}', 'test-team')"))
            conn.execute(sa.text(f"INSERT INTO projects (id, name, team_id, created_by) VALUES ('{project_id}', 'p', '{team_id}', '{user_id}')"))
            conn.execute(sa.text(f"INSERT INTO models (id, name, project_id, framework, architecture_family, owner_id) VALUES ('{model_id}', 'm', '{project_id}', 'pytorch', 'llama', '{user_id}')"))
            for mid, tag in [(mv_null_id, 'v1.0.0'), (mv_corrupt_id, 'v2.0.0'), (mv_deleted_id, 'v3.0.0')]:
                conn.execute(sa.text("""
                    INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri, lifecycle_state, is_frozen, csghub_repo, csghub_commit_id, metadata, created_by)
                    VALUES (:id, :model_id, :tag, 'rustfs', 's3://official-models/m/', 'RELEASED', 1, 'sovereign-org/qwen', 'sha-123', '{}', :created_by)
                """), {"id": mid, "model_id": model_id, "tag": tag, "created_by": user_id})

        # Upgrade to 008: all 3 are backed up in _alembic_008_csghub_backup
        command.upgrade(alembic_cfg, "008_remove_csghub_fields")

        # Test Case 1: Record exists with NULL / non-object JSON metadata -> MUST halt with explicit error before dropping backup table
        with engine.begin() as conn:
            conn.execute(sa.text(f"UPDATE model_versions SET metadata = 'null' WHERE id = '{mv_null_id}'"))

        with pytest.raises(RuntimeError) as exc_info:
            command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        assert f"model_version '{mv_null_id}'" in str(exc_info.value)
        assert "record exists but metadata is NULL" in str(exc_info.value)
        assert "Migration 009 halted before dropping backup table" in str(exc_info.value)

        # Confirm backup table was preserved
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" in insp.get_table_names()

        # Restore valid 008 metadata to mv_null so we can test unparseable metadata
        with engine.begin() as conn:
            conn.execute(sa.text(f"""
                UPDATE model_versions
                SET metadata = '{json.dumps({"legacy_csghub": {"repo": "sovereign-org/qwen", "commit_id": "sha-123", "_migrated_by": "008_remove_csghub_fields"}})}'
                WHERE id = '{mv_null_id}'
            """))

        # Test Case 2: Record exists with unparseable metadata -> MUST halt with explicit error before dropping backup table
        with engine.begin() as conn:
            conn.execute(sa.text(f"UPDATE model_versions SET metadata = 'invalid json {{{{bad' WHERE id = '{mv_corrupt_id}'"))

        with pytest.raises(RuntimeError) as exc_info:
            command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        assert f"model_version '{mv_corrupt_id}'" in str(exc_info.value)
        assert "metadata is unparseable" in str(exc_info.value)
        assert "Migration 009 halted before dropping backup table" in str(exc_info.value)

        # Confirm backup table was preserved
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" in insp.get_table_names()

        # Restore valid 008 metadata to mv_corrupt and delete mv_deleted
        with engine.begin() as conn:
            conn.execute(sa.text(f"""
                UPDATE model_versions
                SET metadata = '{json.dumps({"legacy_csghub": {"repo": "sovereign-org/qwen", "commit_id": "sha-123", "_migrated_by": "008_remove_csghub_fields"}})}'
                WHERE id = '{mv_corrupt_id}'
            """))
            # Test Case 3: mv_deleted was genuinely deleted post-upgrade
            conn.execute(sa.text(f"DELETE FROM model_versions WHERE id = '{mv_deleted_id}'"))

        # Upgrading to 009 now succeeds cleanly because mv_deleted was genuinely deleted (not invalid)
        command.upgrade(alembic_cfg, "009_purge_csghub_legacy_data")

        # Verify that 009 succeeded and dropped the backup table now that all checks passed
        with engine.connect() as conn:
            insp = sa.inspect(conn)
            assert "_alembic_008_csghub_backup" not in insp.get_table_names()

            row_null = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{mv_null_id}'")).fetchone()
            assert "legacy_csghub" not in json.loads(row_null.metadata)

            row_corrupt = conn.execute(sa.text(f"SELECT metadata FROM model_versions WHERE id = '{mv_corrupt_id}'")).fetchone()
            assert "legacy_csghub" not in json.loads(row_corrupt.metadata)

            # mv_deleted is indeed absent
            assert conn.execute(sa.text(f"SELECT id FROM model_versions WHERE id = '{mv_deleted_id}'")).fetchone() is None

        engine.dispose()
    finally:
        if old_sync_url is not None:
            os.environ["DATABASE_SYNC_URL"] = old_sync_url
        else:
            os.environ.pop("DATABASE_SYNC_URL", None)

        if old_async_url is not None:
            os.environ["DATABASE_URL"] = old_async_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()






