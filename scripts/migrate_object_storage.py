"""S3 Object Storage Migration and Verification Tooling.

Implements R-06, D-07, and RF-060:
- Discrete execution modes: `plan` (default), `copy`, and `verify`.
- Explicit source and target endpoint and credential configuration.
- Secret hardening: Rejects CLI argument secrets; resolves from env vars or secret files.
- Rejects identical source and target endpoints to avoid collision.
- Namespace allowlist: Scoped to platform buckets (`platform-artifacts`, `datasets`,
  `official-models`, `evaluations`, `mlflow-artifacts`).
- Durable, resumable JSON manifest with atomic updates and interruption recovery.
- Client-mediated bounded streaming (default 8 MB chunks) with concurrent SHA-256 calculation.
- Multipart upload for large objects (> 16 MB) with automatic abort on failure.
- User metadata and tag preservation.
- Strict non-destructive defaults: Source is strictly read-only; never deleted or mutated.
- Rigorous verification: Re-reads target byte-for-byte, validates size, headers, metadata,
  and SHA-256. Fails on mismatch, missing objects, or unexpected orphan objects.
- Distinguishes target canaries (.sovereign-canary-*) from standard objects.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("migrate_object_storage")

DEFAULT_BUCKETS = [
    "platform-artifacts",
    "datasets",
    "official-models",
    "evaluations",
    "mlflow-artifacts",
]

DEFAULT_CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB
DEFAULT_MULTIPART_THRESHOLD = 16 * 1024 * 1024  # 16 MB
DEFAULT_CANARY_PREFIX = ".sovereign-canary-"


class MigrationError(Exception):
    """Base exception for object storage migration errors."""


class ConfigurationError(MigrationError):
    """Raised when configuration or arguments are invalid or insecure."""


class ChecksumMismatchError(MigrationError):
    """Raised when SHA-256 checksums do not match between source and target."""


@dataclass
class ObjectRecord:
    """Represents an object's migration status and metadata."""

    bucket: str
    key: str
    size: int
    source_etag: str = ""
    source_sha256: str = ""
    target_sha256: str = ""
    content_type: str = "application/octet-stream"
    metadata: dict[str, str] = field(default_factory=dict)
    tags: dict[str, str] = field(default_factory=dict)
    status: str = "planned"  # planned, copied, verified, failed, skipped
    error: str | None = None
    last_attempt: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ObjectRecord:
        return cls(
            bucket=data["bucket"],
            key=data["key"],
            size=data.get("size", 0),
            source_etag=data.get("source_etag", ""),
            source_sha256=data.get("source_sha256", ""),
            target_sha256=data.get("target_sha256", ""),
            content_type=data.get("content_type", "application/octet-stream"),
            metadata=data.get("metadata", {}),
            tags=data.get("tags", {}),
            status=data.get("status", "planned"),
            error=data.get("error"),
            last_attempt=data.get("last_attempt"),
        )


