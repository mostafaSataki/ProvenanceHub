#!/usr/bin/env python3
"""
Reconciliation script for Model Card Media.

Recovers stale in-flight uploads, purges pending deleted assets from RustFS,
and optionally verifies the integrity of READY media objects.

Usage:
    python scripts/reconcile_model_card_media.py [--apply] [--batch-size 50] [--check-ready-integrity]
"""

import argparse
import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.db import get_sessionmaker
from services.platform_api.src.models.enums import MediaState
from services.platform_api.src.models.model_card_media import ModelCardMedia
from services.platform_api.src.services.storage_service import StorageService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("reconcile_model_card_media")


async def reconcile_pending_deletions(
    session: AsyncSession,
    storage: StorageService | None,
    batch_size: int,
    apply: bool,
) -> int:
    """Purge storage objects for DELETE_PENDING media and mark DELETED."""
    now = datetime.now(UTC)
    stmt = (
        select(ModelCardMedia)
        .where(
            ModelCardMedia.state == MediaState.DELETE_PENDING.value,
            (ModelCardMedia.next_retry_at.is_(None)) | (ModelCardMedia.next_retry_at <= now),
        )
        .order_by(ModelCardMedia.created_at.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )

    res = await session.execute(stmt)
    records = list(res.scalars().all())

    if not records:
        logger.info("No DELETE_PENDING media items to reconcile.")
        return 0

    logger.info("Found %d DELETE_PENDING items for reconciliation.", len(records))

    for rec in records:
        logger.info(
            "[%s] DELETE_PENDING media: %s (model: %s, key: %s, retries: %d)",
            "APPLY" if apply else "DRY-RUN",
            rec.id,
            rec.model_id,
            rec.object_key,
            rec.retry_count,
        )
        if apply:
            try:
                if storage:
                    storage.delete(rec.bucket, rec.object_key)
                rec.state = MediaState.DELETED.value
                rec.updated_at = now
                rec.last_error_code = None
                await session.commit()
                logger.info("Successfully marked media %s as DELETED.", rec.id)
            except Exception as exc:
                logger.error("Failed to delete storage object for media %s: %s", rec.id, exc)
                rec.retry_count += 1
                backoff_seconds = min(3600, 30 * (2 ** min(rec.retry_count, 6)))
                rec.next_retry_at = now + timedelta(seconds=backoff_seconds)
                rec.last_error_code = str(exc)[:255]
                await session.commit()

    return len(records)


async def reconcile_stale_uploads(
    session: AsyncSession,
    storage: StorageService | None,
    batch_size: int,
    stale_minutes: int,
    apply: bool,
) -> int:
    """Recover stale in-flight UPLOADING media records and release reservations."""
    now = datetime.now(UTC)
    threshold = now - timedelta(minutes=stale_minutes)

    stmt = (
        select(ModelCardMedia)
        .where(
            ModelCardMedia.state == MediaState.UPLOADING.value,
            (
                (ModelCardMedia.upload_expires_at.is_not(None))
                & (ModelCardMedia.upload_expires_at <= now)
            )
            | (ModelCardMedia.created_at <= threshold),
        )
        .order_by(ModelCardMedia.created_at.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )

    res = await session.execute(stmt)
    records = list(res.scalars().all())

    if not records:
        logger.info("No stale UPLOADING media items to reconcile.")
        return 0

    logger.info("Found %d stale UPLOADING items for reconciliation.", len(records))

    for rec in records:
        logger.info(
            "[%s] Stale UPLOADING media: %s (model: %s, created: %s, reserved: %d bytes)",
            "APPLY" if apply else "DRY-RUN",
            rec.id,
            rec.model_id,
            rec.created_at,
            rec.reserved_bytes,
        )
        if apply:
            try:
                if storage and rec.object_key:
                    storage.delete(rec.bucket, rec.object_key)
            except Exception as exc:
                logger.warning("Could not delete potential orphan object for %s: %s", rec.id, exc)

            rec.state = MediaState.FAILED.value
            rec.reserved_bytes = 0
            rec.last_error_code = "UPLOAD_LEASE_EXPIRED"
            rec.updated_at = now
            await session.commit()
            logger.info("Reclaimed reservation and marked media %s as FAILED.", rec.id)

    return len(records)


async def verify_ready_integrity(
    session: AsyncSession,
    storage: StorageService | None,
    batch_size: int,
) -> int:
    """Check whether objects for READY media records actually exist in storage."""
    if not storage:
        logger.warning("Storage service unavailable; skipping READY integrity checks.")
        return 0

    stmt = (
        select(ModelCardMedia)
        .where(ModelCardMedia.state == MediaState.READY.value)
        .order_by(ModelCardMedia.created_at.desc())
        .limit(batch_size)
    )

    res = await session.execute(stmt)
    records = list(res.scalars().all())

    missing_count = 0
    for rec in records:
        try:
            exists = storage.object_exists(rec.bucket, rec.object_key)
            if not exists:
                missing_count += 1
                logger.critical(
                    "INTEGRITY ALERT: READY media %s has missing storage object '%s' in bucket '%s'!",
                    rec.id,
                    rec.object_key,
                    rec.bucket,
                )
        except Exception as exc:
            logger.error("Error checking existence for media %s: %s", rec.id, exc)

    logger.info("Checked %d READY records; %d missing objects detected.", len(records), missing_count)
    return missing_count


async def main() -> None:
    parser = argparse.ArgumentParser(description="Reconcile Model Card Media lifecycle and storage.")
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Apply modifications (default is dry-run mode).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=50,
        help="Maximum items to process per category (default: 50).",
    )
    parser.add_argument(
        "--stale-upload-minutes",
        type=int,
        default=30,
        help="Age in minutes after which an UPLOADING record is considered stale (default: 30).",
    )
    parser.add_argument(
        "--check-ready-integrity",
        action="store_true",
        default=False,
        help="Verify physical presence of READY media objects in storage.",
    )

    args = parser.parse_args()

    mode_str = "APPLY (live mutations)" if args.apply else "DRY-RUN (read-only)"
    logger.info("Starting Model Card Media reconciliation in %s mode...", mode_str)

    sessionmaker = get_sessionmaker()
    try:
        storage = StorageService()
    except Exception as exc:
        logger.warning("StorageService initialization failed: %s", exc)
        storage = None

    async with sessionmaker() as session:
        del_count = await reconcile_pending_deletions(
            session=session,
            storage=storage,
            batch_size=args.batch_size,
            apply=args.apply,
        )
        upload_count = await reconcile_stale_uploads(
            session=session,
            storage=storage,
            batch_size=args.batch_size,
            stale_minutes=args.stale_upload_minutes,
            apply=args.apply,
        )
        if args.check_ready_integrity:
            await verify_ready_integrity(
                session=session,
                storage=storage,
                batch_size=args.batch_size,
            )

    logger.info(
        "Reconciliation finished. Processed: %d pending deletions, %d stale uploads.",
        del_count,
        upload_count,
    )


if __name__ == "__main__":
    asyncio.run(main())
