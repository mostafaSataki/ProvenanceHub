"""Comprehensive unit and integration tests for scripts/migrate_object_storage.py.

Covers R-06, D-07, and RF-060:
- CLI argument validation and secret hardening
- Rejection of identical source and target endpoints
- Secret file and environment variable resolution
- Resumable, thread-safe JSON manifest operations
- Paginated object planning with metadata, tagging, source modification detection, and deletion pruning
- Exhaustive multi-page versioning and delete marker detection/safety guards
- Bounded streaming copy (singlepart and multipart) with SHA-256 computation
- Strict resume verification (detects corrupted target content on resume and re-copies)
- Non-swallowed tagging failure handling in copy_object
- Multipart abort handling on part upload failure
- Verification mode: byte-for-byte SHA-256 check, size mismatch, missing object, source drift detection
- Metadata, Content-Type, and object tag verification
- Target reconciliation: detecting unexpected orphans while ignoring test canaries, and failing on S3 errors
- Edge cases: 0-byte objects and Unicode keys
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from scripts.migrate_object_storage import (
    ConfigurationError,
    MigrationError,
    MigrationManifest,
    ObjectMigrator,
    ObjectRecord,
    parse_args,
    resolve_credentials,
    run_migration,
)


class DummyStreamingBody:
    """Helper to simulate boto3 StreamingBody from bytes."""

    def __init__(self, data: bytes):
        self._io = io.BytesIO(data)

    def read(self, amt: int | None = None) -> bytes:
        return self._io.read(amt)


# ==============================================================================
# 1. Configuration & Secret Security Tests
# ==============================================================================


class TestConfigurationAndSecurity:
    """Tests for CLI arguments, collision rejection, and secret handling."""

    def test_cli_rejects_identical_endpoints_in_copy_and_verify(self, tmp_path: Path):
        manifest_file = tmp_path / "test_manifest.json"
        args = parse_args(
            [
                "--mode",
                "copy",
                "--source-endpoint",
                "http://storage.internal:9000",
                "--target-endpoint",
                "http://storage.internal:9000",
                "--manifest",
                str(manifest_file),
            ]
        )
        with (
            patch.dict(
                "os.environ",
                {
                    "SOURCE_S3_ACCESS_KEY_ID": "src_key",
                    "SOURCE_S3_SECRET_ACCESS_KEY": "src_sec",
                    "TARGET_S3_ACCESS_KEY_ID": "tgt_key",
                    "TARGET_S3_SECRET_ACCESS_KEY": "tgt_sec",
                },
            ),
            pytest.raises(ConfigurationError, match="cannot be identical"),
        ):
            run_migration(args)

    def test_cli_missing_credentials_raises_configuration_error(self):
        with (
            patch.dict("os.environ", {}, clear=True),
            pytest.raises(ConfigurationError, match="Missing S3 credentials"),
        ):
            resolve_credentials(
                access_key_env="NON_EXISTENT_ACCESS",
                secret_key_env="NON_EXISTENT_SECRET",
            )

    def test_resolve_credentials_from_json_file(self, tmp_path: Path):
        secret_file = tmp_path / "creds.json"
        secret_file.write_text(json.dumps({"access_key": "my_access", "secret_key": "my_secret"}))

        access, secret = resolve_credentials(
            access_key_env="DUMMY_KEY",
            secret_key_env="DUMMY_SECRET",
            secret_file=secret_file,
        )
        assert access == "my_access"
        assert secret == "my_secret"

    def test_resolve_credentials_from_plaintext_file(self, tmp_path: Path):
        secret_file = tmp_path / "creds.txt"
        secret_file.write_text("plain_access\nplain_secret\n")

        access, secret = resolve_credentials(
            access_key_env="DUMMY_KEY",
            secret_key_env="DUMMY_SECRET",
            secret_file=secret_file,
        )
        assert access == "plain_access"
        assert secret == "plain_secret"

    def test_resolve_credentials_invalid_file_raises_error(self, tmp_path: Path):
        secret_file = tmp_path / "invalid_creds.txt"
        secret_file.write_text("only_one_line\n")

        with pytest.raises(ConfigurationError, match="does not contain valid credentials"):
            resolve_credentials(
                access_key_env="DUMMY_KEY",
                secret_key_env="DUMMY_SECRET",
                secret_file=secret_file,
            )

    def test_resolve_credentials_from_fallback_env_vars(self):
        with patch.dict(
            "os.environ",
            {"S3_ACCESS_KEY_ID": "fallback_key", "S3_SECRET_ACCESS_KEY": "fallback_secret"},
            clear=True,
        ):
            access, secret = resolve_credentials(
                access_key_env="SOURCE_S3_KEY",
                secret_key_env="SOURCE_S3_SECRET",
            )
            assert access == "fallback_key"
            assert secret == "fallback_secret"


# ==============================================================================
# 2. Manifest Durability & Atomic Operations Tests
# ==============================================================================


class TestManifestOperations:
    """Tests manifest storage, summarization, and atomic writes."""

    def test_manifest_atomic_save_and_load(self, tmp_path: Path):
        manifest_path = tmp_path / "subdir" / "manifest.json"
        manifest = MigrationManifest(manifest_path)
        manifest.source_endpoint = "http://source:9000"
        manifest.target_endpoint = "http://target:9000"
        manifest.buckets = ["datasets", "platform-artifacts"]

        rec = ObjectRecord(
            bucket="datasets",
            key="train/data.bin",
            size=1024,
            source_etag="abc123etag",
            source_sha256="deadbeef",
            status="planned",
        )
        manifest.record_object(rec)
        manifest.save()

        assert manifest_path.is_file()

        # Load back
        loaded = MigrationManifest.load(manifest_path)
        assert loaded.source_endpoint == "http://source:9000"
        assert loaded.target_endpoint == "http://target:9000"
        assert "datasets/train/data.bin" in loaded.objects

        loaded_rec = loaded.objects["datasets/train/data.bin"]
        assert loaded_rec.size == 1024
        assert loaded_rec.source_sha256 == "deadbeef"
        assert loaded_rec.status == "planned"

    def test_manifest_summary_calculation(self, tmp_path: Path):
        manifest = MigrationManifest(tmp_path / "manifest.json")
        manifest.record_object(
            ObjectRecord(bucket="b1", key="k1", size=100, status="copied", source_sha256="sha1")
        )
        manifest.record_object(
            ObjectRecord(bucket="b1", key="k2", size=200, status="verified", source_sha256="sha2")
        )
        manifest.record_object(
            ObjectRecord(bucket="b1", key="k3", size=300, status="failed", error="err")
        )
        manifest.record_object(ObjectRecord(bucket="b1", key="k4", size=400, status="planned"))

        summary = manifest.get_summary()
        assert summary["total_objects"] == 4
        assert summary["total_bytes"] == 1000
        assert summary["copied"] == 1
        assert summary["verified"] == 1
        assert summary["failed"] == 1
        assert summary["planned"] == 1

    def test_manifest_remove_object(self, tmp_path: Path):
        manifest = MigrationManifest(tmp_path / "manifest.json")
        manifest.record_object(ObjectRecord(bucket="b1", key="k1", size=100))
        assert "b1/k1" in manifest.objects
        manifest.remove_object("b1/k1")
        assert "b1/k1" not in manifest.objects


# ==============================================================================
# 3. Object Planning Tests
# ==============================================================================


class TestPlanning:
    """Tests scanning and planning bucket inventories."""

    def test_plan_bucket_enumerates_objects_metadata_and_tags(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_s3.get_bucket_versioning.return_value = {"Status": "Suspended"}

        paginator = MagicMock()
        paginator.paginate.return_value = [
            {
                "Contents": [
                    {"Key": "models/v1/weights.safetensors", "Size": 500, "ETag": '"etag500"'},
                    {"Key": "models/v1/config.json", "Size": 150, "ETag": '"etag150"'},
                ]
            }
        ]
        source_s3.get_paginator.return_value = paginator

        def mock_head(Bucket: str, Key: str) -> dict[str, Any]:
            if "weights" in Key:
                return {
                    "Metadata": {"framework": "pytorch"},
                    "ContentType": "application/octet-stream",
                }
            return {"Metadata": {"format": "json"}, "ContentType": "application/json"}

        source_s3.head_object.side_effect = mock_head
        source_s3.get_object_tagging.return_value = {
            "TagSet": [{"Key": "env", "Value": "production"}]
        }

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        count = migrator.plan_bucket("official-models")

        assert count == 2
        assert len(manifest.objects) == 2

        weights_rec = manifest.objects["official-models/models/v1/weights.safetensors"]
        assert weights_rec.size == 500
        assert weights_rec.source_etag == "etag500"
        assert weights_rec.metadata == {"framework": "pytorch"}
        assert weights_rec.tags == {"env": "production"}

    def test_plan_bucket_detects_source_modification_resets_status(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        # Pre-seed manifest with an already copied object
        manifest.record_object(
            ObjectRecord(
                bucket="datasets",
                key="train.parquet",
                size=1000,
                source_etag="etag_old",
                source_sha256="old_sha256",
                target_sha256="old_sha256",
                status="copied",
            )
        )

        source_s3.get_bucket_versioning.return_value = {"Status": "Suspended"}

        # Source object has modified size and ETag
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "train.parquet", "Size": 1500, "ETag": '"etag_new"'}]}
        ]
        source_s3.get_paginator.return_value = paginator
        source_s3.head_object.return_value = {"Metadata": {}, "ContentType": "application/parquet"}
        source_s3.get_object_tagging.return_value = {"TagSet": []}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        migrator.plan_bucket("datasets")

        rec = manifest.objects["datasets/train.parquet"]
        assert rec.size == 1500
        assert rec.source_etag == "etag_new"
        assert rec.status == "planned"  # reset from copied
        assert rec.source_sha256 == ""  # cleared
        assert rec.target_sha256 == ""  # cleared

    def test_plan_bucket_prunes_deleted_source_objects(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        # Manifest contains two objects
        manifest.record_object(ObjectRecord(bucket="datasets", key="surviving.txt", size=10))
        manifest.record_object(ObjectRecord(bucket="datasets", key="deleted.txt", size=20))

        source_s3.get_bucket_versioning.return_value = {"Status": "Suspended"}

        # Source scan returns only surviving.txt
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "surviving.txt", "Size": 10, "ETag": '"etag_surviving"'}]}
        ]
        source_s3.get_paginator.return_value = paginator
        source_s3.head_object.return_value = {"Metadata": {}, "ContentType": "text/plain"}
        source_s3.get_object_tagging.return_value = {"TagSet": []}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        migrator.plan_bucket("datasets")

        assert "datasets/surviving.txt" in manifest.objects
        assert "datasets/deleted.txt" not in manifest.objects  # pruned!

    def test_plan_bucket_exhaustive_versioning_detects_late_version_or_marker(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_s3.get_bucket_versioning.return_value = {"Status": "Enabled"}

        # Paginated version list: page 1 has latest versions, page 2 has a delete marker
        v_paginator = MagicMock()
        v_paginator.paginate.return_value = [
            {
                "Versions": [{"Key": f"k{i}", "IsLatest": True} for i in range(10)],
                "DeleteMarkers": [],
            },
            {
                "Versions": [],
                "DeleteMarkers": [{"Key": "hidden_delete_marker", "IsLatest": True}],
            },
        ]
        source_s3.get_paginator.return_value = v_paginator

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        with pytest.raises(ConfigurationError, match="contains delete markers"):
            migrator.plan_bucket("datasets", allow_latest_only=False)

    def test_plan_bucket_allows_versioned_bucket_with_explicit_flag(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_s3.get_bucket_versioning.return_value = {"Status": "Enabled"}
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "file.txt", "Size": 100, "ETag": '"etag1"'}]}
        ]
        source_s3.get_paginator.return_value = paginator
        source_s3.head_object.return_value = {"Metadata": {}, "ContentType": "text/plain"}
        source_s3.get_object_tagging.return_value = {"TagSet": []}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        count = migrator.plan_bucket("datasets", allow_latest_only=True)
        assert count == 1


# ==============================================================================
# 4. Streaming Copy Tests
# ==============================================================================


class TestStreamingCopy:
    """Tests for singlepart and multipart chunked streaming copy."""

    def test_copy_singlepart_computes_sha256_and_preserves_metadata_and_tags(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"Hello, ProvenanceHub RustFS streaming copy!"
        expected_sha = hashlib.sha256(data).hexdigest()

        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}

        rec = ObjectRecord(
            bucket="datasets",
            key="metadata.json",
            size=len(data),
            content_type="application/json",
            metadata={"source": "unit_test"},
            tags={"tier": "silver"},
            status="planned",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(
            source_client=source_s3,
            target_client=target_s3,
            manifest=manifest,
            chunk_size=1024,
            multipart_threshold=1024 * 1024,
        )

        ok = migrator.copy_object(rec)
        assert ok is True

        target_s3.put_object.assert_called_once_with(
            Bucket="datasets",
            Key="metadata.json",
            Body=data,
            ContentType="application/json",
            Metadata={"source": "unit_test"},
        )
        target_s3.put_object_tagging.assert_called_once_with(
            Bucket="datasets",
            Key="metadata.json",
            Tagging={"TagSet": [{"Key": "tier", "Value": "silver"}]},
        )

        assert rec.status == "copied"
        assert rec.source_sha256 == expected_sha
        assert rec.target_sha256 == expected_sha

    def test_copy_fails_when_tagging_fails(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"Test tagging failure"
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        target_s3.put_object.return_value = {}
        target_s3.put_object_tagging.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Tagging forbidden"}},
            "PutObjectTagging",
        )

        rec = ObjectRecord(
            bucket="datasets",
            key="tagged.bin",
            size=len(data),
            tags={"env": "prod"},
            status="planned",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Tagging forbidden" in (rec.error or "")

    def test_copy_multipart_chunks_and_completes(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        chunk1 = b"A" * 100
        chunk2 = b"B" * 100
        chunk3 = b"C" * 100
        data = chunk1 + chunk2 + chunk3
        expected_sha = hashlib.sha256(data).hexdigest()

        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        target_s3.create_multipart_upload.return_value = {"UploadId": "upload_123"}
        target_s3.upload_part.side_effect = [
            {"ETag": '"etag1"'},
            {"ETag": '"etag2"'},
            {"ETag": '"etag3"'},
        ]

        rec = ObjectRecord(
            bucket="official-models",
            key="large_model.bin",
            size=len(data),
            content_type="application/octet-stream",
            status="planned",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(
            source_client=source_s3,
            target_client=target_s3,
            manifest=manifest,
            chunk_size=100,
            multipart_threshold=150,
        )

        ok = migrator.copy_object(rec)
        assert ok is True

        target_s3.create_multipart_upload.assert_called_once()
        assert target_s3.upload_part.call_count == 3
        target_s3.complete_multipart_upload.assert_called_once()
        assert rec.status == "copied"
        assert rec.source_sha256 == expected_sha
        assert rec.target_sha256 == expected_sha

    def test_copy_multipart_aborts_on_failure(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"X" * 300
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        target_s3.create_multipart_upload.return_value = {"UploadId": "upload_fail_123"}
        target_s3.upload_part.side_effect = RuntimeError("Network socket timeout during upload")

        rec = ObjectRecord(
            bucket="official-models",
            key="failing_model.bin",
            size=len(data),
            status="planned",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(
            source_client=source_s3,
            target_client=target_s3,
            manifest=manifest,
            chunk_size=100,
            multipart_threshold=150,
        )

        ok = migrator.copy_object(rec)
        assert ok is False
        assert rec.status == "failed"
        assert "Network socket timeout" in (rec.error or "")

        target_s3.abort_multipart_upload.assert_called_once_with(
            Bucket="official-models",
            Key="failing_model.bin",
            UploadId="upload_fail_123",
        )

    def test_copy_resume_skips_healthy_object(self, tmp_path: Path):
        """Case 1: Healthy object with matching size, metadata, content-type, and hash MUST be skipped."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        src_data = b"Healthy content 123456"
        src_sha = hashlib.sha256(src_data).hexdigest()

        # Test A: record.status == "verified"
        rec_verified = ObjectRecord(
            bucket="official-models",
            key="model.safetensors",
            size=len(src_data),
            source_sha256=src_sha,
            target_sha256=src_sha,
            content_type="application/octet-stream",
            metadata={"sha256": src_sha},
            status="verified",
        )
        manifest.record_object(rec_verified)

        target_s3.head_object.return_value = {
            "ContentLength": len(src_data),
            "Metadata": {"sha256": src_sha},
            "ContentType": "application/octet-stream",
        }
        target_s3.get_object.return_value = {"Body": DummyStreamingBody(src_data)}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec_verified)

        assert ok is True
        target_s3.put_object.assert_not_called()
        source_s3.get_object.assert_not_called()

        # Test B: record.status == "copied" (verifies target hash stream without re-transfer)
        rec_copied = ObjectRecord(
            bucket="official-models",
            key="model2.safetensors",
            size=len(src_data),
            source_sha256=src_sha,
            content_type="application/octet-stream",
            metadata={"sha256": src_sha},
            status="copied",
        )
        manifest.record_object(rec_copied)
        target_s3.get_object.return_value = {"Body": DummyStreamingBody(src_data)}

        ok_copied = migrator.copy_object(rec_copied)
        assert ok_copied is True
        target_s3.put_object.assert_not_called()
        source_s3.get_object.assert_not_called()
        assert rec_copied.target_sha256 == src_sha

    def test_copy_resume_recopies_when_target_content_corrupted_despite_verified_status(
        self, tmp_path: Path
    ):
        """Case 4: Target content corrupted (same size & metadata, but different bytes) with status='verified' MUST re-transfer."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        good_data = b"Original uncorrupted weights bytes 12345"
        good_sha = hashlib.sha256(good_data).hexdigest()

        corrupted_data = b"Corrupted silent bitflip bytes 123456789"
        assert len(good_data) == len(corrupted_data)
        corrupted_sha = hashlib.sha256(corrupted_data).hexdigest()
        assert good_sha != corrupted_sha

        # Object is recorded as 'verified' in manifest (both source and target sha match the good data)
        rec = ObjectRecord(
            bucket="official-models",
            key="weights.safetensors",
            size=len(good_data),
            source_sha256=good_sha,
            target_sha256=good_sha,
            content_type="application/octet-stream",
            metadata={"sha256": good_sha},
            status="verified",
        )
        manifest.record_object(rec)

        # Target head returns identical size, metadata, and content-type
        target_s3.head_object.return_value = {
            "ContentLength": len(good_data),
            "Metadata": {"sha256": good_sha},
            "ContentType": "application/octet-stream",
        }
        # But target body streaming returns corrupted data!
        target_s3.get_object.return_value = {"Body": DummyStreamingBody(corrupted_data)}
        # Source returns the fresh, uncorrupted data
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(good_data)}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec)

        assert ok is True
        # Re-transfer MUST be triggered because live target hash did not match!
        target_s3.put_object.assert_called_once()
        assert rec.status == "copied"
        assert rec.target_sha256 == good_sha

    def test_copy_resume_recopies_on_size_mismatch(self, tmp_path: Path):
        """Case 2: Incorrect target size MUST trigger re-transfer even if status is verified."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        src_data = b"Original full content 12345"
        src_sha = hashlib.sha256(src_data).hexdigest()

        rec = ObjectRecord(
            bucket="official-models",
            key="truncated_model.bin",
            size=len(src_data),
            source_sha256=src_sha,
            target_sha256=src_sha,
            content_type="application/octet-stream",
            metadata={"sha256": src_sha},
            status="verified",
        )
        manifest.record_object(rec)

        # Target size is truncated (10 bytes instead of 27 bytes)
        target_s3.head_object.return_value = {
            "ContentLength": 10,
            "Metadata": {"sha256": src_sha},
            "ContentType": "application/octet-stream",
        }
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(src_data)}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec)

        assert ok is True
        # Re-transfer MUST have been triggered
        target_s3.put_object.assert_called_once()
        source_s3.get_object.assert_called_once_with(
            Bucket="official-models", Key="truncated_model.bin"
        )
        assert rec.status == "copied"
        assert rec.target_sha256 == src_sha

    def test_copy_resume_recopies_on_metadata_or_content_type_mismatch(self, tmp_path: Path):
        """Case 3: Incorrect metadata or ContentType MUST trigger re-transfer even if size matches."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        src_data = b"Model binary with metadata"
        src_sha = hashlib.sha256(src_data).hexdigest()

        # Subcase 3A: Metadata mismatch
        rec_meta = ObjectRecord(
            bucket="official-models",
            key="meta_mismatch.bin",
            size=len(src_data),
            source_sha256=src_sha,
            target_sha256=src_sha,
            content_type="application/octet-stream",
            metadata={"sha256": src_sha, "custom_tag": "v1"},
            status="verified",
        )
        manifest.record_object(rec_meta)

        # Target has empty metadata despite identical size and ContentType
        target_s3.head_object.return_value = {
            "ContentLength": len(src_data),
            "Metadata": {},
            "ContentType": "application/octet-stream",
        }
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(src_data)}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec_meta)

        assert ok is True
        target_s3.put_object.assert_called_once()
        assert rec_meta.status == "copied"

        # Subcase 3B: ContentType mismatch
        target_s3.reset_mock()
        source_s3.reset_mock()

        rec_ct = ObjectRecord(
            bucket="official-models",
            key="ct_mismatch.bin",
            size=len(src_data),
            source_sha256=src_sha,
            target_sha256=src_sha,
            content_type="application/octet-stream",
            metadata={"sha256": src_sha},
            status="verified",
        )
        manifest.record_object(rec_ct)

        # Target has different ContentType ('application/json' vs 'application/octet-stream')
        target_s3.head_object.return_value = {
            "ContentLength": len(src_data),
            "Metadata": {"sha256": src_sha},
            "ContentType": "application/json",
        }
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(src_data)}

        ok_ct = migrator.copy_object(rec_ct)
        assert ok_ct is True
        target_s3.put_object.assert_called_once()
        assert rec_ct.status == "copied"

    def test_copy_resumes_verifies_target_hash_and_recopies_on_mismatch(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        src_data = b"Original source content"
        src_sha = hashlib.sha256(src_data).hexdigest()

        corrupted_data = b"Different target data!!"  # same length (23 bytes)
        assert len(src_data) == len(corrupted_data)

        rec = ObjectRecord(
            bucket="evaluations",
            key="eval.csv",
            size=len(src_data),
            source_sha256=src_sha,
            content_type="text/csv",
            metadata={},
            status="copied",
        )
        manifest.record_object(rec)

        # Target head returns same size and matching metadata/content-type
        target_s3.head_object.return_value = {
            "ContentLength": len(src_data),
            "Metadata": {},
            "ContentType": "text/csv",
        }
        # But target body streaming returns corrupted data
        target_s3.get_object.return_value = {"Body": DummyStreamingBody(corrupted_data)}
        # Source returns fresh data for re-copy
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(src_data)}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec)

        assert ok is True
        # Verify that because hash mismatched, it did re-copy (put_object was called)
        target_s3.put_object.assert_called_once()
        assert rec.target_sha256 == src_sha

    def test_copy_handles_empty_object_and_unicode_keys(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        empty_data = b""
        empty_sha = hashlib.sha256(empty_data).hexdigest()
        unicode_key = "مدل‌های_رسمی/فارسی و English @ 2026/empty.txt"

        source_s3.get_object.return_value = {"Body": DummyStreamingBody(empty_data)}

        rec = ObjectRecord(
            bucket="official-models",
            key=unicode_key,
            size=0,
            content_type="text/plain",
            status="planned",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec)

        assert ok is True
        assert rec.status == "copied"
        assert rec.source_sha256 == empty_sha
        assert rec.target_sha256 == empty_sha


# ==============================================================================
# 5. Verification Mode Tests
# ==============================================================================


class TestVerification:
    """Tests for byte-for-byte SHA-256 verification, metadata/tag checks, and orphan reconciliation."""

    def test_verify_success_byte_for_byte_and_metadata_tags(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"Validated byte content for target verification"
        valid_sha = hashlib.sha256(data).hexdigest()

        # Source consistency check
        source_s3.head_object.return_value = {"ContentLength": len(data)}
        # Source re-hash: return same content so SHA-256 matches
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        # Target head check
        target_s3.head_object.return_value = {
            "ContentLength": len(data),
            "ContentType": "text/plain",
            "Metadata": {"framework": "pytorch"},
        }
        target_s3.get_object_tagging.return_value = {
            "TagSet": [{"Key": "env", "Value": "production"}]
        }
        target_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}

        rec = ObjectRecord(
            bucket="datasets",
            key="corpus.json",
            size=len(data),
            source_sha256=valid_sha,
            content_type="text/plain",
            metadata={"framework": "pytorch"},
            tags={"env": "production"},
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is True
        assert rec.status == "verified"
        assert rec.error is None

    def test_verify_detects_metadata_mismatch(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"Some data"
        source_s3.head_object.return_value = {"ContentLength": len(data)}
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        target_s3.head_object.return_value = {
            "ContentLength": len(data),
            "Metadata": {"tier": "silver"},
        }

        rec = ObjectRecord(
            bucket="datasets",
            key="file.bin",
            size=len(data),
            source_sha256=hashlib.sha256(data).hexdigest(),
            metadata={"tier": "gold"},
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Metadata mismatch" in (rec.error or "")

    def test_verify_detects_tags_mismatch(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"Tagged data"
        source_s3.head_object.return_value = {"ContentLength": len(data)}
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        target_s3.head_object.return_value = {"ContentLength": len(data)}
        target_s3.get_object_tagging.return_value = {
            "TagSet": [{"Key": "dept", "Value": "research"}]
        }

        rec = ObjectRecord(
            bucket="datasets",
            key="file.bin",
            size=len(data),
            source_sha256=hashlib.sha256(data).hexdigest(),
            tags={"dept": "engineering"},
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Tags mismatch" in (rec.error or "")

    def test_verify_detects_content_type_mismatch(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"JSON data"
        source_s3.head_object.return_value = {"ContentLength": len(data)}
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}
        target_s3.head_object.return_value = {
            "ContentLength": len(data),
            "ContentType": "text/plain",
        }

        rec = ObjectRecord(
            bucket="datasets",
            key="file.json",
            size=len(data),
            source_sha256=hashlib.sha256(data).hexdigest(),
            content_type="application/json",
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "ContentType mismatch" in (rec.error or "")

    def test_verify_detects_source_drift(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        # Source returns different size (modified after plan)
        source_s3.head_object.return_value = {"ContentLength": 9999}

        rec = ObjectRecord(
            bucket="datasets",
            key="file.bin",
            size=100,
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Source drift detected" in (rec.error or "")

    def test_verify_detects_hash_mismatch(self, tmp_path: Path):
        """Target content differs from source; both source and target are readable but different."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_data = b"Original source content"
        corrupted_data = b"Corrupted target bytes"
        source_sha = hashlib.sha256(source_data).hexdigest()

        source_s3.head_object.return_value = {"ContentLength": len(source_data)}
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(source_data)}
        target_s3.head_object.return_value = {"ContentLength": len(source_data)}
        target_s3.get_object.return_value = {"Body": DummyStreamingBody(corrupted_data)}

        rec = ObjectRecord(
            bucket="datasets",
            key="corpus.json",
            size=len(source_data),
            source_sha256=source_sha,
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Hash mismatch" in (rec.error or "")

    def test_verify_detects_size_mismatch(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_data = b"X" * 1000
        source_sha = hashlib.sha256(source_data).hexdigest()
        source_s3.head_object.return_value = {"ContentLength": 1000}
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(source_data)}
        target_s3.head_object.return_value = {"ContentLength": 999}

        rec = ObjectRecord(
            bucket="datasets",
            key="corpus.json",
            size=1000,
            source_sha256=source_sha,
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Size mismatch" in (rec.error or "")

    def test_reconcile_target_identifies_orphans_and_ignores_canaries(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        manifest.record_object(ObjectRecord(bucket="datasets", key="known_data.csv", size=10))

        paginator = MagicMock()
        paginator.paginate.return_value = [
            {
                "Contents": [
                    {"Key": "known_data.csv"},
                    {"Key": ".sovereign-canary-write-test-123"},
                    {"Key": "untracked_rogue_file.txt"},
                ]
            }
        ]
        target_s3.get_paginator.return_value = paginator

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        orphans = migrator.reconcile_target("datasets")

        assert len(orphans) == 1
        assert "untracked_rogue_file.txt" in orphans
        assert ".sovereign-canary-write-test-123" not in orphans

    def test_reconcile_target_raises_on_s3_client_error(self, tmp_path: Path):
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        paginator = MagicMock()
        paginator.paginate.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Forbidden"}}, "ListObjectsV2"
        )
        target_s3.get_paginator.return_value = paginator

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        with pytest.raises(MigrationError, match="Target reconciliation scan failed"):
            migrator.reconcile_target("datasets")


# ==============================================================================
# 6. End-to-End Pipeline Mock Test
# ==============================================================================


class TestEndToEndWorkflow:
    """Simulates full plan -> copy -> verify flow via run_migration."""

    def test_end_to_end_plan_copy_verify(self, tmp_path: Path):
        manifest_path = tmp_path / "e2e_manifest.json"
        mock_source = MagicMock()
        mock_target = MagicMock()

        data = b"End to end pipeline payload"
        sha = hashlib.sha256(data).hexdigest()

        # Plan mocks
        mock_source.get_bucket_versioning.return_value = {"Status": "Suspended"}
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "sample.dat", "Size": len(data), "ETag": '"abc"'}]}
        ]
        mock_source.get_paginator.return_value = paginator
        mock_source.head_object.return_value = {
            "ContentLength": len(data),
            "Metadata": {"author": "sovereign"},
            "ContentType": "application/octet-stream",
        }
        mock_source.get_object_tagging.return_value = {"TagSet": []}

        # Copy & Verify mocks — use side_effect to return fresh streams each call,
        # since copy consumes the stream and verify's source re-hash needs a new one.
        mock_target.head_bucket.return_value = {}
        mock_source.get_object.side_effect = lambda **kw: {"Body": DummyStreamingBody(data)}
        mock_target.head_object.return_value = {
            "ContentLength": len(data),
            "Metadata": {"author": "sovereign"},
            "ContentType": "application/octet-stream",
        }
        mock_target.get_object_tagging.return_value = {"TagSet": []}
        mock_target.get_object.side_effect = lambda **kw: {"Body": DummyStreamingBody(data)}

        # Target reconciliation mock
        target_paginator = MagicMock()
        target_paginator.paginate.return_value = [{"Contents": [{"Key": "sample.dat"}]}]
        mock_target.get_paginator.return_value = target_paginator

        creds = {
            "SOURCE_S3_ACCESS_KEY_ID": "src",
            "SOURCE_S3_SECRET_ACCESS_KEY": "src_sec",
            "TARGET_S3_ACCESS_KEY_ID": "tgt",
            "TARGET_S3_SECRET_ACCESS_KEY": "tgt_sec",
        }

        with (
            patch.dict("os.environ", creds),
            patch("scripts.migrate_object_storage.S3ClientFactory.create_client") as mock_factory,
        ):
            mock_factory.side_effect = [mock_source, mock_target]

            # 1. Plan
            args_plan = parse_args(
                [
                    "--mode",
                    "plan",
                    "--source-endpoint",
                    "http://source:9000",
                    "--target-endpoint",
                    "http://target:9010",
                    "--buckets",
                    "platform-artifacts",
                    "--manifest",
                    str(manifest_path),
                ]
            )
            exit_plan = run_migration(args_plan)
            assert exit_plan == 0
            assert manifest_path.is_file()

            # 2. Copy
            mock_factory.side_effect = [mock_source, mock_target]
            args_copy = parse_args(
                [
                    "--mode",
                    "copy",
                    "--source-endpoint",
                    "http://source:9000",
                    "--target-endpoint",
                    "http://target:9010",
                    "--buckets",
                    "platform-artifacts",
                    "--manifest",
                    str(manifest_path),
                ]
            )
            exit_copy = run_migration(args_copy)
            assert exit_copy == 0

            # 3. Verify
            mock_factory.side_effect = [mock_source, mock_target]
            args_verify = parse_args(
                [
                    "--mode",
                    "verify",
                    "--source-endpoint",
                    "http://source:9000",
                    "--target-endpoint",
                    "http://target:9010",
                    "--buckets",
                    "platform-artifacts",
                    "--manifest",
                    str(manifest_path),
                ]
            )
            exit_verify = run_migration(args_verify)
            assert exit_verify == 0

        # Validate final manifest state
        final_manifest = MigrationManifest.load(manifest_path)
        summary = final_manifest.get_summary()
        assert summary["total_objects"] == 1
        assert summary["verified"] == 1
        assert summary["failed"] == 0

        rec = final_manifest.objects["platform-artifacts/sample.dat"]
        assert rec.status == "verified"
        assert rec.source_sha256 == sha
        assert rec.target_sha256 == sha


