"""Unit tests for scripts/preflight_cutover_check.py enforcing fail-closed security gates."""

from __future__ import annotations

import json
import pathlib
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from scripts.preflight_cutover_check import PreflightChecker


@pytest.fixture
def mock_clean_env(monkeypatch):
    """Ensure environment is stripped of default migration credentials."""
    for key in [
        "SOURCE_S3_ACCESS_KEY_ID",
        "SOURCE_S3_SECRET_ACCESS_KEY",
        "TARGET_S3_ACCESS_KEY_ID",
        "TARGET_S3_SECRET_ACCESS_KEY",
        "S3_ROOT_ACCESS_KEY_ID",
        "S3_ROOT_SECRET_ACCESS_KEY",
        "SOURCE_S3_ENDPOINT_URL",
        "TARGET_S3_ENDPOINT_URL",
    ]:
        monkeypatch.delenv(key, raising=False)


def test_strict_preflight_fails_when_source_credentials_missing(mock_clean_env, monkeypatch):
    monkeypatch.setenv("TARGET_S3_ACCESS_KEY_ID", "target_user")
    monkeypatch.setenv("TARGET_S3_SECRET_ACCESS_KEY", "target_secret")
    monkeypatch.setenv("S3_ROOT_ACCESS_KEY_ID", "target_user")
    monkeypatch.setenv("S3_ROOT_SECRET_ACCESS_KEY", "target_secret")

    checker = PreflightChecker(mode="strict-preflight")
    checker.check_credentials()
    assert not checker.results["credentials.source_explicit"]["passed"]
    assert any("credentials.source_explicit" in f for f in checker.failures)


def test_strict_preflight_fails_when_target_credentials_missing(mock_clean_env, monkeypatch):
    monkeypatch.setenv("SOURCE_S3_ACCESS_KEY_ID", "source_user")
    monkeypatch.setenv("SOURCE_S3_SECRET_ACCESS_KEY", "source_secret")

    checker = PreflightChecker(mode="strict-preflight")
    checker.check_credentials()
    assert not checker.results["credentials.target_explicit"]["passed"]
    assert any("credentials.target_explicit" in f for f in checker.failures)


def test_strict_preflight_fails_on_compose_credential_mismatch(mock_clean_env, monkeypatch):
    monkeypatch.setenv("SOURCE_S3_ACCESS_KEY_ID", "source_user")
    monkeypatch.setenv("SOURCE_S3_SECRET_ACCESS_KEY", "source_secret")
    monkeypatch.setenv("TARGET_S3_ACCESS_KEY_ID", "target_user_A")
    monkeypatch.setenv("TARGET_S3_SECRET_ACCESS_KEY", "target_secret_A")
    monkeypatch.setenv("S3_ROOT_ACCESS_KEY_ID", "target_user_B")  # Mismatch!
    monkeypatch.setenv("S3_ROOT_SECRET_ACCESS_KEY", "target_secret_A")

    checker = PreflightChecker(mode="strict-preflight")
    checker.check_credentials()
    assert not checker.results["credentials.compose_alignment"]["passed"]
    assert any("credentials.compose_alignment" in f for f in checker.failures)


