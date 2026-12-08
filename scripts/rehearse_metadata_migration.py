#!/usr/bin/env python3
"""Exercise and prove complete dry-run / apply / revert lifecycle of metadata migration on a disposable database.

Implements Item 11 of pre-cutover hardening:
1. Creates temporary disposable PostgreSQL database `rehearsal_metadata_db_<timestamp>`.
2. Seeds real platform schema and records for `model_versions` with UUID types and storage_provider='minio'.
3. Executes `scripts/migrate_provider_metadata.py --mode dry-run`:
   - Asserts manifest created with planned changes.
   - Asserts database rows remain 'minio' (zero mutations).
4. Executes `scripts/migrate_provider_metadata.py --mode apply`:
   - Asserts database rows are transactionally updated to 'rustfs'.
5. Executes `scripts/migrate_provider_metadata.py --mode revert`:
   - Asserts database rows are restored back to 'minio'.
6. Drops disposable test database using WITH (FORCE).
7. Logs all empirical results.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

from sqlalchemy import create_engine, text

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("rehearse_metadata_migration")

POSTGRES_USER = os.environ.get("POSTGRES_USER", "postgres")
POSTGRES_HOST = os.environ.get("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.environ.get("POSTGRES_PORT", "5432")
POSTGRES_PASS = os.environ.get("POSTGRES_PASSWORD", "postgres_dev_secret")


def run_cli_cmd(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        logger.error("CLI Command Failed (%d):\nSTDOUT: %s\nSTDERR: %s", res.returncode, res.stdout, res.stderr)
        raise RuntimeError(f"CLI command {' '.join(cmd)} failed with exit {res.returncode}")
    return res.stdout.strip()


def main() -> int:
    ts = int(time.time())
    db_name = f"rehearsal_metadata_db_{ts}"
    admin_url = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASS}@{POSTGRES_HOST}:{POSTGRES_PORT}/postgres"
    test_db_url = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASS}@{POSTGRES_HOST}:{POSTGRES_PORT}/{db_name}"
    manifest_path = Path(f"backups/test_metadata_manifest_{ts}.json")

    logger.info("=== Starting Metadata Migration Rehearsal (dry-run / apply / revert) on %s ===", db_name)

    # 1. Create temporary database
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f"CREATE DATABASE {db_name};"))
    logger.info("Created disposable database '%s'", db_name)

    test_engine = create_engine(test_db_url)

    mv1_id = str(uuid.uuid4())
    mv2_id = str(uuid.uuid4())
    mv3_id = str(uuid.uuid4())

    try:
        # 2. Seed schema with PostgreSQL UUID column types matching platform models
        with test_engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE model_versions (
                    id UUID PRIMARY KEY,
                    model_id UUID NOT NULL,
                    version_tag VARCHAR(64) NOT NULL,
                    storage_provider VARCHAR(32) NOT NULL,
                    storage_uri VARCHAR(512) NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                );
            """))
            conn.execute(text(f"""
                INSERT INTO model_versions (id, model_id, version_tag, storage_provider, storage_uri) VALUES
                ('{mv1_id}', '{uuid.uuid4()}', 'v1.0.0', 'minio', 's3://official-models/persian-ner/v1.0.0/model.safetensors'),
                ('{mv2_id}', '{uuid.uuid4()}', 'v2.0.0', 'minio', 's3://platform-artifacts/checkpoints/run-1/model.safetensors'),
                ('{mv3_id}', '{uuid.uuid4()}', 'v1.0.0', 'huggingface', 'https://huggingface.co/org/model');
            """))

        # Verify initial state
        with test_engine.connect() as conn:
            m_providers = {str(r.id): r.storage_provider for r in conn.execute(text("SELECT id, storage_provider FROM model_versions;")).fetchall()}
        assert m_providers[mv1_id] == "minio"
        assert m_providers[mv2_id] == "minio"
        assert m_providers[mv3_id] == "huggingface"
        logger.info("Seeded 3 test rows in model_versions: 2 in-scope (minio), 1 out-of-scope (huggingface).")

        # 3. Dry-Run
        logger.info("\n--- Phase 1: Dry-Run ---")
        cmd_dry = [
            sys.executable, "scripts/migrate_provider_metadata.py",
            "--mode", "dry-run",
            "--database-url", test_db_url,
            "--manifest", str(manifest_path),
            "--source-provider", "minio",
            "--target-provider", "rustfs",
        ]
        run_cli_cmd(cmd_dry)

        # Assert no rows mutated
        with test_engine.connect() as conn:
            m_dry = {str(r.id): r.storage_provider for r in conn.execute(text("SELECT id, storage_provider FROM model_versions;")).fetchall()}
        assert m_dry == m_providers, f"Dry run mutated model_versions: {m_dry}"
        assert manifest_path.exists(), "Manifest was not generated in dry run"
        with open(manifest_path) as f:
            manifest_dry = json.load(f)
        assert manifest_dry["matched_count"] == 2, f"Expected 2 planned updates, got {manifest_dry.get('matched_count')}"
        assert len(manifest_dry["matched_rows"]) == 2
        logger.info("Dry-run PASSED: 2 rows planned, 0 rows mutated.")

        # 4. Apply
        logger.info("\n--- Phase 2: Apply ---")
        cmd_apply = [
            sys.executable, "scripts/migrate_provider_metadata.py",
            "--mode", "apply",
            "--database-url", test_db_url,
            "--manifest", str(manifest_path),
            "--source-provider", "minio",
            "--target-provider", "rustfs",
        ]
        run_cli_cmd(cmd_apply)

        # Assert in-scope rows updated to 'rustfs', out-of-scope untouched
        with test_engine.connect() as conn:
            m_apply = {str(r.id): r.storage_provider for r in conn.execute(text("SELECT id, storage_provider FROM model_versions;")).fetchall()}
        assert m_apply[mv1_id] == "rustfs"
        assert m_apply[mv2_id] == "rustfs"
        assert m_apply[mv3_id] == "huggingface"  # untouched!
        logger.info("Apply PASSED: Scoped rows updated to 'rustfs', external rows protected.")

        # 5. Revert
        logger.info("\n--- Phase 3: Revert ---")
        cmd_revert = [
            sys.executable, "scripts/migrate_provider_metadata.py",
            "--mode", "revert",
            "--database-url", test_db_url,
            "--manifest", str(manifest_path),
        ]
        run_cli_cmd(cmd_revert)

        # Assert rows restored back to original provider
        with test_engine.connect() as conn:
            m_revert = {str(r.id): r.storage_provider for r in conn.execute(text("SELECT id, storage_provider FROM model_versions;")).fetchall()}
        assert m_revert[mv1_id] == "minio"
        assert m_revert[mv2_id] == "minio"
        assert m_revert[mv3_id] == "huggingface"
        logger.info("Revert PASSED: 100% of rows restored to original provider.")

        logger.info("\n================================================================================")
        logger.info("=== Metadata Migration Rehearsal PASSED with Zero Defects ===")
        logger.info("================================================================================")
        return 0

    finally:
        test_engine.dispose()
        admin_engine.dispose()
        with create_engine(admin_url, isolation_level="AUTOCOMMIT").connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {db_name} WITH (FORCE);"))
            conn.execute(text("DROP DATABASE IF EXISTS rehearsal_metadata_db_999999 WITH (FORCE);"))
        logger.info("Dropped disposable database '%s'", db_name)
        if manifest_path.exists():
            manifest_path.unlink()


if __name__ == "__main__":
    sys.exit(main())