# ==============================================================================
# 7. Defect Regression Tests (Review Round 2)
# ==============================================================================


class TestDefectRegressions:
    """Regression tests for the 4 defects identified during user code review."""

    def test_plan_halts_on_head_object_error(self, tmp_path: Path):
        """Defect 1: plan_bucket must halt if head_object fails, not silently lose metadata."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_s3.get_bucket_versioning.return_value = {"Status": "Suspended"}
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "model.bin", "Size": 100, "ETag": '"abc"'}]}
        ]
        source_s3.get_paginator.return_value = paginator

        # head_object fails — this MUST propagate, not be swallowed
        source_s3.head_object.side_effect = ClientError(
            {"Error": {"Code": "500", "Message": "Internal Server Error"}}, "HeadObject"
        )

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        with pytest.raises(ClientError):
            migrator.plan_bucket("platform-artifacts")

        # No object should have been recorded with empty metadata
        assert len(manifest.objects) == 0

    def test_plan_allows_nosuchtagset_error(self, tmp_path: Path):
        """Defect 1 refinement: NoSuchTagSet is a legitimate 'no tags' response."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_s3.get_bucket_versioning.return_value = {"Status": "Suspended"}
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "model.bin", "Size": 100, "ETag": '"abc"'}]}
        ]
        source_s3.get_paginator.return_value = paginator
        source_s3.head_object.return_value = {
            "ContentLength": 100,
            "Metadata": {"tier": "gold"},
            "ContentType": "application/octet-stream",
        }
        source_s3.get_object_tagging.side_effect = ClientError(
            {"Error": {"Code": "NoSuchTagSet", "Message": "No tag set"}},
            "GetObjectTagging",
        )

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        count = migrator.plan_bucket("platform-artifacts")

        assert count == 1
        rec = manifest.objects["platform-artifacts/model.bin"]
        assert rec.metadata == {"tier": "gold"}
        assert rec.tags == {}

    def test_plan_halts_on_unexpected_tagging_error(self, tmp_path: Path):
        """Defect 1: AccessDenied on get_object_tagging must halt planning."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        source_s3.get_bucket_versioning.return_value = {"Status": "Suspended"}
        paginator = MagicMock()
        paginator.paginate.return_value = [
            {"Contents": [{"Key": "model.bin", "Size": 100, "ETag": '"abc"'}]}
        ]
        source_s3.get_paginator.return_value = paginator
        source_s3.head_object.return_value = {
            "ContentLength": 100,
            "Metadata": {},
            "ContentType": "application/octet-stream",
        }
        source_s3.get_object_tagging.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Forbidden"}},
            "GetObjectTagging",
        )

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        with pytest.raises(MigrationError, match="Failed to fetch tags"):
            migrator.plan_bucket("platform-artifacts")

    def test_verify_detects_same_size_source_content_drift(self, tmp_path: Path):
        """Defect 2: source content changed but size stayed the same; verify must detect."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        original_data = b"AAAA BBBB"  # 9 bytes
        drifted_data = b"XXXX YYYY"  # 9 bytes — same size, different content
        original_sha = hashlib.sha256(original_data).hexdigest()

        source_s3.head_object.return_value = {"ContentLength": len(drifted_data)}
        # Source now returns drifted content
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(drifted_data)}

        rec = ObjectRecord(
            bucket="datasets",
            key="file.bin",
            size=len(original_data),
            source_sha256=original_sha,
            target_sha256=original_sha,
            status="copied",
        )
        manifest.record_object(rec)

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.verify_object(rec)

        assert ok is False
        assert rec.status == "failed"
        assert "Source content drift detected" in (rec.error or "")

    def test_copy_repairs_post_verify_target_corruption(self, tmp_path: Path):
        """Defect 3: copy must re-transfer even 'verified' objects if target is corrupted."""
        source_s3 = MagicMock()
        target_s3 = MagicMock()
        manifest = MigrationManifest(tmp_path / "manifest.json")

        data = b"Original good data"
        sha = hashlib.sha256(data).hexdigest()

        # Object was previously verified, but target has been corrupted
        rec = ObjectRecord(
            bucket="datasets",
            key="file.bin",
            size=len(data),
            source_sha256=sha,
            target_sha256=sha,
            status="verified",
        )
        manifest.record_object(rec)

        # Target head returns wrong metadata — forces re-transfer
        target_s3.head_object.return_value = {
            "ContentLength": len(data),
            "Metadata": {"wrong": "metadata"},
        }
        source_s3.get_object.return_value = {"Body": DummyStreamingBody(data)}

        migrator = ObjectMigrator(source_s3, target_s3, manifest)
        ok = migrator.copy_object(rec)

        # It should have re-transferred because metadata didn't match
        assert ok is True
        assert rec.status == "copied"
        target_s3.put_object.assert_called_once()

    def test_manifest_rejects_mismatched_source_endpoint(self, tmp_path: Path):
        """Defect 4: using a manifest from a different source must be rejected."""
        manifest_path = tmp_path / "manifest.json"

        # Create manifest with one endpoint
        manifest = MigrationManifest(manifest_path)
        manifest.source_endpoint = "http://old-minio:9000"
        manifest.target_endpoint = "http://old-rustfs:9010"
        manifest.buckets = ["platform-artifacts"]
        rec = ObjectRecord(bucket="platform-artifacts", key="data.bin", size=10)
        manifest.record_object(rec)
        manifest.save()

        creds = {
            "SOURCE_S3_ACCESS_KEY_ID": "src",
            "SOURCE_S3_SECRET_ACCESS_KEY": "src_sec",
            "TARGET_S3_ACCESS_KEY_ID": "tgt",
            "TARGET_S3_SECRET_ACCESS_KEY": "tgt_sec",
        }

        with (
            patch.dict("os.environ", creds),
            patch("scripts.migrate_object_storage.S3ClientFactory.create_client"),
        ):
            # Try to use with a different source endpoint
            args = parse_args(
                [
                    "--mode",
                    "plan",
                    "--source-endpoint",
                    "http://new-minio:9000",
                    "--target-endpoint",
                    "http://old-rustfs:9010",
                    "--buckets",
                    "platform-artifacts",
                    "--manifest",
                    str(manifest_path),
                ]
            )
            from scripts.migrate_object_storage import ConfigurationError as CE

            with pytest.raises(CE, match="Manifest source endpoint mismatch"):
                run_migration(args)

    def test_manifest_rejects_mismatched_target_endpoint_in_copy(self, tmp_path: Path):
        """Defect 4: using a manifest with different target in copy/verify must be rejected."""
        manifest_path = tmp_path / "manifest.json"

        manifest = MigrationManifest(manifest_path)
        manifest.source_endpoint = "http://minio:9000"
        manifest.target_endpoint = "http://old-rustfs:9010"
        manifest.buckets = ["platform-artifacts"]
        rec = ObjectRecord(bucket="platform-artifacts", key="data.bin", size=10)
        manifest.record_object(rec)
        manifest.save()

        creds = {
            "SOURCE_S3_ACCESS_KEY_ID": "src",
            "SOURCE_S3_SECRET_ACCESS_KEY": "src_sec",
            "TARGET_S3_ACCESS_KEY_ID": "tgt",
            "TARGET_S3_SECRET_ACCESS_KEY": "tgt_sec",
        }

        with (
            patch.dict("os.environ", creds),
            patch("scripts.migrate_object_storage.S3ClientFactory.create_client"),
        ):
            args = parse_args(
                [
                    "--mode",
                    "copy",
                    "--source-endpoint",
                    "http://minio:9000",
                    "--target-endpoint",
                    "http://new-rustfs:9020",
                    "--buckets",
                    "platform-artifacts",
                    "--manifest",
                    str(manifest_path),
                ]
            )
            from scripts.migrate_object_storage import ConfigurationError as CE

            with pytest.raises(CE, match="Manifest target endpoint mismatch"):
                run_migration(args)

    def test_manifest_rejects_mismatched_buckets(self, tmp_path: Path):
        """Defect 4: using a manifest with different bucket scope must be rejected."""
        manifest_path = tmp_path / "manifest.json"

        manifest = MigrationManifest(manifest_path)
        manifest.source_endpoint = "http://minio:9000"
        manifest.target_endpoint = "http://rustfs:9010"
        manifest.buckets = ["platform-artifacts"]
        rec = ObjectRecord(bucket="platform-artifacts", key="data.bin", size=10)
        manifest.record_object(rec)
        manifest.save()

        creds = {
            "SOURCE_S3_ACCESS_KEY_ID": "src",
            "SOURCE_S3_SECRET_ACCESS_KEY": "src_sec",
            "TARGET_S3_ACCESS_KEY_ID": "tgt",
            "TARGET_S3_SECRET_ACCESS_KEY": "tgt_sec",
        }

        with (
            patch.dict("os.environ", creds),
            patch("scripts.migrate_object_storage.S3ClientFactory.create_client"),
        ):
            args = parse_args(
                [
                    "--mode",
                    "plan",
                    "--source-endpoint",
                    "http://minio:9000",
                    "--target-endpoint",
                    "http://rustfs:9010",
                    "--buckets",
                    "datasets",
                    "official-models",
                    "--manifest",
                    str(manifest_path),
                ]
            )
            from scripts.migrate_object_storage import ConfigurationError as CE

            with pytest.raises(CE, match="Manifest bucket scope mismatch"):
                run_migration(args)