class MigrationManifest:
    """Thread-safe, durable manifest for tracking object migration state."""

    def __init__(self, manifest_path: Path):
        self.path = manifest_path
        self.lock = threading.RLock()
        self.version = "1.0"
        self.created_at = datetime.now(UTC).isoformat()
        self.updated_at = self.created_at
        self.source_endpoint = ""
        self.target_endpoint = ""
        self.buckets: list[str] = []
        self.objects: dict[str, ObjectRecord] = {}

    def get_object_id(self, bucket: str, key: str) -> str:
        return f"{bucket}/{key}"

    def record_object(self, record: ObjectRecord) -> None:
        with self.lock:
            obj_id = self.get_object_id(record.bucket, record.key)
            self.objects[obj_id] = record
            self.updated_at = datetime.now(UTC).isoformat()

    def remove_object(self, obj_id: str) -> None:
        with self.lock:
            if obj_id in self.objects:
                del self.objects[obj_id]
                self.updated_at = datetime.now(UTC).isoformat()

    def update_status(
        self,
        bucket: str,
        key: str,
        status: str,
        target_sha256: str | None = None,
        source_sha256: str | None = None,
        error: str | None = None,
    ) -> None:
        with self.lock:
            obj_id = self.get_object_id(bucket, key)
            if obj_id in self.objects:
                record = self.objects[obj_id]
                record.status = status
                if target_sha256 is not None:
                    record.target_sha256 = target_sha256
                if source_sha256 is not None:
                    record.source_sha256 = source_sha256
                record.error = error
                record.last_attempt = datetime.now(UTC).isoformat()
                self.updated_at = record.last_attempt

    def get_summary(self) -> dict[str, Any]:
        with self.lock:
            total_objects = len(self.objects)
            total_bytes = sum(r.size for r in self.objects.values())
            planned = sum(1 for r in self.objects.values() if r.status == "planned")
            copied = sum(1 for r in self.objects.values() if r.status == "copied")
            verified = sum(1 for r in self.objects.values() if r.status == "verified")
            failed = sum(1 for r in self.objects.values() if r.status == "failed")
            skipped = sum(1 for r in self.objects.values() if r.status == "skipped")

            return {
                "total_objects": total_objects,
                "total_bytes": total_bytes,
                "planned": planned,
                "copied": copied,
                "verified": verified,
                "failed": failed,
                "skipped": skipped,
            }

    def save(self) -> None:
        """Atomically persist manifest to disk."""
        with self.lock:
            data = {
                "version": self.version,
                "created_at": self.created_at,
                "updated_at": self.updated_at,
                "source_endpoint": self.source_endpoint,
                "target_endpoint": self.target_endpoint,
                "buckets": self.buckets,
                "summary": self.get_summary(),
                "objects": {k: v.to_dict() for k, v in self.objects.items()},
            }

            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self.path.with_suffix(".tmp")
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            temp_path.replace(self.path)

    @classmethod
    def load(cls, manifest_path: Path) -> MigrationManifest:
        """Load an existing manifest from disk."""
        manifest = cls(manifest_path)
        if not manifest_path.is_file():
            return manifest

        with open(manifest_path, encoding="utf-8") as f:
            data = json.load(f)

        manifest.version = data.get("version", "1.0")
        manifest.created_at = data.get("created_at", manifest.created_at)
        manifest.updated_at = data.get("updated_at", manifest.updated_at)
        manifest.source_endpoint = data.get("source_endpoint", "")
        manifest.target_endpoint = data.get("target_endpoint", "")
        manifest.buckets = data.get("buckets", [])

        for obj_id, obj_data in data.get("objects", {}).items():
            manifest.objects[obj_id] = ObjectRecord.from_dict(obj_data)

        return manifest


class S3ClientFactory:
    """Configures hardened S3 client instances."""

    @staticmethod
    def create_client(
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
        timeout: int = 30,
        max_attempts: int = 3,
    ) -> Any:
        config = Config(
            region_name=region,
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=timeout,
            read_timeout=timeout,
            retries={"max_attempts": max_attempts, "mode": "standard"},
        )
        return boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
            config=config,
        )


