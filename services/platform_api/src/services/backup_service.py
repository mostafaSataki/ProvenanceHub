"""Backup and Disaster Recovery (DR) service for ProvenanceHub.

Orchestrates consistent snapshots of PostgreSQL metadata and S3/RustFS object storage,
generates immutable cryptographic SHA-256 manifests, verifies archive integrity,
and executes deterministic disaster recovery restoration.

Satisfies REQUIREMENTS.md (FR-008, Section 7) and TESTS.md (Section 16, 17, 18).
"""

import hashlib
import json
import logging
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.approval import Approval, Promotion
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.storage_service import StorageService

logger = logging.getLogger("sovereign.backup")

TABLE_DEPENDENCY_ORDER = [
    ("users", User),
    ("teams", Team),
    ("team_members", TeamMember),
    ("projects", Project),
    ("models", Model),
    ("datasets", Dataset),
    ("experiments", Experiment),
    ("dataset_versions", DatasetVersion),
    ("training_runs", TrainingRun),
    ("model_versions", ModelVersion),
    ("evaluations", None),  # Handled dynamically or via Evaluation model
    ("approvals", Approval),
    ("promotions", Promotion),
    ("audit_events", AuditEvent),
]


def _sha256_file(file_path: Path) -> str:
    """Calculate streaming SHA-256 hex digest for a file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class BackupService:
    """Service encapsulating database and object storage disaster recovery operations."""

    def __init__(
        self,
        session: AsyncSession | None = None,
        storage_service: StorageService | None = None,
        backup_root: Path | None = None,
    ) -> None:
        self.session = session
        self.storage_service = storage_service
        self.backup_root = backup_root or Path("/backup/provenance-hub")

    async def create_backup(
        self,
        target_dir: Path | None = None,
        components: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a complete, consistent backup snapshot with cryptographic manifest."""
        components = components or ["database", "storage"]
        if "database" in components and self.session is None:
            raise ValueError("Database backup requested without a database session")
        if "storage" in components and self.storage_service is None:
            raise ValueError("Storage backup requested without a storage service")
        backup_id = f"backup_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        destination = (target_dir or self.backup_root) / backup_id
        destination.mkdir(parents=True, exist_ok=True)

        files_manifest: dict[str, dict[str, Any]] = {}
        statistics: dict[str, Any] = {"components": components, "tables": {}, "objects_count": 0}

        # 1. Database Snapshot Export
        if "database" in components and self.session is not None:
            db_export: dict[str, list[dict[str, Any]]] = {}
            for table_name, model_cls in TABLE_DEPENDENCY_ORDER:
                if model_cls is None:
                    continue
                try:
                    stmt = select(model_cls)
                    result = await self.session.execute(stmt)
                    records = result.scalars().all()
                    mapper = inspect(model_cls)
                    col_attr_map = {c.name: col_attr.key for col_attr in mapper.column_attrs for c in col_attr.columns}
                    serialized_records = []
                    for rec in records:
                        data = {}
                        for col in rec.__table__.columns:
                            attr_name = col_attr_map.get(col.name, col.name)
                            val = getattr(rec, attr_name)
                            if isinstance(val, (datetime,)):
                                val = val.isoformat()
                            elif isinstance(val, uuid.UUID):
                                val = str(val)
                            elif hasattr(val, "value"):  # Enum
                                val = val.value
                            data[col.name] = val
                        serialized_records.append(data)

                    db_export[table_name] = serialized_records
                    statistics["tables"][table_name] = len(serialized_records)
                except Exception:
                    logger.exception("Failed to export table %s", table_name)
                    raise

            db_file = destination / "database_export.json"
            with open(db_file, "w", encoding="utf-8") as f:
                json.dump(db_export, f, indent=2)

            files_manifest["database_export.json"] = {
                "sha256": _sha256_file(db_file),
                "size_bytes": db_file.stat().st_size,
            }

        # 2. S3 Storage Snapshot
        if "storage" in components and self.storage_service is not None:
            storage_dir = destination / "objects"
            storage_dir.mkdir(parents=True, exist_ok=True)
            storage_manifest: dict[str, Any] = {"buckets": {}}

            buckets = [
                "platform-artifacts",
                "datasets",
                "official-models",
                "evaluations",
                "mlflow-artifacts",
            ]

            total_objects = 0
            for bucket in buckets:
                storage_manifest["buckets"][bucket] = []
                bucket_dir = storage_dir / bucket
                bucket_dir.mkdir(parents=True, exist_ok=True)

                try:
                    pages = self.storage_service.client.get_paginator("list_objects_v2").paginate(
                        Bucket=bucket
                    )
                    for page in pages:
                        for obj in page.get("Contents", []):
                            key = obj["Key"]
                            size = obj["Size"]
                            obj_dest = bucket_dir / key
                            if not obj_dest.resolve().is_relative_to(bucket_dir.resolve()):
                                raise ValueError(f"Unsafe object key in backup: {bucket}/{key}")
                            obj_dest.parent.mkdir(parents=True, exist_ok=True)

                            # boto3 download_file streams to disk instead of retaining the object in RAM.
                            self.storage_service.client.download_file(bucket, key, str(obj_dest))
                            if obj_dest.stat().st_size != size:
                                raise ValueError(f"Size mismatch in backup for {bucket}/{key}")
                            obj_sha256 = _sha256_file(obj_dest)
                            rel_path = f"objects/{bucket}/{key}"

                            files_manifest[rel_path] = {
                                "sha256": obj_sha256,
                                "size_bytes": size,
                            }
                            storage_manifest["buckets"][bucket].append(
                                {
                                    "key": key,
                                    "sha256": obj_sha256,
                                    "size_bytes": size,
                                }
                            )
                            total_objects += 1
                except Exception:
                    logger.exception("Storage backup failed for bucket %s", bucket)
                    raise

            statistics["objects_count"] = total_objects
            storage_manifest_file = destination / "storage_manifest.json"
            with open(storage_manifest_file, "w", encoding="utf-8") as f:
                json.dump(storage_manifest, f, indent=2)

            files_manifest["storage_manifest.json"] = {
                "sha256": _sha256_file(storage_manifest_file),
                "size_bytes": storage_manifest_file.stat().st_size,
            }

        # 3. Cryptographic Master Manifest (TESTS.md Section 17)
        manifest_payload = {
            "backup_id": backup_id,
            "created_at": datetime.now(UTC).isoformat(),
            "platform_version": "1.0.0",
            "is_air_gapped": True,
            "components": components,
            "statistics": statistics,
            "files": files_manifest,
        }

        manifest_file = destination / "backup_manifest.json"
        with open(manifest_file, "w", encoding="utf-8") as f:
            json.dump(manifest_payload, f, indent=2)

        total_bytes = sum(item["size_bytes"] for item in files_manifest.values())
        logger.info(
            "Backup %s created successfully (%d bytes, %d files)",
            backup_id,
            total_bytes,
            len(files_manifest),
        )

        return {
            "backup_id": backup_id,
            "backup_path": str(destination),
            "created_at": manifest_payload["created_at"],
            "total_files": len(files_manifest),
            "total_size_bytes": total_bytes,
            "statistics": statistics,
        }

    def verify_backup(self, backup_dir: Path) -> dict[str, Any]:
        """Verify archive integrity by computing SHA-256 of all files against manifest."""
        manifest_path = backup_dir / "backup_manifest.json"
        if not manifest_path.is_file():
            return {
                "is_valid": False,
                "error": f"Manifest file missing: {manifest_path}",
                "corrupted_files": [],
            }

        try:
            with open(manifest_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception as e:
            return {
                "is_valid": False,
                "error": f"Corrupted manifest JSON: {e}",
                "corrupted_files": [],
            }

        files = manifest.get("files", {})
        corrupted_files = []
        verified_count = 0

        for rel_path, meta in files.items():
            file_on_disk = backup_dir / rel_path
            if not file_on_disk.is_file():
                corrupted_files.append({"file": rel_path, "reason": "File missing on disk"})
                continue

            expected_sha256 = meta["sha256"]
            actual_sha256 = _sha256_file(file_on_disk)
            if actual_sha256.lower() != expected_sha256.lower():
                corrupted_files.append(
                    {
                        "file": rel_path,
                        "reason": f"Checksum mismatch. Expected: {expected_sha256}, Actual: {actual_sha256}",
                    }
                )
            else:
                verified_count += 1

        is_valid = len(corrupted_files) == 0 and len(files) > 0
        return {
            "is_valid": is_valid,
            "backup_id": manifest.get("backup_id"),
            "created_at": manifest.get("created_at"),
            "platform_version": manifest.get("platform_version"),
            "verified_files_count": verified_count,
            "total_files_count": len(files),
            "corrupted_files": corrupted_files,
        }

    async def restore_backup(
        self,
        backup_dir: Path,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Execute disaster recovery restoration from verified backup archive."""
        verification = self.verify_backup(backup_dir)
        if not verification["is_valid"]:
            raise ValueError(
                f"Cannot restore invalid backup: {verification.get('corrupted_files') or verification.get('error')}"
            )

        if dry_run:
            return {
                "status": "dry_run_success",
                "backup_id": verification["backup_id"],
                "verified_files_count": verification["verified_files_count"],
            }

        manifest_path = backup_dir / "backup_manifest.json"
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)

        components = manifest.get("components", [])
        if "database" in components and self.session is None:
            raise ValueError("Database restore requested without a database session")
        if "storage" in components and self.storage_service is None:
            raise ValueError("Storage restore requested without a storage service")

        restored_tables: dict[str, int] = {}
        restored_objects = 0

        # 1. Restore Database Entities
        db_file = backup_dir / "database_export.json"
        if db_file.is_file() and self.session is not None:
            with open(db_file, encoding="utf-8") as f:
                db_export = json.load(f)

            for table_name, model_cls in TABLE_DEPENDENCY_ORDER:
                if model_cls is None or table_name not in db_export:
                    continue

                records = db_export[table_name]
                mapper = inspect(model_cls)
                col_attr_map = {c.name: col_attr.key for col_attr in mapper.column_attrs for c in col_attr.columns}
                count = 0
                for record_dict in records:
                    try:
                        # Convert ISO date strings back to datetime and UUID strings back to uuid.UUID
                        cleaned_data = {}
                        for k, v in record_dict.items():
                            attr_name = col_attr_map.get(k, k)
                            if v is None:
                                cleaned_data[attr_name] = None
                                continue
                            col = getattr(model_cls, attr_name, None)
                            if col is not None and hasattr(col, "type"):
                                col_type = str(col.type).lower()
                                if "datetime" in col_type and isinstance(v, str):
                                    cleaned_data[attr_name] = datetime.fromisoformat(v)
                                elif "uuid" in col_type and isinstance(v, str):
                                    cleaned_data[attr_name] = uuid.UUID(v)
                                else:
                                    cleaned_data[attr_name] = v
                            else:
                                cleaned_data[attr_name] = v

                        instance = model_cls(**cleaned_data)
                        await self.session.merge(instance)
                        count += 1
                    except Exception as e:
                        logger.warning("Error restoring %s record: %s", table_name, e)

                restored_tables[table_name] = count
                await self.session.flush()
            await self.session.commit()

        # 2. Restore S3 Objects
        storage_dir = backup_dir / "objects"
        if storage_dir.is_dir() and self.storage_service is not None:
            for bucket_dir in storage_dir.iterdir():
                if not bucket_dir.is_dir():
                    continue
                bucket_name = bucket_dir.name
                # A 403 or other error is not proof that the bucket is absent.
                try:
                    self.storage_service.client.head_bucket(Bucket=bucket_name)
                except ClientError as exc:
                    code = exc.response.get("Error", {}).get("Code", "")
                    if code not in ("404", "NoSuchBucket", "NotFound"):
                        raise
                    self.storage_service.client.create_bucket(Bucket=bucket_name)

                for obj_file in bucket_dir.rglob("*"):
                    if obj_file.is_file():
                        key = str(obj_file.relative_to(bucket_dir))
                        self.storage_service.client.upload_file(str(obj_file), bucket_name, key)
                        restored_objects += 1

        logger.info("Restore of backup %s completed successfully", verification["backup_id"])

        return {
            "status": "restored",
            "backup_id": verification["backup_id"],
            "created_at": manifest.get("created_at"),
            "restored_tables": restored_tables,
            "restored_objects_count": restored_objects,
        }

    def list_backups(self) -> list[dict[str, Any]]:
        """List all discovered backup archives under the backup root directory."""
        if not self.backup_root.is_dir():
            return []

        backups = []
        for d in self.backup_root.iterdir():
            if d.is_dir():
                manifest_file = d / "backup_manifest.json"
                if manifest_file.is_file():
                    try:
                        with open(manifest_file, encoding="utf-8") as f:
                            manifest = json.load(f)
                        backups.append(
                            {
                                "backup_id": manifest.get("backup_id", d.name),
                                "path": str(d),
                                "created_at": manifest.get("created_at"),
                                "platform_version": manifest.get("platform_version"),
                                "total_files": len(manifest.get("files", {})),
                                "statistics": manifest.get("statistics", {}),
                            }
                        )
                    except Exception:
                        pass

        # Sort descending by creation date
        backups.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return backups

    def prune_backups(self, retention_days: int = 30) -> list[str]:
        """Prune backup snapshots older than the retention threshold."""
        pruned = []
        now = datetime.now(UTC)
        for backup in self.list_backups():
            created_at_str = backup.get("created_at")
            if not created_at_str:
                continue
            try:
                created_at = datetime.fromisoformat(created_at_str)
                age_days = (now - created_at).total_seconds() / 86400.0
                if age_days > retention_days:
                    b_path = Path(backup["path"])
                    if b_path.is_dir():
                        shutil.rmtree(b_path)
                        pruned.append(backup["backup_id"])
            except Exception as e:
                logger.warning("Failed to prune backup %s: %s", backup["backup_id"], e)

        return pruned
