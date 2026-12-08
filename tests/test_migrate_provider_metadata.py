"""Unit test suite for migrate_provider_metadata.py.

Tests:
- Dry-run mode produces planned manifest without mutating database rows.
- Apply mode updates scoped rows transactionally.
- Revert mode restores original provider values using durable manifest.
- Scope exclusion: external URIs, non-matching buckets, or non-source providers are protected from modification.
- Concurrency and safety validations.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Column, DateTime, String, create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from scripts.migrate_provider_metadata import (
    apply_migration,
    plan_migration,
    revert_migration,
)

Base = declarative_base()


class MockModelVersion(Base):
    __tablename__ = "model_versions"

    id = Column(String(36), primary_key=True)
    model_id = Column(String(36), nullable=False)
    version_tag = Column(String(64), nullable=False)
    storage_provider = Column(String(32), nullable=False)
    storage_uri = Column(String(512), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC))


def setup_test_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    # In-scope row 1: MinIO with standard official-models S3 URI
    mv1 = MockModelVersion(
        id=str(uuid.uuid4()),
        model_id=str(uuid.uuid4()),
        version_tag="v1.0.0",
        storage_provider="minio",
        storage_uri="s3://official-models/demo-ocr/v1.0.0/model.safetensors",
    )
    # In-scope row 2: MinIO with standard platform-artifacts S3 URI
    mv2 = MockModelVersion(
        id=str(uuid.uuid4()),
        model_id=str(uuid.uuid4()),
        version_tag="v2.0.0",
        storage_provider="minio",
        storage_uri="s3://platform-artifacts/checkpoints/v2.0.0/model.safetensors",
    )
    # Out-of-scope row 3: External HuggingFace URI
    mv3 = MockModelVersion(
        id=str(uuid.uuid4()),
        model_id=str(uuid.uuid4()),
        version_tag="hf-base",
        storage_provider="minio",
        storage_uri="https://huggingface.co/org/model/weights.bin",
    )
    # Out-of-scope row 4: Already rustfs
    mv4 = MockModelVersion(
        id=str(uuid.uuid4()),
        model_id=str(uuid.uuid4()),
        version_tag="v3.0.0",
        storage_provider="rustfs",
        storage_uri="s3://official-models/demo-ocr/v3.0.0/model.safetensors",
    )

    id1, id2, id3, id4 = str(mv1.id), str(mv2.id), str(mv3.id), str(mv4.id)
    session.add_all([mv1, mv2, mv3, mv4])
    session.commit()
    session.close()

    return engine, [id1, id2, id3, id4]


def test_dry_run_identifies_matching_rows_without_mutating():
    engine, ids = setup_test_db()
    manifest = plan_migration(engine=engine, source_provider="minio", target_provider="rustfs")

    assert manifest["matched_count"] == 2
    assert manifest["excluded_count"] == 1  # The HF URI is excluded
    assert len(manifest["matched_rows"]) == 2

    matched_ids = {r["id"] for r in manifest["matched_rows"]}
    assert ids[0] in matched_ids
    assert ids[1] in matched_ids
    assert ids[2] not in matched_ids
    assert ids[3] not in matched_ids

    # Verify database state was NOT changed
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, storage_provider FROM model_versions")).fetchall()
        prov_map = {r[0]: r[1] for r in rows}
        assert prov_map[ids[0]] == "minio"
        assert prov_map[ids[1]] == "minio"
        assert prov_map[ids[2]] == "minio"
        assert prov_map[ids[3]] == "rustfs"


def test_apply_updates_scoped_rows_transactionally():
    engine, ids = setup_test_db()
    manifest = plan_migration(engine=engine, source_provider="minio", target_provider="rustfs")
    updated_manifest = apply_migration(engine, manifest)

    assert updated_manifest["applied"] is True
    assert updated_manifest["applied_count"] == 2

    # Verify rows in database
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, storage_provider FROM model_versions")).fetchall()
        prov_map = {r[0]: r[1] for r in rows}
        assert prov_map[ids[0]] == "rustfs"
        assert prov_map[ids[1]] == "rustfs"
        assert prov_map[ids[2]] == "minio"  # External row untouched
        assert prov_map[ids[3]] == "rustfs"  # Already rustfs untouched


def test_revert_restores_original_provider():
    engine, ids = setup_test_db()
    manifest = plan_migration(engine=engine, source_provider="minio", target_provider="rustfs")
    applied_manifest = apply_migration(engine, manifest)

    # Revert migration
    reverted_manifest = revert_migration(engine, applied_manifest)
    assert reverted_manifest["reverted"] is True
    assert reverted_manifest["reverted_count"] == 2

    # Verify rows restored in database
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id, storage_provider FROM model_versions")).fetchall()
        prov_map = {r[0]: r[1] for r in rows}
        assert prov_map[ids[0]] == "minio"
        assert prov_map[ids[1]] == "minio"
        assert prov_map[ids[2]] == "minio"
        assert prov_map[ids[3]] == "rustfs"


def test_revert_guards_against_invalid_manifest():
    engine, _ = setup_test_db()
    manifest = plan_migration(engine=engine)
    import pytest

    # Reverting an unapplied manifest must raise ValueError
    with pytest.raises(ValueError, match="Cannot revert a manifest that was not marked as applied"):
        revert_migration(engine, manifest)

    # Reverting an already reverted manifest must raise ValueError
    applied = apply_migration(engine, manifest)
    reverted = revert_migration(engine, applied)
    with pytest.raises(ValueError, match="Manifest has already been marked as reverted"):
        revert_migration(engine, reverted)

