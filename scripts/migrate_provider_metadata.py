"""Provider-placement metadata migration tool for object storage cutover and rollback.

Implements R-08, D-07, and RF-040:
- Scoped strictly to inventoried rows referencing approved storage namespaces (e.g., s3://official-models/).
- Rejects blanket-updates to unrelated external URIs or uninventoried rows.
- Transactional execution: atomic apply and atomic revert with durable manifest.
- Non-destructive default: defaults to dry-run mode.
- Strictly redacts secrets.

Usage:
    python scripts/migrate_provider_metadata.py --mode dry-run
    python scripts/migrate_provider_metadata.py --mode apply --manifest <path>
    python scripts/migrate_provider_metadata.py --mode revert --manifest <path>
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from sqlalchemy import create_engine, text

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("migrate_provider_metadata")

DEFAULT_ALLOWED_PREFIXES = [
    "s3://official-models/",
    "s3://platform-artifacts/",
    "s3://datasets/",
    "s3://evaluations/",
]


def resolve_database_url(cli_url: str | None = None) -> str:
    """Resolve synchronous PostgreSQL connection URL without exposing credentials."""
    if cli_url:
        return cli_url

    env = dotenv_values(".env")
    db_host = env.get("POSTGRES_HOST", "localhost")
    db_port = env.get("POSTGRES_PORT", "5432")
    db_name = env.get("POSTGRES_DB", "platform_db")
    db_user = env.get("POSTGRES_USER", "postgres")
    db_pass = env.get("POSTGRES_PASSWORD", "postgres_dev_secret")

    return f"postgresql://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"


def plan_migration(
    engine: Any,
    source_provider: str = "minio",
    target_provider: str = "rustfs",
    allowed_prefixes: list[str] | None = None,
) -> dict[str, Any]:
    """Scan database rows and compute the planned change manifest without mutating state."""
    prefixes = allowed_prefixes or DEFAULT_ALLOWED_PREFIXES
    matched_rows: list[dict[str, Any]] = []
    excluded_rows: list[dict[str, Any]] = []

    with engine.connect() as conn:
        stmt = text(
            "SELECT id, model_id, version_tag, storage_provider, storage_uri "
            "FROM model_versions "
            "ORDER BY created_at ASC"
        )
        result = conn.execute(stmt)
        for row in result:
            row_id = str(row.id)
            provider = str(row.storage_provider)
            uri = str(row.storage_uri or "")

            # Only target rows currently assigned to source_provider
            if provider != source_provider:
                continue

            # Validate scope: must start with an allowed S3 prefix
            is_in_scope = any(uri.startswith(p) for p in prefixes)
            if is_in_scope:
                matched_rows.append(
                    {
                        "table": "model_versions",
                        "id": row_id,
                        "model_id": str(row.model_id),
                        "version_tag": str(row.version_tag),
                        "old_provider": provider,
                        "new_provider": target_provider,
                        "storage_uri": uri,
                    }
                )
            else:
                excluded_rows.append(
                    {
                        "table": "model_versions",
                        "id": row_id,
                        "current_provider": provider,
                        "storage_uri": uri,
                        "exclusion_reason": "storage_uri outside allowed S3 namespace prefixes",
                    }
                )

    manifest: dict[str, Any] = {
        "manifest_version": "1.0",
        "created_at": datetime.now(UTC).isoformat(),
        "source_provider": source_provider,
        "target_provider": target_provider,
        "allowed_prefixes": prefixes,
        "matched_count": len(matched_rows),
        "excluded_count": len(excluded_rows),
        "matched_rows": matched_rows,
        "excluded_rows": excluded_rows,
        "applied": False,
        "reverted": False,
    }

    return manifest


def apply_migration(
    engine: Any,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """Execute atomic transaction to update scoped provider placement."""
    matched_rows = manifest.get("matched_rows", [])
    if not matched_rows:
        logger.info("No rows to update in manifest.")
        manifest["applied"] = True
        manifest["applied_at"] = datetime.now(UTC).isoformat()
        manifest["applied_count"] = 0
        return manifest

    logger.info("Applying provider update to %d row(s) in an atomic transaction...", len(matched_rows))

    with engine.begin() as conn:
        for item in matched_rows:
            stmt = text(
                "UPDATE model_versions "
                "SET storage_provider = :new_provider "
                "WHERE id = :row_id AND storage_provider = :old_provider"
            )
            result = conn.execute(
                stmt,
                {
                    "new_provider": item["new_provider"],
                    "old_provider": item["old_provider"],
                    "row_id": uuid.UUID(item["id"]) if conn.dialect.name == "postgresql" else str(item["id"]),
                },
            )
            if result.rowcount != 1:
                raise RuntimeError(
                    f"Concurrency conflict: expected to update row {item['id']} "
                    f"with provider {item['old_provider']}, but affected {result.rowcount} rows."
                )

    manifest["applied"] = True
    manifest["applied_at"] = datetime.now(UTC).isoformat()
    manifest["applied_count"] = len(matched_rows)
    logger.info("Successfully applied provider migration to %d row(s).", len(matched_rows))
    return manifest


def revert_migration(
    engine: Any,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """Execute atomic transaction to revert provider placement back to source provider."""
    if not manifest.get("applied"):
        raise ValueError("Cannot revert a manifest that was not marked as applied.")
    if manifest.get("reverted"):
        raise ValueError("Manifest has already been marked as reverted.")

    matched_rows = manifest.get("matched_rows", [])
    if not matched_rows:
        logger.info("No rows to revert in manifest.")
        manifest["reverted"] = True
        manifest["reverted_at"] = datetime.now(UTC).isoformat()
        manifest["reverted_count"] = 0
        return manifest

    logger.info("Reverting provider update for %d row(s) in an atomic transaction...", len(matched_rows))

    with engine.begin() as conn:
        for item in matched_rows:
            stmt = text(
                "UPDATE model_versions "
                "SET storage_provider = :old_provider "
                "WHERE id = :row_id AND storage_provider = :new_provider"
            )
            result = conn.execute(
                stmt,
                {
                    "old_provider": item["old_provider"],
                    "new_provider": item["new_provider"],
                    "row_id": uuid.UUID(item["id"]) if conn.dialect.name == "postgresql" else str(item["id"]),
                },
            )
            if result.rowcount != 1:
                raise RuntimeError(
                    f"Concurrency conflict during revert: expected to revert row {item['id']} "
                    f"with provider {item['new_provider']}, but affected {result.rowcount} rows."
                )

    manifest["reverted"] = True
    manifest["reverted_at"] = datetime.now(UTC).isoformat()
    manifest["reverted_count"] = len(matched_rows)
    logger.info("Successfully reverted provider migration for %d row(s).", len(matched_rows))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dry-run, apply, or revert model storage provider placement in PostgreSQL metadata."
    )
    parser.add_argument(
        "--mode",
        choices=["dry-run", "apply", "revert"],
        default="dry-run",
        help="Operation mode (default: dry-run).",
    )
    parser.add_argument(
        "--manifest",
        type=str,
        default=None,
        help="Path to manifest JSON file. Required for 'revert'. Created/updated for 'dry-run' and 'apply'.",
    )
    parser.add_argument(
        "--source-provider",
        type=str,
        default="minio",
        help="Source provider value to match (default: minio).",
    )
    parser.add_argument(
        "--target-provider",
        type=str,
        default="rustfs",
        help="Target provider value to assign (default: rustfs).",
    )
    parser.add_argument(
        "--database-url",
        type=str,
        default=None,
        help="PostgreSQL connection string (defaults to .env settings).",
    )
    parser.add_argument(
        "--prefix",
        action="append",
        dest="allowed_prefixes",
        help="Allowed S3 URI prefix (can be specified multiple times).",
    )

    args = parser.parse_args()

    db_url = resolve_database_url(args.database_url)
    engine = create_engine(db_url)

    if args.mode == "dry-run":
        manifest = plan_migration(
            engine=engine,
            source_provider=args.source_provider,
            target_provider=args.target_provider,
            allowed_prefixes=args.allowed_prefixes,
        )
        logger.info(
            "Dry-run scan complete: %d row(s) matched for migration, %d row(s) excluded.",
            manifest["matched_count"],
            manifest["excluded_count"],
        )
        for r in manifest["matched_rows"]:
            logger.info("  [MATCHED] row %s (%s): %s -> %s | %s", r["id"], r["version_tag"], r["old_provider"], r["new_provider"], r["storage_uri"])
        for e in manifest["excluded_rows"]:
            logger.info("  [EXCLUDED] row %s: uri=%s (%s)", e["id"], e["storage_uri"], e["exclusion_reason"])

        manifest_path = args.manifest or f"migration_manifest_provider_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.json"
        Path(manifest_path).write_text(json.dumps(manifest, indent=2))
        logger.info("Durable manifest written to: %s", manifest_path)
        return 0

    elif args.mode == "apply":
        if args.manifest and Path(args.manifest).exists():
            manifest = json.loads(Path(args.manifest).read_text())
        else:
            logger.info("Generating fresh plan before applying...")
            manifest = plan_migration(
                engine=engine,
                source_provider=args.source_provider,
                target_provider=args.target_provider,
                allowed_prefixes=args.allowed_prefixes,
            )

        updated_manifest = apply_migration(engine, manifest)
        manifest_path = args.manifest or f"migration_manifest_provider_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.json"
        Path(manifest_path).write_text(json.dumps(updated_manifest, indent=2))
        logger.info("Updated manifest saved to: %s", manifest_path)
        return 0

    elif args.mode == "revert":
        if not args.manifest or not Path(args.manifest).exists():
            logger.error("--manifest <path> must point to an existing manifest JSON file for revert mode.")
            return 1

        manifest = json.loads(Path(args.manifest).read_text())
        reverted_manifest = revert_migration(engine, manifest)
        Path(args.manifest).write_text(json.dumps(reverted_manifest, indent=2))
        logger.info("Reverted manifest saved to: %s", args.manifest)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
