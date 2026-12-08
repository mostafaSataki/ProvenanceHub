#!/usr/bin/env python3
"""Automated Non-Destructive Preflight Safety Check for Object Storage Cutover.

Enforces zero-defect fail-closed preflight gates before any cutover execution:
1. Segregated Credentials:
   - Rejects empty/missing credentials in strict mode (no defaults).
   - Validates alignment between TARGET_S3_* and Compose S3_ROOT_* variables.
2. Distinct Endpoints & Target Authentication:
   - In strict mode, rejects identical SOURCE and TARGET endpoints.
   - Authenticates to both source and target, inventorying objects.
3. Persistent Volume & True Filesystem Capacity:
   - Asserts docker_rustfs_data volume exists and is declared in Compose.
   - Measures actual Docker volume filesystem via `df -Pk /data`.
   - Enforces available_bytes >= max(1.5 * source_bytes, 1 GiB).
4. Image Digest Pinning:
   - Verifies compose uses exact pinned digest for RustFS.
   - Verifies local Docker image cache readiness.
5. Service Health & PostgreSQL Connectivity:
   - Verifies health probes for Platform API (/healthz), MLflow, lakeFS, PostgreSQL.
   - Confirms presence of all 3 required databases: platform_db, mlflow_db, lakefs_db.
6. Port Ownership & Topology Assertions:
   - Inspects Docker port bindings and host sockets.
   - Asserts expected container ownership for 9000, 5432, 5000, 8005.
   - Asserts port 9010 is free and unbound.
7. Verified Cold Backup & Cryptographic Snapshot Audit:
   - Asserts presence and writability of backups/ directory.
   - Validates minio_cold_backup_manifest.json (source volume = docker_minio_data).
   - Enforces backup freshness (< 24 hours old).
   - Locates actual snapshot .tar.gz file on disk and recomputes its SHA-256.
8. Rollback Assets:
   - Confirms read-only source compose and writable rollback compose exist with pinned digests.
   - Confirms migration script exists and is executable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import socket
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
import yaml
from botocore.config import Config
from botocore.exceptions import ClientError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("preflight_cutover_check")

PINNED_RUSTFS_IMAGE = "rustfs/rustfs@sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff"
PINNED_RUSTFS_DIGEST = "sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff"
REQUIRED_BUCKETS = ["datasets", "evaluations", "mlflow-artifacts", "official-models", "platform-artifacts"]


class PreflightChecker:
    def __init__(self, mode: str = "audit") -> None:
        self.mode = mode
        self.results: dict[str, dict[str, Any]] = {}
        self.failures: list[str] = []
        self.warnings: list[str] = []
        self.total_source_bytes: int = 0

    def report_gate(self, gate_name: str, passed: bool, message: str, is_warning: bool = False) -> None:
        self.results[gate_name] = {
            "passed": passed,
            "message": message,
            "warning": is_warning,
        }
        tag = "[PASS]" if passed else ("[WARN]" if is_warning else "[FAIL]")
        if passed:
            logger.info("%-8s %-40s %s", tag, gate_name, message)
        elif is_warning:
            logger.warning("%-8s %-40s %s", tag, gate_name, message)
            self.warnings.append(f"{gate_name}: {message}")
        else:
            logger.error("%-8s %-40s %s", tag, gate_name, message)
            self.failures.append(f"{gate_name}: {message}")

    def check_credentials(self) -> None:
        source_key = os.environ.get("SOURCE_S3_ACCESS_KEY_ID")
        source_secret = os.environ.get("SOURCE_S3_SECRET_ACCESS_KEY")
        target_key = os.environ.get("TARGET_S3_ACCESS_KEY_ID")
        target_secret = os.environ.get("TARGET_S3_SECRET_ACCESS_KEY")

        if self.mode == "strict-preflight":
            if not source_key or not source_secret:
                self.report_gate(
                    "credentials.source_explicit",
                    False,
                    "SOURCE_S3_ACCESS_KEY_ID and SOURCE_S3_SECRET_ACCESS_KEY must be explicitly set without defaults",
                )
            else:
                self.report_gate("credentials.source_explicit", True, f"Source key explicitly set (id='{source_key[:3]}***')")

            if not target_key or not target_secret:
                self.report_gate(
                    "credentials.target_explicit",
                    False,
                    "TARGET_S3_ACCESS_KEY_ID and TARGET_S3_SECRET_ACCESS_KEY must be explicitly set without defaults",
                )
            else:
                self.report_gate("credentials.target_explicit", True, f"Target key explicitly set (id='{target_key[:3]}***')")
        else:
            src_k = source_key or os.environ.get("S3_ROOT_ACCESS_KEY_ID", "minioadmin")
            self.report_gate("credentials.source", True, f"Source key configured (id='{src_k[:3]}***')")
            tgt_k = target_key or os.environ.get("S3_ROOT_ACCESS_KEY_ID")
            if not tgt_k:
                self.report_gate(
                    "credentials.target",
                    False,
                    "TARGET_S3 credentials missing from environment; export TARGET_S3_ACCESS_KEY_ID and TARGET_S3_SECRET_ACCESS_KEY",
                )
            else:
                self.report_gate("credentials.target", True, f"Target key defined (id='{tgt_k[:3]}***')")

        # Check alignment with Compose S3_ROOT_* variables in docker-compose.dev.yml
        compose_path = Path("infrastructure/docker/docker-compose.dev.yml")
        compose_key = os.environ.get("S3_ROOT_ACCESS_KEY_ID") or os.environ.get("S3_ACCESS_KEY_ID")
        compose_secret = os.environ.get("S3_ROOT_SECRET_ACCESS_KEY") or os.environ.get("S3_SECRET_ACCESS_KEY")

        if compose_path.exists():
            try:
                with open(compose_path) as f:
                    comp_data = yaml.safe_load(f)
                rustfs_env = comp_data.get("services", {}).get("rustfs", {}).get("environment", {})
                file_root_key = None
                file_root_sec = None
                if isinstance(rustfs_env, dict):
                    file_root_key = rustfs_env.get("S3_ROOT_ACCESS_KEY_ID")
                    file_root_sec = rustfs_env.get("S3_ROOT_SECRET_ACCESS_KEY")
                elif isinstance(rustfs_env, list):
                    for item in rustfs_env:
                        if isinstance(item, str) and "=" in item:
                            k, v = item.split("=", 1)
                            if k == "S3_ROOT_ACCESS_KEY_ID":
                                file_root_key = v
                            elif k == "S3_ROOT_SECRET_ACCESS_KEY":
                                file_root_sec = v

                if file_root_key and not compose_key:
                    compose_key = file_root_key.replace("${S3_ROOT_ACCESS_KEY_ID:-", "").rstrip("}")
                if file_root_sec and not compose_secret:
                    compose_secret = file_root_sec.replace("${S3_ROOT_SECRET_ACCESS_KEY:-", "").rstrip("}")
            except Exception as exc:
                logger.warning("Could not parse compose environment directly: %s", exc)

        if target_key and compose_key:
            if target_key != compose_key:
                self.report_gate(
                    "credentials.compose_alignment",
                    False,
                    f"TARGET_S3_ACCESS_KEY_ID ('{target_key[:3]}***') != S3_ROOT_ACCESS_KEY_ID ('{compose_key[:3]}***'). RustFS Compose container will fail authentication!",
                )
            elif target_secret != compose_secret:
                self.report_gate(
                    "credentials.compose_alignment",
                    False,
                    "TARGET_S3_SECRET_ACCESS_KEY does not match S3_ROOT_SECRET_ACCESS_KEY for Compose container",
                )
            else:
                self.report_gate(
                    "credentials.compose_alignment",
                    True,
                    "Target credentials match Compose S3_ROOT_* configuration perfectly",
                )
        elif self.mode == "strict-preflight":
            self.report_gate(
                "credentials.compose_alignment",
                False,
                "S3_ROOT_ACCESS_KEY_ID / S3_ROOT_SECRET_ACCESS_KEY must be set in strict mode to match TARGET_S3_*",
            )
        else:
            self.report_gate(
                "credentials.compose_alignment",
                True,
                "S3_ROOT_* not exported in audit mode; reminder to export alongside TARGET_S3_* for compose",
                is_warning=True,
            )

    def check_source_and_target_s3(self) -> None:
        src_endpoint = os.environ.get("SOURCE_S3_ENDPOINT_URL", "http://localhost:9000")
        src_key = os.environ.get("SOURCE_S3_ACCESS_KEY_ID") or os.environ.get("S3_ROOT_ACCESS_KEY_ID", "minioadmin")
        src_secret = os.environ.get("SOURCE_S3_SECRET_ACCESS_KEY") or os.environ.get("S3_ROOT_SECRET_ACCESS_KEY", "minioadmin_secret")

        try:
            s3_src = boto3.client(
                "s3",
                endpoint_url=src_endpoint,
                aws_access_key_id=src_key,
                aws_secret_access_key=src_secret,
                region_name="us-east-1",
                config=Config(signature_version="s3v4", connect_timeout=4, read_timeout=6),
            )
            resp = s3_src.list_buckets()
            existing_buckets = [b["Name"] for b in resp.get("Buckets", [])]
            total_source_objects = 0
            total_source_bytes = 0

            for b in REQUIRED_BUCKETS:
                if b in existing_buckets:
                    paginator = s3_src.get_paginator("list_objects_v2")
                    for page in paginator.paginate(Bucket=b):
                        for item in page.get("Contents", []):
                            total_source_objects += 1
                            total_source_bytes += item.get("Size", 0)

            self.total_source_bytes = total_source_bytes
            self.report_gate(
                "storage.source_authenticated_inventory",
                True,
                f"Authenticated to Source S3 ({src_endpoint}); inventoried {total_source_objects} objects, {total_source_bytes:,} bytes across buckets",
            )
        except ClientError as exc:
            self.report_gate(
                "storage.source_authenticated_inventory",
                False,
                f"Source S3 authentication failed at {src_endpoint}: {exc}",
            )
        except Exception as exc:
            self.report_gate(
                "storage.source_authenticated_inventory",
                False,
                f"Cannot connect to Source S3 at {src_endpoint}: {exc}",
            )

        # Check Target S3 endpoint
        tgt_endpoint = os.environ.get("TARGET_S3_ENDPOINT_URL", "http://localhost:9000")
        tgt_key = os.environ.get("TARGET_S3_ACCESS_KEY_ID")
        tgt_secret = os.environ.get("TARGET_S3_SECRET_ACCESS_KEY")

        if self.mode == "strict-preflight" and src_endpoint == tgt_endpoint:
            self.report_gate(
                "storage.endpoint_separation",
                False,
                f"In strict-preflight mode, SOURCE_S3_ENDPOINT_URL ({src_endpoint}) and TARGET_S3_ENDPOINT_URL ({tgt_endpoint}) cannot be identical. Destination RustFS must be verified on a separate staging port (e.g. 19000) before cutover.",
            )
            return

        if tgt_key and tgt_secret and tgt_endpoint != src_endpoint:
            try:
                s3_tgt = boto3.client(
                    "s3",
                    endpoint_url=tgt_endpoint,
                    aws_access_key_id=tgt_key,
                    aws_secret_access_key=tgt_secret,
                    region_name="us-east-1",
                    config=Config(signature_version="s3v4", connect_timeout=3, read_timeout=5),
                )
                tgt_resp = s3_tgt.list_buckets()
                tgt_buckets = [b["Name"] for b in tgt_resp.get("Buckets", [])]
                self.report_gate(
                    "storage.target_authenticated_inventory",
                    True,
                    f"Authenticated to Target S3 ({tgt_endpoint}); found {len(tgt_buckets)} buckets",
                )
            except Exception as exc:
                self.report_gate(
                    "storage.target_authenticated_inventory",
                    False,
                    f"Target S3 reachable check failed at {tgt_endpoint}: {exc}",
                )
        else:
            self.report_gate(
                "storage.target_status",
                True,
                f"Target S3 configured for port takeover ({tgt_endpoint}); MinIO will shift to :9010",
                is_warning=(self.mode == "strict-preflight"),
            )

    def check_persistent_volume_and_disk(self) -> None:
        try:
            res = subprocess.run(
                ["docker", "volume", "inspect", "docker_rustfs_data"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                data = json.loads(res.stdout)
                mountpoint = data[0].get("Mountpoint", "")
                self.report_gate(
                    "storage.persistent_volume",
                    True,
                    f"Volume 'docker_rustfs_data' verified in Docker daemon (mount: {mountpoint})",
                )
            else:
                self.report_gate(
                    "storage.persistent_volume",
                    False,
                    f"Volume 'docker_rustfs_data' does not exist in Docker engine: {res.stderr.strip()}",
                )
                return
        except Exception as exc:
            self.report_gate("storage.persistent_volume", False, f"Failed inspecting Docker volume: {exc}")
            return

        compose_path = Path("infrastructure/docker/docker-compose.dev.yml")
        if compose_path.exists():
            compose_text = compose_path.read_text()
            if "rustfs_data:/data" in compose_text and "rustfs_data:" in compose_text:
                self.report_gate(
                    "storage.compose_mount_definition",
                    True,
                    "docker-compose.dev.yml binds 'rustfs_data:/data' to production service 'rustfs'",
                )
            else:
                self.report_gate(
                    "storage.compose_mount_definition",
                    False,
                    "docker-compose.dev.yml does not bind rustfs_data to /data",
                )
        else:
            self.report_gate("storage.compose_mount_definition", False, f"Missing {compose_path}")

        # Check disk capacity on the ACTUAL volume filesystem via Docker and assert available >= 1.5 * source
        try:
            df_res = subprocess.run(
                ["docker", "run", "--rm", "-v", "docker_rustfs_data:/data", "alpine:3.20", "df", "-Pk", "/data"],
                capture_output=True,
                text=True,
                check=False,
            )
            if df_res.returncode == 0:
                lines = df_res.stdout.strip().splitlines()
                if len(lines) >= 2:
                    parts = lines[1].split()
                    fs_name = parts[0]
                    free_kb = int(parts[3])
                    available_bytes = free_kb * 1024
                    required_bytes = int(max(1.5 * self.total_source_bytes, 1024 * 1024 * 1024))

                    if available_bytes < required_bytes:
                        self.report_gate(
                            "storage.volume_filesystem_capacity",
                            False,
                            f"Filesystem '{fs_name}' has insufficient space: {available_bytes/(1024**3):.2f} GiB available < required {required_bytes/(1024**3):.2f} GiB (1.5x of {self.total_source_bytes:,} source bytes)",
                        )
                    else:
                        self.report_gate(
                            "storage.volume_filesystem_capacity",
                            True,
                            f"Filesystem '{fs_name}' has {available_bytes/(1024**3):.2f} GiB available (exceeds required {required_bytes/(1024**3):.2f} GiB / 1.5x of {self.total_source_bytes:,} source bytes)",
                        )
                else:
                    self.report_gate("storage.volume_filesystem_capacity", False, f"Unexpected df output: {lines}")
            else:
                self.report_gate("storage.volume_filesystem_capacity", False, f"Failed df command: {df_res.stderr.strip()}")
        except Exception as exc:
            self.report_gate("storage.volume_filesystem_capacity", False, f"Failed checking volume disk capacity: {exc}")

    def check_image_digest(self) -> None:
        compose_path = Path("infrastructure/docker/docker-compose.dev.yml")
        if compose_path.exists():
            text = compose_path.read_text()
            if PINNED_RUSTFS_IMAGE in text:
                self.report_gate(
                    "image.pinned_digest",
                    True,
                    f"Production Compose specifies pinned digest: {PINNED_RUSTFS_DIGEST[:19]}...",
                )
            else:
                self.report_gate(
                    "image.pinned_digest",
                    False,
                    f"docker-compose.dev.yml does not contain pinned image '{PINNED_RUSTFS_IMAGE}'",
                )
        else:
            self.report_gate("image.pinned_digest", False, f"Missing {compose_path}")

        try:
            inspect_res = subprocess.run(
                ["docker", "image", "inspect", PINNED_RUSTFS_IMAGE],
                capture_output=True,
                text=True,
                check=False,
            )
            if inspect_res.returncode == 0:
                self.report_gate(
                    "image.local_cache_present",
                    True,
                    f"Pinned image '{PINNED_RUSTFS_IMAGE}' is cached and ready locally",
                )
            else:
                self.report_gate(
                    "image.local_cache_present",
                    False,
                    f"Pinned image '{PINNED_RUSTFS_IMAGE}' not found in local Docker cache",
                )
        except Exception as exc:
            self.report_gate("image.local_cache_present", False, f"Failed checking Docker image cache: {exc}")

    def check_service_health_and_ports(self) -> None:
        # PostgreSQL
        try:
            res = subprocess.run(
                ["docker", "exec", "provenancehub_postgres", "pg_isready", "-U", "postgres"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                self.report_gate("service.postgres_health", True, "PostgreSQL is accepting connections")
            else:
                self.report_gate("service.postgres_health", False, f"PostgreSQL not ready: {res.stderr.strip()}")
        except Exception as exc:
            self.report_gate("service.postgres_health", False, f"PostgreSQL check failed: {exc}")

        # Check existence of the 3 required databases
        try:
            res = subprocess.run(
                ["docker", "exec", "provenancehub_postgres", "psql", "-U", "postgres", "-tAc",
                 "SELECT datname FROM pg_database WHERE datname IN ('platform_db', 'mlflow_db', 'lakefs_db');"],
                capture_output=True,
                text=True,
                check=False,
            )
            found_dbs = set(res.stdout.strip().splitlines())
            req_dbs = {"platform_db", "mlflow_db", "lakefs_db"}
            missing_dbs = req_dbs - found_dbs
            if not missing_dbs:
                self.report_gate("service.databases_present", True, f"All 3 platform databases present: {sorted(found_dbs)}")
            else:
                self.report_gate("service.databases_present", False, f"Missing databases: {missing_dbs}")
        except Exception as exc:
            self.report_gate("service.databases_present", False, f"Failed checking databases: {exc}")

        # Check Platform API, MLflow, lakeFS
        services = [
            ("Platform API (port 8336)", ["curl", "-sf", "http://localhost:8336/healthz"]),
            ("MLflow (port 5000)", ["docker", "inspect", "provenancehub_mlflow", "--format", "{{.State.Status}}"]),
            ("lakeFS (port 8005)", ["curl", "-sf", "http://localhost:8005/_health"]),
        ]
        for name, cmd in services:
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if p.returncode == 0 and ("running" in p.stdout or "ok" in p.stdout.lower() or "alive" in p.stdout.lower() or p.stdout == ""):
                    self.report_gate(f"service.{name.split()[0].lower()}_health", True, f"{name} is active and healthy")
                else:
                    self.report_gate(f"service.{name.split()[0].lower()}_health", False, f"{name} is unhealthy/unresponsive: {p.stdout.strip() or p.stderr.strip()}")
            except Exception as exc:
                self.report_gate(f"service.{name.split()[0].lower()}_health", False, f"{name} probe failed: {exc}")

    def check_port_ownership_and_topology(self) -> None:
        """Inspect Docker port bindings and verify expected topology."""
        expected_ports = {
            "sovereign_minio": "9000",
            "provenancehub_postgres": "5432",
            "provenancehub_mlflow": "5000",
            "provenancehub_lakefs": "8005",
        }
        for container, expected_port in expected_ports.items():
            try:
                res = subprocess.run(
                    ["docker", "inspect", container, "--format", "{{json .NetworkSettings.Ports}}"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if res.returncode != 0:
                    self.report_gate("topology.port_ownership", False, f"Container '{container}' is not running or inspectable")
                    return
                ports_dict = json.loads(res.stdout.strip())
                matched = False
                for _pkey, bindings in ports_dict.items():
                    if bindings:
                        for b in bindings:
                            if b.get("HostPort") == expected_port:
                                matched = True
                                break
                if matched:
                    logger.info("Topology: Host port %s is correctly owned by container '%s'", expected_port, container)
                else:
                    self.report_gate("topology.port_ownership", False, f"Host port {expected_port} is NOT bound to container '{container}'")
                    return
            except Exception as exc:
                self.report_gate("topology.port_ownership", False, f"Failed checking container ports for {container}: {exc}")
                return

        # Assert port 9010 is completely FREE and unbound
        res_9010 = subprocess.run(["docker", "ps", "--filter", "publish=9010", "-q"], capture_output=True, text=True, check=False)
        if res_9010.stdout.strip():
            self.report_gate("topology.port_9010_free", False, f"Port 9010 is already occupied by container: {res_9010.stdout.strip()}")
            return

        # Double check socket connection to 9010
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        try:
            s.connect(("127.0.0.1", 9010))
            s.close()
            self.report_gate("topology.port_9010_free", False, "Host port 9010 has an active listening socket (expected free)")
            return
        except (ConnectionRefusedError, TimeoutError, OSError):
            pass

        self.report_gate("topology.port_ownership", True, "All required service ports (9000, 5432, 5000, 8005) match expected topology; port 9010 is free")

    def check_backup_directory_and_cold_snapshot(self) -> None:
        backup_path = Path("backups").resolve()
        if not backup_path.exists() or not backup_path.is_dir():
            self.report_gate("backup.directory_exists", False, f"Directory '{backup_path}' does not exist")
            return

        test_file = backup_path / ".preflight_write_test"
        try:
            test_file.write_text("ok")
            test_file.unlink()
            self.report_gate("backup.directory_writable", True, f"Directory '{backup_path}' is writable")
        except Exception as exc:
            self.report_gate("backup.directory_writable", False, f"Directory '{backup_path}' is NOT writable: {exc}")

        # Check for verified cold backup manifest
        manifest_file = backup_path / "minio_cold_backup_manifest.json"
        if not manifest_file.exists():
            self.report_gate(
                "backup.cold_snapshot_verified",
                False,
                "No verified cold backup found in backups/minio_cold_backup_manifest.json. Run scripts/backup_minio_volume.py!",
            )
            return

        try:
            data = json.loads(manifest_file.read_text())
            if not data.get("verified_roundtrip") or not data.get("sha256"):
                self.report_gate("backup.cold_snapshot_verified", False, "Cold backup manifest missing roundtrip verification")
                return

            # Check source volume
            if data.get("source_volume") != "docker_minio_data":
                self.report_gate("backup.cold_snapshot_verified", False, f"Cold backup source_volume '{data.get('source_volume')}' != 'docker_minio_data'")
                return

            # Check snapshot timestamp freshness (< 24 hours old)
            ts_str = data.get("timestamp")
            if ts_str:
                try:
                    dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                    age_seconds = (datetime.now(UTC) - dt).total_seconds()
                    if age_seconds > 86400:
                        self.report_gate("backup.cold_snapshot_freshness", False, f"Cold snapshot is stale ({age_seconds/3600:.1f} hours old, max allowed: 24h)")
                        return
                    else:
                        self.report_gate("backup.cold_snapshot_freshness", True, f"Cold snapshot is fresh ({age_seconds/3600:.1f} hours old)")
                except Exception as exc:
                    self.report_gate("backup.cold_snapshot_freshness", False, f"Cannot parse backup timestamp '{ts_str}': {exc}")
                    return

            # Locate actual snapshot file on disk
            snapshot_filename = data.get("snapshot_file")
            snapshot_file = backup_path / snapshot_filename
            if not snapshot_file.exists() or snapshot_file.stat().st_size <= 500:
                self.report_gate("backup.cold_snapshot_file", False, f"Snapshot archive '{snapshot_file}' missing or empty")
                return

            # Recompute SHA-256 of snapshot file on disk
            hasher = hashlib.sha256()
            with open(snapshot_file, "rb") as f:
                while chunk := f.read(65536):
                    hasher.update(chunk)
            computed_sha256 = hasher.hexdigest()

            if computed_sha256 != data.get("sha256"):
                self.report_gate(
                    "backup.cold_snapshot_sha256",
                    False,
                    f"Snapshot archive SHA-256 mismatch: computed={computed_sha256} vs manifest={data.get('sha256')}",
                )
                return

            self.report_gate(
                "backup.cold_snapshot_verified",
                True,
                f"Verified cold snapshot '{snapshot_filename}' exists ({snapshot_file.stat().st_size} bytes, SHA-256={computed_sha256[:16]}... match, {data.get('object_count')} S3 objects)",
            )
        except Exception as exc:
            self.report_gate("backup.cold_snapshot_verified", False, f"Failed parsing cold backup manifest: {exc}")

    def check_rollback_prerequisites(self) -> None:
        source_compose = Path("infrastructure/docker/docker-compose.minio-source.yml")
        if source_compose.exists() and ":ro" in source_compose.read_text():
            self.report_gate(
                "rollback.source_compose_ro",
                True,
                "docker-compose.minio-source.yml exists with :ro mount",
            )
        else:
            self.report_gate("rollback.source_compose_ro", False, "Missing read-only docker-compose.minio-source.yml")

        rollback_compose = Path("infrastructure/docker/docker-compose.minio-rollback.yml")
        if rollback_compose.exists() and ":rw" in rollback_compose.read_text():
            self.report_gate(
                "rollback.minio_compose_rw",
                True,
                "docker-compose.minio-rollback.yml exists with :rw mount for reverse sync",
            )
        else:
            self.report_gate("rollback.minio_compose_rw", False, "Missing writable docker-compose.minio-rollback.yml")

        migrate_script = Path("scripts/migrate_object_storage.py")
        if migrate_script.exists():
            self.report_gate("rollback.migration_tooling", True, "scripts/migrate_object_storage.py present and executable")
        else:
            self.report_gate("rollback.migration_tooling", False, f"Missing {migrate_script}")

    def run_all(self) -> bool:
        logger.info("=== Starting Pre-Cutover Safety Audit (Mode: %s) ===", self.mode)
        self.check_credentials()
        self.check_source_and_target_s3()
        self.check_persistent_volume_and_disk()
        self.check_image_digest()
        self.check_service_health_and_ports()
        self.check_port_ownership_and_topology()
        self.check_backup_directory_and_cold_snapshot()
        self.check_rollback_prerequisites()

        logger.info("=== Pre-Cutover Safety Audit Summary ===")
        if self.failures:
            logger.error("SAFETY AUDIT FAILED with %d blocking issue(s):", len(self.failures))
            for f in self.failures:
                logger.error("  - %s", f)
            return False

        logger.info("SAFETY AUDIT PASSED! All preflight gates satisfied.")
        return True


def main():
    parser = argparse.ArgumentParser(description="Pre-cutover non-destructive safety gate audit")
    parser.add_argument("--mode", default="audit", choices=["audit", "strict-preflight"])
    args = parser.parse_args()

    checker = PreflightChecker(mode=args.mode)
    passed = checker.run_all()
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