def test_strict_preflight_fails_when_endpoints_identical(mock_clean_env, monkeypatch):
    monkeypatch.setenv("SOURCE_S3_ACCESS_KEY_ID", "source_user")
    monkeypatch.setenv("SOURCE_S3_SECRET_ACCESS_KEY", "source_secret")
    monkeypatch.setenv("TARGET_S3_ACCESS_KEY_ID", "target_user")
    monkeypatch.setenv("TARGET_S3_SECRET_ACCESS_KEY", "target_secret")
    monkeypatch.setenv("SOURCE_S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("TARGET_S3_ENDPOINT_URL", "http://localhost:9000")

    checker = PreflightChecker(mode="strict-preflight")
    with patch("boto3.client") as mock_boto:
        mock_client = MagicMock()
        mock_client.list_buckets.return_value = {"Buckets": [{"Name": "datasets"}]}
        mock_boto.return_value = mock_client
        checker.check_source_and_target_s3()

    assert not checker.results["storage.endpoint_separation"]["passed"]
    assert any("storage.endpoint_separation" in f for f in checker.failures)


def test_preflight_fails_when_volume_disk_insufficient(mock_clean_env):
    checker = PreflightChecker(mode="audit")
    checker.total_source_bytes = 10 * 1024 * 1024 * 1024  # 10 GiB source

    with patch("subprocess.run") as mock_run:
        mock_inspect = MagicMock(returncode=0, stdout='[{"Mountpoint": "/var/lib/docker/volumes/..."}]')
        # Only 5 GiB available (less than 1.5 * 10 GiB = 15 GiB)
        mock_df = MagicMock(returncode=0, stdout="Filesystem 1048576 5242880 5242880 50% /data\n/dev/sda 1048576 5242880 5242880 50% /data\n")
        mock_run.side_effect = [mock_inspect, mock_df]
        checker.check_persistent_volume_and_disk()

    assert not checker.results["storage.volume_filesystem_capacity"]["passed"]
    assert any("storage.volume_filesystem_capacity" in f for f in checker.failures)


def test_preflight_fails_when_cold_backup_manifest_missing(tmp_path, monkeypatch):
    checker = PreflightChecker(mode="audit")
    empty_backup_dir = tmp_path / "backups"
    empty_backup_dir.mkdir()
    monkeypatch.setattr("scripts.preflight_cutover_check.Path", lambda p: empty_backup_dir if p == "backups" else pathlib.Path(p))

    checker.check_backup_directory_and_cold_snapshot()
    assert not checker.results["backup.cold_snapshot_verified"]["passed"]
    assert any("backup.cold_snapshot_verified" in f for f in checker.failures)


def test_preflight_fails_when_snapshot_file_missing_despite_manifest(tmp_path, monkeypatch):
    checker = PreflightChecker(mode="audit")
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    manifest_data = {
        "source_volume": "docker_minio_data",
        "timestamp": datetime.now(UTC).isoformat(),
        "snapshot_file": "missing_snapshot.tar.gz",
        "sha256": "fake_hash",
        "verified_roundtrip": True,
    }
    (backup_dir / "minio_cold_backup_manifest.json").write_text(json.dumps(manifest_data))
    monkeypatch.setattr("scripts.preflight_cutover_check.Path", lambda p: backup_dir if p == "backups" else pathlib.Path(p))

    checker.check_backup_directory_and_cold_snapshot()
    assert not checker.results["backup.cold_snapshot_file"]["passed"]
    assert any("backup.cold_snapshot_file" in f for f in checker.failures)


def test_preflight_fails_when_snapshot_sha256_mismatched(tmp_path, monkeypatch):
    checker = PreflightChecker(mode="audit")
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    snap_file = backup_dir / "test_snap.tar.gz"
    snap_file.write_bytes(b"A" * 1024)

    manifest_data = {
        "source_volume": "docker_minio_data",
        "timestamp": datetime.now(UTC).isoformat(),
        "snapshot_file": "test_snap.tar.gz",
        "sha256": "wrong_hash_12345",
        "verified_roundtrip": True,
    }
    (backup_dir / "minio_cold_backup_manifest.json").write_text(json.dumps(manifest_data))
    monkeypatch.setattr("scripts.preflight_cutover_check.Path", lambda p: backup_dir if p == "backups" else pathlib.Path(p))

    checker.check_backup_directory_and_cold_snapshot()
    assert not checker.results["backup.cold_snapshot_sha256"]["passed"]
    assert any("backup.cold_snapshot_sha256" in f for f in checker.failures)


def test_preflight_fails_when_snapshot_is_stale(tmp_path, monkeypatch):
    checker = PreflightChecker(mode="audit")
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    snap_file = backup_dir / "test_snap.tar.gz"
    snap_file.write_bytes(b"A" * 1024)

    # 48 hours ago
    manifest_data = {
        "source_volume": "docker_minio_data",
        "timestamp": (datetime.now(UTC) - timedelta(hours=48)).isoformat(),
        "snapshot_file": "test_snap.tar.gz",
        "sha256": "any_hash",
        "verified_roundtrip": True,
    }
    (backup_dir / "minio_cold_backup_manifest.json").write_text(json.dumps(manifest_data))
    monkeypatch.setattr("scripts.preflight_cutover_check.Path", lambda p: backup_dir if p == "backups" else pathlib.Path(p))

    checker.check_backup_directory_and_cold_snapshot()
    assert not checker.results["backup.cold_snapshot_freshness"]["passed"]
    assert any("backup.cold_snapshot_freshness" in f for f in checker.failures)


def test_preflight_fails_when_port_9010_occupied():
    checker = PreflightChecker(mode="audit")
    with patch("subprocess.run") as mock_run:
        # Ports 9000, 5432, 5000, 8005 ok, but port 9010 has active container
        mock_ports = json.dumps({"9000/tcp": [{"HostPort": "9000"}]})
        mock_postgres = json.dumps({"5432/tcp": [{"HostPort": "5432"}]})
        mock_mlflow = json.dumps({"5000/tcp": [{"HostPort": "5000"}]})
        mock_lakefs = json.dumps({"8005/tcp": [{"HostPort": "8005"}]})
        mock_run.side_effect = [
            MagicMock(returncode=0, stdout=mock_ports),
            MagicMock(returncode=0, stdout=mock_postgres),
            MagicMock(returncode=0, stdout=mock_mlflow),
            MagicMock(returncode=0, stdout=mock_lakefs),
            MagicMock(returncode=0, stdout="rogue_container_id\n"),  # 9010 occupied!
        ]
        checker.check_port_ownership_and_topology()

    assert not checker.results["topology.port_9010_free"]["passed"]
    assert any("topology.port_9010_free" in f for f in checker.failures)


def test_preflight_fails_when_source_authentication_fails(mock_clean_env, monkeypatch):
    monkeypatch.setenv("SOURCE_S3_ACCESS_KEY_ID", "wrong_user")
    monkeypatch.setenv("SOURCE_S3_SECRET_ACCESS_KEY", "wrong_secret")

    checker = PreflightChecker(mode="audit")
    with patch("boto3.client") as mock_boto:
        mock_client = MagicMock()
        mock_client.list_buckets.side_effect = ClientError({"Error": {"Code": "InvalidAccessKeyId", "Message": "Forbidden"}}, "ListBuckets")
        mock_boto.return_value = mock_client
        checker.check_source_and_target_s3()

    assert not checker.results["storage.source_authenticated_inventory"]["passed"]
    assert any("storage.source_authenticated_inventory" in f for f in checker.failures)


def test_strict_preflight_passes_when_all_credentials_aligned(mock_clean_env, monkeypatch):
    monkeypatch.setenv("SOURCE_S3_ACCESS_KEY_ID", "src_id")
    monkeypatch.setenv("SOURCE_S3_SECRET_ACCESS_KEY", "src_sec")
    monkeypatch.setenv("TARGET_S3_ACCESS_KEY_ID", "tgt_id")
    monkeypatch.setenv("TARGET_S3_SECRET_ACCESS_KEY", "tgt_sec")
    monkeypatch.setenv("S3_ROOT_ACCESS_KEY_ID", "tgt_id")
    monkeypatch.setenv("S3_ROOT_SECRET_ACCESS_KEY", "tgt_sec")

    checker = PreflightChecker(mode="strict-preflight")
    checker.check_credentials()
    assert checker.results["credentials.source_explicit"]["passed"]
    assert checker.results["credentials.target_explicit"]["passed"]
    assert checker.results["credentials.compose_alignment"]["passed"]
    assert len(checker.failures) == 0