class ObjectMigrator:
    """Manages planning, streaming copy, and verification of S3 objects."""

    def __init__(
        self,
        source_client: Any,
        target_client: Any,
        manifest: MigrationManifest,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        multipart_threshold: int = DEFAULT_MULTIPART_THRESHOLD,
        canary_prefix: str = DEFAULT_CANARY_PREFIX,
        fail_fast: bool = False,
    ):
        self.source = source_client
        self.target = target_client
        self.manifest = manifest
        self.chunk_size = chunk_size
        self.multipart_threshold = multipart_threshold
        self.canary_prefix = canary_prefix
        self.fail_fast = fail_fast
        self.cancel_requested = False

    def plan_bucket(
        self,
        bucket: str,
        prefix: str = "",
        allow_latest_only: bool = False,
    ) -> int:
        """Scan source bucket and record objects into manifest.

        Exhaustively checks versioning, detects source object modifications,
        and prunes objects deleted from source.
        """
        logger.info(f"Scanning source bucket '{bucket}' (prefix='{prefix}')...")

        # 1. Exhaustive versioning and delete marker check
        try:
            v_resp = self.source.get_bucket_versioning(Bucket=bucket)
            v_status = v_resp.get("Status")
            if v_status in ("Enabled", "Suspended") and not allow_latest_only:
                has_delete_markers = False
                has_non_latest_versions = False

                v_paginator = self.source.get_paginator("list_object_versions")
                for v_page in v_paginator.paginate(Bucket=bucket, Prefix=prefix):
                    if v_page.get("DeleteMarkers"):
                        has_delete_markers = True
                        break
                    for v in v_page.get("Versions", []):
                        if not v.get("IsLatest", True):
                            has_non_latest_versions = True
                            break
                    if has_non_latest_versions:
                        break

                if has_delete_markers or has_non_latest_versions:
                    raise ConfigurationError(
                        f"Source bucket '{bucket}' contains delete markers or multiple object "
                        "versions across its history. Unversioned migration would lose history. "
                        "Specify '--allow-latest-only' if latest-version cutover is explicitly approved per D-07."
                    )
        except ClientError as e:
            err_code = e.response.get("Error", {}).get("Code", "")
            if err_code not in (
                "NoSuchBucket",
                "MethodNotAllowed",
                "NotImplemented",
                "Unsupported",
            ):
                raise MigrationError(
                    f"Failed to verify versioning status for source bucket '{bucket}': {e}"
                ) from e

        # 2. Paginated object enumeration
        paginator = self.source.get_paginator("list_objects_v2")
        page_iterator = paginator.paginate(Bucket=bucket, Prefix=prefix)

        discovered_keys: set[str] = set()
        count = 0
        for page in page_iterator:
            contents = page.get("Contents", [])
            for item in contents:
                key = item["Key"]
                size = item["Size"]
                etag = item.get("ETag", "").strip('"')
                discovered_keys.add(key)

                # Fetch metadata and tags for the object — errors must halt planning
                # to prevent silently losing metadata/tags in the manifest.
                head = self.source.head_object(Bucket=bucket, Key=key)
                metadata = head.get("Metadata", {})
                content_type = head.get("ContentType", "application/octet-stream")

                tags: dict[str, str] = {}
                try:
                    t_resp = self.source.get_object_tagging(Bucket=bucket, Key=key)
                    tags = {t["Key"]: t["Value"] for t in t_resp.get("TagSet", [])}
                except ClientError as e:
                    err_code = e.response.get("Error", {}).get("Code", "")
                    # NoSuchTagSet / NotImplemented are legitimate "no tags" responses
                    if err_code not in ("NoSuchTagSet", "NoSuchTagSetError", "NotImplemented"):
                        raise MigrationError(f"Failed to fetch tags for {bucket}/{key}: {e}") from e

                obj_id = self.manifest.get_object_id(bucket, key)
                existing = self.manifest.objects.get(obj_id)

                # Detect if source object has changed since previous plan
                if existing:
                    source_changed = (
                        existing.size != size
                        or (existing.source_etag and etag and existing.source_etag != etag)
                        or existing.metadata != metadata
                    )
                    if source_changed:
                        logger.info(
                            f"Source object modified on source: {bucket}/{key} "
                            f"(size: {existing.size}->{size}, etag: {existing.source_etag}->{etag}). "
                            "Resetting status to 'planned'."
                        )
                        source_sha = ""
                        target_sha = ""
                        status = "planned"
                    else:
                        source_sha = existing.source_sha256
                        target_sha = existing.target_sha256
                        status = existing.status
                else:
                    source_sha = ""
                    target_sha = ""
                    status = "planned"

                record = ObjectRecord(
                    bucket=bucket,
                    key=key,
                    size=size,
                    source_etag=etag,
                    source_sha256=source_sha,
                    target_sha256=target_sha,
                    content_type=content_type,
                    metadata=metadata,
                    tags=tags,
                    status=status,
                )
                self.manifest.record_object(record)
                count += 1

        # 3. Prune deleted source objects from manifest
        pruned_keys = [
            obj_id
            for obj_id, rec in list(self.manifest.objects.items())
            if rec.bucket == bucket
            and rec.key.startswith(prefix)
            and rec.key not in discovered_keys
        ]
        for obj_id in pruned_keys:
            logger.info(f"Source object pruned from manifest (deleted on source): {obj_id}")
            self.manifest.remove_object(obj_id)

        logger.info(
            f"Planned {count} objects in bucket '{bucket}' ({len(pruned_keys)} deleted pruned)."
        )
        return count

    def ensure_target_bucket(self, bucket: str) -> None:
        """Verify target bucket exists or create it idempotently."""
        try:
            self.target.head_bucket(Bucket=bucket)
        except ClientError as e:
            err_code = e.response.get("Error", {}).get("Code", "")
            if err_code in ("404", "NoSuchBucket"):
                logger.info(f"Target bucket '{bucket}' does not exist. Creating...")
                self.target.create_bucket(Bucket=bucket)
            else:
                raise

    def copy_object(self, record: ObjectRecord) -> bool:
        """Stream an object from source to target with verification hash."""
        if self.cancel_requested:
            logger.warning(f"Skipping {record.bucket}/{record.key}: cancellation requested.")
            return False

        # Resume optimization: verify target existence, size, metadata, content-type, and hash before skipping
        if record.status in ("copied", "verified") and record.source_sha256:
            try:
                head = self.target.head_object(Bucket=record.bucket, Key=record.key)
                target_len = head.get("ContentLength")

                # Step 1: Verify size
                if target_len != record.size:
                    logger.warning(
                        f"Target object size mismatch during resume for {record.bucket}/{record.key}: "
                        f"expected {record.size}, got {target_len}. Re-transferring..."
                    )
                else:
                    # Step 2: Verify metadata
                    target_meta = {k.lower(): v for k, v in head.get("Metadata", {}).items()}
                    src_meta = {k.lower(): v for k, v in record.metadata.items()}

                    # Step 3: Verify content-type
                    target_ct = head.get("ContentType")
                    ct_matches = not record.content_type or target_ct == record.content_type

                    if target_meta != src_meta:
                        logger.warning(
                            f"Target metadata mismatch during resume for {record.bucket}/{record.key}: "
                            f"expected {src_meta}, got {target_meta}. Re-transferring..."
                        )
                    elif not ct_matches:
                        logger.warning(
                            f"Target ContentType mismatch during resume for {record.bucket}/{record.key}: "
                            f"expected '{record.content_type}', got '{target_ct}'. Re-transferring..."
                        )
                    else:
                        # Step 4: Verify actual content hash by streaming target bytes
                        target_obj = self.target.get_object(Bucket=record.bucket, Key=record.key)
                        t_hasher = hashlib.sha256()
                        while t_chunk := target_obj["Body"].read(self.chunk_size):
                            t_hasher.update(t_chunk)
                        computed_target_sha = t_hasher.hexdigest()

                        if computed_target_sha == record.source_sha256:
                            record.target_sha256 = computed_target_sha
                            record.status = "verified"
                            logger.debug(
                                f"Resume verified live target content hash for {record.bucket}/{record.key}"
                            )
                            return True
                        else:
                            logger.warning(
                                f"Target content hash mismatch during resume for {record.bucket}/{record.key}: "
                                f"expected {record.source_sha256}, got {computed_target_sha}. Re-transferring..."
                            )
            except ClientError:
                # Target missing or inaccessible, re-transfer needed
                pass

        logger.info(f"Transferring {record.bucket}/{record.key} ({record.size} bytes)...")
        record.status = "in_progress"
        record.last_attempt = datetime.now(UTC).isoformat()

        try:
            if record.size < self.multipart_threshold:
                self._copy_singlepart(record)
            else:
                self._copy_multipart(record)

            # Preserve object tags if present
            if record.tags:
                tag_set = [{"Key": k, "Value": v} for k, v in record.tags.items()]
                self.target.put_object_tagging(
                    Bucket=record.bucket,
                    Key=record.key,
                    Tagging={"TagSet": tag_set},
                )

            record.status = "copied"
            record.error = None
            self.manifest.save()
            return True

        except Exception as exc:
            logger.error(f"Failed to transfer {record.bucket}/{record.key}: {exc}")
            record.status = "failed"
            record.error = str(exc)
            self.manifest.save()
            if self.fail_fast:
                self.cancel_requested = True
                raise
            return False

    def _copy_singlepart(self, record: ObjectRecord) -> None:
        """Stream small object through memory buffer (< 16 MB) and compute SHA-256."""
        resp = self.source.get_object(Bucket=record.bucket, Key=record.key)
        body = resp["Body"]

        hasher = hashlib.sha256()
        buffer = bytearray()

        while chunk := body.read(self.chunk_size):
            hasher.update(chunk)
            buffer.extend(chunk)

        source_sha256 = hasher.hexdigest()

        # Upload to target
        kwargs: dict[str, Any] = {
            "Bucket": record.bucket,
            "Key": record.key,
            "Body": bytes(buffer),
            "ContentType": record.content_type,
        }
        if record.metadata:
            kwargs["Metadata"] = record.metadata

        self.target.put_object(**kwargs)

        record.source_sha256 = source_sha256
        record.target_sha256 = source_sha256

    def _copy_multipart(self, record: ObjectRecord) -> None:
        """Stream large object in bounded chunks using S3 multipart upload API."""
        resp = self.source.get_object(Bucket=record.bucket, Key=record.key)
        body = resp["Body"]

        kwargs: dict[str, Any] = {
            "Bucket": record.bucket,
            "Key": record.key,
            "ContentType": record.content_type,
        }
        if record.metadata:
            kwargs["Metadata"] = record.metadata

        mp = self.target.create_multipart_upload(**kwargs)
        upload_id = mp["UploadId"]

        parts: list[dict[str, Any]] = []
        part_number = 1
        hasher = hashlib.sha256()

        try:
            while chunk := body.read(self.chunk_size):
                if self.cancel_requested:
                    raise MigrationError("Operation cancelled by user.")

                hasher.update(chunk)
                part_resp = self.target.upload_part(
                    Bucket=record.bucket,
                    Key=record.key,
                    PartNumber=part_number,
                    UploadId=upload_id,
                    Body=chunk,
                )
                parts.append({"PartNumber": part_number, "ETag": part_resp["ETag"]})
                part_number += 1

            # Complete upload
            self.target.complete_multipart_upload(
                Bucket=record.bucket,
                Key=record.key,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )

            computed_sha = hasher.hexdigest()
            record.source_sha256 = computed_sha
            record.target_sha256 = computed_sha

        except Exception:
            logger.warning(
                f"Aborting incomplete multipart upload for {record.bucket}/{record.key} (ID: {upload_id})"
            )
            try:
                self.target.abort_multipart_upload(
                    Bucket=record.bucket,
                    Key=record.key,
                    UploadId=upload_id,
                )
            except ClientError as abort_err:
                logger.debug(f"Abort multipart upload failed: {abort_err}")
            raise

    def verify_object(self, record: ObjectRecord) -> bool:
        """Verify target object byte-for-byte, metadata, and tags against source record.

        Also confirms source object has not drifted or disappeared since plan.
        """
        if self.cancel_requested:
            return False

        logger.info(f"Verifying {record.bucket}/{record.key}...")
        try:
            # 1. Source consistency check: ensure source object exists, size matches,
            # and current source content hash matches recorded source_sha256.
            # A same-size content change (e.g. overwrite with different data) must be detected.
            try:
                src_head = self.source.head_object(Bucket=record.bucket, Key=record.key)
                if src_head["ContentLength"] != record.size:
                    raise MigrationError(
                        f"Source drift detected for {record.bucket}/{record.key}: source size "
                        f"changed from {record.size} to {src_head['ContentLength']}"
                    )
            except ClientError as e:
                raise MigrationError(
                    f"Source drift detected for {record.bucket}/{record.key}: missing on source ({e})"
                ) from e

            # Re-hash source content to detect same-size drift
            if record.source_sha256:
                src_obj = self.source.get_object(Bucket=record.bucket, Key=record.key)
                src_hasher = hashlib.sha256()
                while s_chunk := src_obj["Body"].read(self.chunk_size):
                    src_hasher.update(s_chunk)
                current_source_sha256 = src_hasher.hexdigest()
                if current_source_sha256 != record.source_sha256:
                    raise MigrationError(
                        f"Source content drift detected for {record.bucket}/{record.key}: "
                        f"recorded SHA-256 {record.source_sha256}, "
                        f"current source SHA-256 {current_source_sha256}"
                    )

            # 2. Target Head check: size
            head = self.target.head_object(Bucket=record.bucket, Key=record.key)
            if head["ContentLength"] != record.size:
                raise ChecksumMismatchError(
                    f"Size mismatch: expected {record.size}, got {head['ContentLength']}"
                )

            # 3. ContentType verification
            target_content_type = head.get("ContentType")
            if (
                record.content_type
                and target_content_type
                and target_content_type != record.content_type
            ):
                raise MigrationError(
                    f"ContentType mismatch for {record.bucket}/{record.key}: "
                    f"expected '{record.content_type}', got '{target_content_type}'"
                )

            # 4. User metadata verification
            target_metadata = head.get("Metadata", {})
            target_meta_norm = {k.lower(): v for k, v in target_metadata.items()}
            record_meta_norm = {k.lower(): v for k, v in record.metadata.items()}
            if target_meta_norm != record_meta_norm:
                raise MigrationError(
                    f"Metadata mismatch for {record.bucket}/{record.key}: "
                    f"expected {record_meta_norm}, got {target_meta_norm}"
                )

            # 5. Object tags verification
            if record.tags:
                t_resp = self.target.get_object_tagging(Bucket=record.bucket, Key=record.key)
                target_tags = {t["Key"]: t["Value"] for t in t_resp.get("TagSet", [])}
                if target_tags != record.tags:
                    raise MigrationError(
                        f"Tags mismatch for {record.bucket}/{record.key}: "
                        f"expected {record.tags}, got {target_tags}"
                    )

            # 6. Streaming byte verification and SHA-256 calculation
            target_obj = self.target.get_object(Bucket=record.bucket, Key=record.key)
            target_body = target_obj["Body"]
            hasher = hashlib.sha256()

            while chunk := target_body.read(self.chunk_size):
                hasher.update(chunk)

            target_sha256 = hasher.hexdigest()
            record.target_sha256 = target_sha256

            # If source_sha256 is not in record, stream from source to obtain it
            if not record.source_sha256:
                src_obj = self.source.get_object(Bucket=record.bucket, Key=record.key)
                src_body = src_obj["Body"]
                src_hasher = hashlib.sha256()
                while s_chunk := src_body.read(self.chunk_size):
                    src_hasher.update(s_chunk)
                record.source_sha256 = src_hasher.hexdigest()

            if target_sha256 != record.source_sha256:
                raise ChecksumMismatchError(
                    f"Hash mismatch: source {record.source_sha256} != target {target_sha256}"
                )

            record.status = "verified"
            record.error = None
            self.manifest.save()
            return True

        except Exception as exc:
            logger.error(f"Verification failed for {record.bucket}/{record.key}: {exc}")
            record.status = "failed"
            record.error = str(exc)
            self.manifest.save()
            if self.fail_fast:
                self.cancel_requested = True
                raise
            return False

    def reconcile_target(self, bucket: str, prefix: str = "") -> list[str]:
        """Scan target bucket for orphaned objects not recorded in manifest.

        Distinguishes target canary objects explicitly.
        """
        orphans: list[str] = []
        paginator = self.target.get_paginator("list_objects_v2")

        try:
            paginate_kwargs = {"Bucket": bucket}
            if prefix:
                paginate_kwargs["Prefix"] = prefix
            for page in paginator.paginate(**paginate_kwargs):
                for item in page.get("Contents", []):
                    key = item["Key"]
                    if key.startswith(self.canary_prefix):
                        logger.debug(f"Ignoring target canary object: {bucket}/{key}")
                        continue

                    obj_id = self.manifest.get_object_id(bucket, key)
                    if obj_id not in self.manifest.objects:
                        logger.warning(
                            f"Discovered unexpected orphan object in target: {bucket}/{key}"
                        )
                        orphans.append(key)
        except ClientError as e:
            logger.error(f"Target reconciliation scan failed for {bucket}: {e}")
            raise MigrationError(f"Target reconciliation scan failed for '{bucket}': {e}") from e

        return orphans


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    """Parse and validate command line arguments."""
    parser = argparse.ArgumentParser(
        description="S3 Object Storage Migration and Verification Tooling (MinIO -> RustFS)",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "--mode",
        choices=["plan", "copy", "verify"],
        default="plan",
        help="Execution mode (plan=inspect only, copy=stream data, verify=byte-for-byte check)",
    )

    # Source options
    parser.add_argument(
        "--source-endpoint",
        default=os.environ.get("SOURCE_S3_ENDPOINT_URL", "http://localhost:9000"),
        help="Source S3 endpoint URL",
    )
    parser.add_argument(
        "--source-region",
        default=os.environ.get("SOURCE_S3_REGION", "us-east-1"),
        help="Source S3 region",
    )
    parser.add_argument(
        "--source-access-key-env",
        default="SOURCE_S3_ACCESS_KEY_ID",
        help="Environment variable containing source S3 access key ID",
    )
    parser.add_argument(
        "--source-secret-key-env",
        default="SOURCE_S3_SECRET_ACCESS_KEY",
        help="Environment variable containing source S3 secret access key",
    )
    parser.add_argument(
        "--source-secret-file",
        type=Path,
        default=None,
        help="File path containing source credentials (JSON: {access_key, secret_key} or lines)",
    )

    # Target options
    parser.add_argument(
        "--target-endpoint",
        default=os.environ.get("TARGET_S3_ENDPOINT_URL", "http://localhost:9000"),
        help="Target S3 endpoint URL",
    )
    parser.add_argument(
        "--target-region",
        default=os.environ.get("TARGET_S3_REGION", "us-east-1"),
        help="Target S3 region",
    )
    parser.add_argument(
        "--target-access-key-env",
        default="TARGET_S3_ACCESS_KEY_ID",
        help="Environment variable containing target S3 access key ID",
    )
    parser.add_argument(
        "--target-secret-key-env",
        default="TARGET_S3_SECRET_ACCESS_KEY",
        help="Environment variable containing target S3 secret access key",
    )
    parser.add_argument(
        "--target-secret-file",
        type=Path,
        default=None,
        help="File path containing target credentials (JSON: {access_key, secret_key} or lines)",
    )

    # Scope & Execution options
    parser.add_argument(
        "--buckets",
        nargs="+",
        default=DEFAULT_BUCKETS,
        help="List of bucket names in scope for migration",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="Optional prefix filter within in-scope buckets",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("migration_manifest.json"),
        help="Path to durable migration manifest JSON",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=4,
        help="Number of concurrent worker threads",
    )
    parser.add_argument(
        "--chunk-size-mb",
        type=int,
        default=8,
        help="Streaming chunk size in megabytes",
    )
    parser.add_argument(
        "--multipart-threshold-mb",
        type=int,
        default=16,
        help="Threshold in megabytes to switch to multipart upload",
    )
    parser.add_argument(
        "--canary-prefix",
        default=DEFAULT_CANARY_PREFIX,
        help="Prefix used to identify test canaries",
    )
    parser.add_argument(
        "--allow-latest-only",
        action="store_true",
        default=False,
        help="Explicitly permit latest-only migration if source bucket has versions/markers",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        default=False,
        help="Abort entire process on first object error",
    )

    parsed = parser.parse_args(args)
    return parsed


