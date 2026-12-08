#!/usr/bin/env python3
"""Automated backup CLI for ProvenanceHub Platform.

Creates consistent snapshots of PostgreSQL database and S3 / RustFS object storage,
computes cryptographic SHA-256 manifests, and applies snapshot retention pruning.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from services.platform_api.src.core.db import get_sessionmaker
from services.platform_api.src.services.backup_service import BackupService
from services.platform_api.src.services.storage_service import StorageService


async def run_backup(
    target_dir: Path,
    components: list[str],
    retention_days: int,
    verify: bool,
) -> dict:
    """Execute backup creation, verification, and retention pruning."""
    session_factory = get_sessionmaker()

    try:
        storage_service = StorageService()
    except Exception:
        storage_service = None

    async with session_factory() as session:
        backup_service = BackupService(
            session=session,
            storage_service=storage_service,
            backup_root=target_dir,
        )

        # 1. Create snapshot
        result = await backup_service.create_backup(
            target_dir=target_dir,
            components=components,
        )

        # 2. Verify snapshot integrity if requested
        if verify:
            backup_path = Path(result["backup_path"])
            verification = backup_service.verify_backup(backup_path)
            result["verification"] = verification
            if not verification["is_valid"]:
                raise RuntimeError(
                    f"Backup verification failed: {verification.get('corrupted_files')}"
                )

        # 3. Prune old snapshots
        pruned = backup_service.prune_backups(retention_days=retention_days)
        result["pruned_backups"] = pruned

        return result


def main() -> int:
    parser = argparse.ArgumentParser(description="ProvenanceHub Backup CLI Utility")
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=Path("/backup/provenance-hub"),
        help="Root directory for backup snapshots",
    )
    parser.add_argument(
        "--components",
        nargs="+",
        default=["database", "storage"],
        help="Components to back up (database, storage)",
    )
    parser.add_argument(
        "--retention-days",
        type=int,
        default=30,
        help="Retention period in days before pruning old snapshots",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        default=True,
        help="Verify SHA-256 integrity immediately after creation",
    )

    args = parser.parse_args()

    try:
        res = asyncio.run(
            run_backup(
                target_dir=args.target_dir,
                components=args.components,
                retention_days=args.retention_days,
                verify=args.verify,
            )
        )
        print(json.dumps(res, indent=2))
        return 0
    except Exception as e:
        print(json.dumps({"error": str(e), "status": "failed"}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
