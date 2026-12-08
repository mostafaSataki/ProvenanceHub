#!/usr/bin/env python3
"""Disaster Recovery (DR) restore CLI for ProvenanceHub Platform.

Verifies cryptographic SHA-256 integrity and restores PostgreSQL database
and S3 / RustFS object storage from a backup snapshot.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from services.platform_api.src.core.db import get_sessionmaker
from services.platform_api.src.services.backup_service import BackupService
from services.platform_api.src.services.storage_service import StorageService


async def run_restore(
    backup_dir: Path,
    dry_run: bool,
) -> dict:
    """Execute backup verification and restoration."""
    if not backup_dir.is_dir():
        raise FileNotFoundError(f"Backup directory not found: {backup_dir}")

    session_factory = get_sessionmaker()

    try:
        storage_service = StorageService()
    except Exception:
        storage_service = None

    async with session_factory() as session:
        backup_service = BackupService(
            session=session,
            storage_service=storage_service,
            backup_root=backup_dir.parent,
        )

        return await backup_service.restore_backup(
            backup_dir=backup_dir,
            dry_run=dry_run,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="ProvenanceHub Disaster Recovery Restore Utility")
    parser.add_argument(
        "--backup-dir",
        type=Path,
        required=True,
        help="Path to specific backup snapshot directory containing backup_manifest.json",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate integrity and plan restoration without applying mutations",
    )

    args = parser.parse_args()

    try:
        res = asyncio.run(
            run_restore(
                backup_dir=args.backup_dir,
                dry_run=args.dry_run,
            )
        )
        print(json.dumps(res, indent=2))
        return 0
    except Exception as e:
        print(json.dumps({"error": str(e), "status": "failed"}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