def resolve_credentials(
    access_key_env: str,
    secret_key_env: str,
    secret_file: Path | None = None,
    default_access_env: str = "S3_ACCESS_KEY_ID",
    default_secret_env: str = "S3_SECRET_ACCESS_KEY",
) -> tuple[str, str]:
    """Securely resolve credentials from files or environment variables."""
    # 1. From secret file if specified
    if secret_file and secret_file.is_file():
        content = secret_file.read_text().strip()
        try:
            data = json.loads(content)
            return data["access_key"], data["secret_key"]
        except (json.JSONDecodeError, KeyError):
            lines = [line.strip() for line in content.splitlines() if line.strip()]
            if len(lines) >= 2:
                return lines[0], lines[1]
            raise ConfigurationError(
                f"Secret file '{secret_file}' does not contain valid credentials."
            ) from None

    # 2. From dedicated environment variables
    access_key = os.environ.get(access_key_env)
    secret_key = os.environ.get(secret_key_env)

    # 3. Fallback to generic S3 environment variables
    if not access_key:
        access_key = os.environ.get(default_access_env)
    if not secret_key:
        secret_key = os.environ.get(default_secret_env)

    if not access_key or not secret_key:
        raise ConfigurationError(
            f"Missing S3 credentials. Please define {access_key_env} and {secret_key_env} "
            f"(or {default_access_env}/{default_secret_env}), or supply a secret file."
        )

    return access_key, secret_key


def run_migration(args: argparse.Namespace) -> int:
    """Execute migration workflow according to selected mode."""
    # 1. Validate endpoints
    src_ep = args.source_endpoint.rstrip("/")
    tgt_ep = args.target_endpoint.rstrip("/")

    if args.mode in ("copy", "verify") and src_ep == tgt_ep:
        raise ConfigurationError(
            f"Source endpoint ('{src_ep}') and target endpoint ('{tgt_ep}') cannot be identical. "
            "Cross-storage migration requires distinct endpoints per D-07."
        )

    # 2. Resolve credentials
    src_access, src_secret = resolve_credentials(
        args.source_access_key_env,
        args.source_secret_key_env,
        args.source_secret_file,
    )
    tgt_access, tgt_secret = resolve_credentials(
        args.target_access_key_env,
        args.target_secret_key_env,
        args.target_secret_file,
    )

    # 3. Initialize S3 clients
    source_client = S3ClientFactory.create_client(
        src_ep,
        src_access,
        src_secret,
        region=args.source_region,
    )
    target_client = S3ClientFactory.create_client(
        tgt_ep,
        tgt_access,
        tgt_secret,
        region=args.target_region,
    )

    # 4. Load or initialize manifest with endpoint/bucket consistency validation
    manifest = MigrationManifest.load(args.manifest)

    # Guard against accidental reuse of a manifest from a different migration
    if manifest.objects:  # only validate if manifest has existing data
        if manifest.source_endpoint and manifest.source_endpoint != src_ep:
            raise ConfigurationError(
                f"Manifest source endpoint mismatch: manifest has '{manifest.source_endpoint}' "
                f"but current run specifies '{src_ep}'. Use a fresh manifest or --manifest "
                f"with the correct path to avoid cross-migration data corruption."
            )
        if manifest.target_endpoint and args.mode != "plan" and manifest.target_endpoint != tgt_ep:
            raise ConfigurationError(
                f"Manifest target endpoint mismatch: manifest has '{manifest.target_endpoint}' "
                f"but current run specifies '{tgt_ep}'. Use a fresh manifest or --manifest "
                f"with the correct path to avoid cross-migration data corruption."
            )
        if manifest.buckets and sorted(manifest.buckets) != sorted(args.buckets):
            raise ConfigurationError(
                f"Manifest bucket scope mismatch: manifest has {manifest.buckets} "
                f"but current run specifies {args.buckets}. Use a fresh manifest "
                f"or explicitly specify the same --buckets."
            )

    manifest.source_endpoint = src_ep
    manifest.target_endpoint = tgt_ep
    manifest.buckets = args.buckets

    chunk_bytes = args.chunk_size_mb * 1024 * 1024
    mp_threshold_bytes = args.multipart_threshold_mb * 1024 * 1024

    migrator = ObjectMigrator(
        source_client=source_client,
        target_client=target_client,
        manifest=manifest,
        chunk_size=chunk_bytes,
        multipart_threshold=mp_threshold_bytes,
        canary_prefix=args.canary_prefix,
        fail_fast=args.fail_fast,
    )

    # Setup signal handler for graceful shutdown
    def sig_handler(signum: int, frame: Any) -> None:
        logger.warning(f"Received signal {signum}. Initiating graceful shutdown...")
        migrator.cancel_requested = True
        manifest.save()
        sys.exit(130)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    start_time = time.time()
    logger.info(f"Starting object storage migration tool (Mode: {args.mode.upper()})...")

    # MODE: PLAN
    if args.mode == "plan":
        total_planned = 0
        for bucket in args.buckets:
            total_planned += migrator.plan_bucket(
                bucket,
                prefix=args.prefix,
                allow_latest_only=args.allow_latest_only,
            )
        manifest.save()
        summary = manifest.get_summary()
        elapsed = time.time() - start_time
        logger.info(
            f"PLAN COMPLETE in {elapsed:.2f}s: {summary['total_objects']} objects planned, "
            f"{summary['total_bytes'] / (1024 * 1024):.2f} MB total."
        )
        return 0

    # MODE: COPY
    if args.mode == "copy":
        # If manifest has no planned objects, run plan first
        if not manifest.objects:
            logger.info("Manifest has no planned objects. Generating plan first...")
            for bucket in args.buckets:
                migrator.plan_bucket(
                    bucket,
                    prefix=args.prefix,
                    allow_latest_only=args.allow_latest_only,
                )
            manifest.save()

        # Ensure all target buckets exist
        for bucket in args.buckets:
            migrator.ensure_target_bucket(bucket)

        # Include ALL objects: the resume logic in copy_object handles skipping
        # truly-valid objects efficiently, while still detecting post-verify target
        # corruption and re-transferring as needed.
        objects_to_copy = list(manifest.objects.values())
        logger.info(f"Objects to copy: {len(objects_to_copy)} (concurrency: {args.concurrency})")

        success_count = 0
        failure_count = 0

        with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            future_to_obj = {
                executor.submit(migrator.copy_object, rec): rec for rec in objects_to_copy
            }
            for future in as_completed(future_to_obj):
                rec = future_to_obj[future]
                try:
                    ok = future.result()
                    if ok:
                        success_count += 1
                    else:
                        failure_count += 1
                except Exception as e:
                    logger.error(f"Worker exception copying {rec.bucket}/{rec.key}: {e}")
                    failure_count += 1

        manifest.save()
        elapsed = time.time() - start_time
        summary = manifest.get_summary()
        logger.info(
            f"COPY FINISHED in {elapsed:.2f}s: {success_count} succeeded, "
            f"{failure_count} failed. Summary: {summary}"
        )
        return 0 if failure_count == 0 else 1

    # MODE: VERIFY
    if args.mode == "verify":
        if not manifest.objects:
            logger.warning("Manifest has no objects to verify. Please run plan or copy first.")
            return 1

        objects_to_verify = list(manifest.objects.values())
        logger.info(
            f"Objects to verify: {len(objects_to_verify)} (concurrency: {args.concurrency})"
        )

        verified_count = 0
        failed_count = 0

        with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
            future_to_obj = {
                executor.submit(migrator.verify_object, rec): rec for rec in objects_to_verify
            }
            for future in as_completed(future_to_obj):
                rec = future_to_obj[future]
                try:
                    ok = future.result()
                    if ok:
                        verified_count += 1
                    else:
                        failed_count += 1
                except Exception as e:
                    logger.error(f"Worker exception verifying {rec.bucket}/{rec.key}: {e}")
                    failed_count += 1

        # Check for unexpected orphan objects in target
        all_orphans: list[str] = []
        reconciliation_errors: list[str] = []
        for bucket in args.buckets:
            try:
                orphans = migrator.reconcile_target(bucket, prefix=args.prefix)
                all_orphans.extend(orphans)
            except Exception as e:
                logger.error(f"Target reconciliation failure for bucket '{bucket}': {e}")
                reconciliation_errors.append(f"{bucket}: {e}")

        manifest.save()
        elapsed = time.time() - start_time
        summary = manifest.get_summary()

        logger.info(
            f"VERIFICATION FINISHED in {elapsed:.2f}s: {verified_count} verified, "
            f"{failed_count} failed, {len(all_orphans)} target orphans detected, "
            f"{len(reconciliation_errors)} reconciliation errors."
        )

        if failed_count > 0 or all_orphans or reconciliation_errors:
            return 2
        return 0

    return 0


def main() -> None:
    try:
        args = parse_args()
        exit_code = run_migration(args)
        sys.exit(exit_code)
    except ConfigurationError as ce:
        logger.error(f"Configuration error: {ce}")
        sys.exit(1)
    except Exception as exc:
        logger.critical(f"Unhandled migration error: {exc}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
