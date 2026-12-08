"""Service layer for Model Card Media upload, streaming, gallery, and lifecycle management."""

import hashlib
import logging
import re
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import (
    BadRequestError,
    ConflictError,
    EntityNotFoundError,
    MediaInUseError,
    StorageError,
)
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import AuditAction, MediaState
from services.platform_api.src.models.model import Model
from services.platform_api.src.models.model_card_media import ModelCardMedia
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.model_card_media_repository import (
    ModelCardMediaRepository,
)
from services.platform_api.src.schemas.model_card_media import (
    ModelCardMediaCapabilities,
    ModelCardMediaDeleteResponse,
    ModelCardMediaLimits,
    ModelCardMediaListResponse,
    ModelCardMediaQuota,
    ModelCardMediaRead,
)
from services.platform_api.src.services.model_card_access_service import ModelCardAccessService
from services.platform_api.src.services.storage_service import StorageService

logger = logging.getLogger(__name__)

# Defaults and hard limits
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_DIMENSION_PIXELS = 12000
MAX_TOTAL_PIXELS = 40_000_000
MAX_ITEMS_PER_MODEL = 200
MAX_BYTES_PER_MODEL = 500 * 1024 * 1024  # 500 MiB
UPLOAD_CHUNK_SIZE = 64 * 1024  # 64 KiB
SPOOL_THRESHOLD = 1 * 1024 * 1024  # 1 MiB in-memory before spooling to disk

# Configure Pillow decompression limit
Image.MAX_IMAGE_PIXELS = MAX_TOTAL_PIXELS


def _sanitize_original_filename(filename: str | None) -> str:
    """Sanitize uploaded filename ensuring it is safe, valid Unicode, and bounded."""
    if not filename or not filename.strip():
        return "image.png"
    # Remove control characters and path traversal
    clean = re.sub(r"[\x00-\x1f\x7f\\/]", "", filename.strip())
    # Limit length
    if len(clean) > 255:
        ext_match = re.search(r"\.[^.]+$", clean)
        ext = ext_match.group(0) if ext_match else ""
        clean = clean[: 255 - len(ext)] + ext
    return clean or "image.png"


class ModelCardMediaService:
    """Encapsulates secure media upload, validation, storage, and gallery operations."""

    def __init__(
        self,
        session: AsyncSession,
        storage_service: StorageService | None = None,
        media_repo: ModelCardMediaRepository | None = None,
    ) -> None:
        self.session = session
        self.storage_service = storage_service
        self.media_repo = media_repo or ModelCardMediaRepository(session)
        self.access_service = ModelCardAccessService(session)

    async def upload_media(
        self,
        model_id: uuid.UUID,
        file: UploadFile,
        current_user: User,
    ) -> ModelCardMediaRead:
        """Process validated multipart image upload with atomic quota reservation and durable persistence."""
        # 1. Authorize: requires card editor rights on this model
        await self.access_service.require_edit_access(model_id, current_user)

        clean_filename = _sanitize_original_filename(file.filename)
        media_id = uuid.uuid4()
        settings = get_settings()
        bucket = settings.S3_BUCKET_PLATFORM_ARTIFACTS

        # 2. Step 1: Quota check and atomic DB reservation
        # Lock parent model row to serialize concurrent upload reservations
        model_stmt = select(Model).where(Model.id == model_id).with_for_update()
        model_res = await self.session.execute(model_stmt)
        if not model_res.scalar_one_or_none():
            raise EntityNotFoundError(f"Model {model_id} not found.")

        active_count, used_bytes = await self.media_repo.get_model_quota_usage(model_id)
        if active_count >= MAX_ITEMS_PER_MODEL:
            raise ConflictError(
                f"Model has reached maximum allowed media attachments ({MAX_ITEMS_PER_MODEL})."
            )
        if used_bytes + MAX_FILE_SIZE_BYTES > MAX_BYTES_PER_MODEL:
            raise ConflictError(
                f"Model media storage quota exceeded ({MAX_BYTES_PER_MODEL // (1024 * 1024)} MiB limit)."
            )

        temp_key = f"model-card-media/{model_id}/{media_id}/upload.tmp"
        now = datetime.now(UTC)
        media_record = ModelCardMedia(
            id=media_id,
            model_id=model_id,
            uploaded_by=current_user.id,
            original_filename=clean_filename,
            content_type="application/octet-stream",
            storage_provider="rustfs",
            bucket=bucket,
            object_key=temp_key,
            state=MediaState.UPLOADING.value,
            reserved_bytes=MAX_FILE_SIZE_BYTES,
            upload_expires_at=now + timedelta(minutes=15),
        )
        self.session.add(media_record)
        await self.session.commit()

        # Step 2: Stream multipart input to bounded spool and calculate hash
        spool = tempfile.SpooledTemporaryFile(
            max_size=SPOOL_THRESHOLD,
            mode="w+b",
        )
        hasher = hashlib.sha256()
        total_bytes = 0

        try:
            while chunk := await file.read(UPLOAD_CHUNK_SIZE):
                total_bytes += len(chunk)
                if total_bytes > MAX_FILE_SIZE_BYTES:
                    raise BadRequestError(
                        f"Image size exceeds maximum limit of {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MiB."
                    )
                hasher.update(chunk)
                spool.write(chunk)

            if total_bytes == 0:
                raise BadRequestError("Uploaded image file is empty.")

            sha256_hex = hasher.hexdigest().lower()
            spool.seek(0)

            # Step 3: Decode and validate content via Pillow
            try:
                img = Image.open(spool)
                img.verify()
                spool.seek(0)
                # Re-open after verify() to inspect properties
                img = Image.open(spool)
            except (UnidentifiedImageError, OSError, ValueError) as exc:
                raise BadRequestError(f"Corrupted or invalid image file: {exc}") from exc

            format_name = (img.format or "").upper()
            if format_name not in ("PNG", "JPEG", "WEBP"):
                raise BadRequestError(
                    f"Unsupported image format '{format_name}'. Allowed formats: PNG, JPEG, WebP."
                )

            # Reject animated images (WebP/PNG/GIF frames)
            is_animated = bool(getattr(img, "is_animated", False) or getattr(img, "n_frames", 1) > 1)
            if is_animated:
                raise BadRequestError("Animated image formats are not permitted.")

            width, height = img.size
            if width > MAX_DIMENSION_PIXELS or height > MAX_DIMENSION_PIXELS:
                raise BadRequestError(
                    f"Image dimensions ({width}x{height}) exceed maximum allowed ({MAX_DIMENSION_PIXELS}px)."
                )
            if width * height > MAX_TOTAL_PIXELS:
                raise BadRequestError(
                    f"Image total pixels ({width * height}) exceed maximum limit ({MAX_TOTAL_PIXELS})."
                )

            mime_map = {
                "PNG": ("image/png", "png"),
                "JPEG": ("image/jpeg", "jpg"),
                "WEBP": ("image/webp", "webp"),
            }
            canonical_mime, detected_ext = mime_map[format_name]
            final_key = f"model-card-media/{model_id}/{media_id}/original.{detected_ext}"

            # Step 4: Upload validated stream to storage
            if not self.storage_service:
                raise StorageError("Object storage service is not configured.")

            spool.seek(0)
            self.storage_service.upload(
                bucket=bucket,
                key=final_key,
                file_stream=spool,
                content_type=canonical_mime,
                expected_sha256=sha256_hex,
            )

            # Step 5: Finalize record to READY in new transaction
            # Re-fetch media record with lock
            media_stmt = select(ModelCardMedia).where(
                ModelCardMedia.model_id == model_id,
                ModelCardMedia.id == media_id,
            ).with_for_update()
            res = await self.session.execute(media_stmt)
            ready_media = res.scalar_one_or_none()
            if not ready_media:
                raise EntityNotFoundError("Media reservation disappeared.")

            ready_media.object_key = final_key
            ready_media.content_type = canonical_mime
            ready_media.size_bytes = total_bytes
            ready_media.sha256 = sha256_hex
            ready_media.width = width
            ready_media.height = height
            ready_media.state = MediaState.READY.value
            ready_media.reserved_bytes = 0
            ready_media.upload_expires_at = None

            self.session.add(
                AuditEvent(
                    action=AuditAction.CREATE,
                    resource_type="ModelCardMedia",
                    resource_id=str(media_id),
                    user_id=current_user.id,
                    user_name=current_user.username,
                    details={
                        "model_id": str(model_id),
                        "filename": clean_filename,
                        "size_bytes": total_bytes,
                        "sha256": sha256_hex,
                        "format": format_name,
                        "dimensions": f"{width}x{height}",
                    },
                )
            )
            await self.session.commit()
            await self.session.refresh(ready_media)

            return ModelCardMediaRead.from_orm_with_context(ready_media, in_use=False)

        except Exception as exc:
            # On failure: mark record FAILED, release reservation, purge storage object if uploaded
            try:
                media_stmt = select(ModelCardMedia).where(
                    ModelCardMedia.model_id == model_id,
                    ModelCardMedia.id == media_id,
                ).with_for_update()
                res = await self.session.execute(media_stmt)
                failed_rec = res.scalar_one_or_none()
                if failed_rec:
                    failed_rec.state = MediaState.FAILED.value
                    failed_rec.reserved_bytes = 0
                    failed_rec.last_error_code = type(exc).__name__
                    await self.session.commit()

                if self.storage_service:
                    self.storage_service.delete(bucket, temp_key)
            except Exception as cleanup_err:
                logger.warning("Error cleaning up failed upload %s: %s", media_id, cleanup_err)
            raise
        finally:
            spool.close()

    async def list_gallery(
        self,
        model_id: uuid.UUID,
        current_user: User,
        *,
        limit: int = 24,
        cursor: str | None = None,
        search: str | None = None,
        usage: str = "all",
    ) -> ModelCardMediaListResponse:
        """Retrieve paginated gallery of READY media for this model."""
        model = await self.access_service.require_view_access(model_id, current_user)
        caps_dict = await self.access_service.compute_capabilities(model, current_user)
        capabilities = ModelCardMediaCapabilities(**caps_dict)

        # Parse cursor if provided: "{iso_timestamp}|{uuid}"
        cursor_created_at: datetime | None = None
        cursor_id: uuid.UUID | None = None
        if cursor and "|" in cursor:
            parts = cursor.split("|", 1)
            try:
                cursor_created_at = datetime.fromisoformat(parts[0])
                cursor_id = uuid.UUID(parts[1])
            except (ValueError, TypeError):
                pass

        clamped_limit = max(1, min(limit, 100))
        items, used_ids, has_more, next_cursor = await self.media_repo.list_gallery(
            model_id,
            limit=clamped_limit,
            cursor_created_at=cursor_created_at,
            cursor_id=cursor_id,
            search=search,
            usage=usage,
        )

        read_items = [
            ModelCardMediaRead.from_orm_with_context(item, in_use=(item.id in used_ids))
            for item in items
        ]

        active_count, used_bytes = await self.media_repo.get_model_quota_usage(model_id)

        return ModelCardMediaListResponse(
            items=read_items,
            next_cursor=next_cursor,
            capabilities=capabilities,
            limits=ModelCardMediaLimits(),
            quota=ModelCardMediaQuota(active_items=active_count, total_bytes=used_bytes),
        )

    async def get_media_metadata(
        self,
        model_id: uuid.UUID,
        media_id: uuid.UUID,
        current_user: User,
    ) -> ModelCardMediaRead:
        """Fetch metadata for a single media item."""
        await self.access_service.require_view_access(model_id, current_user)

        media = await self.media_repo.get_by_model_and_id(model_id, media_id)
        if not media or media.state != MediaState.READY.value:
            raise EntityNotFoundError(f"Media {media_id} not found on model {model_id}.")

        in_use = await self.media_repo.is_media_referenced(model_id, media_id)
        return ModelCardMediaRead.from_orm_with_context(media, in_use=in_use)

    async def get_media_content(
        self,
        model_id: uuid.UUID,
        media_id: uuid.UUID,
        current_user: User,
    ) -> tuple[Any, str, int, str]:
        """Fetch content stream and headers for an authorized media item.

        Returns: (stream, content_type, size_bytes, safe_filename)
        """
        await self.access_service.require_view_access(model_id, current_user)

        media = await self.media_repo.get_by_model_and_id(model_id, media_id)
        if not media or media.state != MediaState.READY.value:
            raise EntityNotFoundError(f"Media {media_id} not found on model {model_id}.")

        if not self.storage_service:
            raise StorageError("Storage service unavailable.")

        if not self.storage_service.object_exists(media.bucket, media.object_key):
            logger.error("Storage integrity error: object %s missing for READY media %s", media.object_key, media_id)
            raise StorageError("Media artifact missing in storage.")

        stream = self.storage_service.get_object_stream(media.bucket, media.object_key)
        safe_name = _sanitize_original_filename(media.original_filename)
        size = media.size_bytes or 0
        return stream, media.content_type, size, safe_name

    async def delete_media(
        self,
        model_id: uuid.UUID,
        media_id: uuid.UUID,
        current_user: User,
    ) -> ModelCardMediaDeleteResponse:
        """Request media deletion, checking in-use references and transitioning state."""
        await self.access_service.require_edit_access(model_id, current_user)

        # 1. Lock model then media row
        model_stmt = select(Model).where(Model.id == model_id).with_for_update()
        await self.session.execute(model_stmt)

        media = await self.media_repo.get_by_model_and_id(
            model_id, media_id, for_update=True, include_deleted=True
        )
        if not media:
            raise EntityNotFoundError(f"Media {media_id} not found.")

        if media.state == MediaState.DELETED.value:
            return ModelCardMediaDeleteResponse(id=media_id, state=MediaState.DELETED.value)

        if media.state == MediaState.DELETE_PENDING.value:
            return ModelCardMediaDeleteResponse(id=media_id, state=MediaState.DELETE_PENDING.value)

        # 2. Check saved references in database
        is_used = await self.media_repo.is_media_referenced(model_id, media_id)
        if is_used:
            raise MediaInUseError(
                "Cannot delete media: it is currently referenced by the saved Model Card. "
                "Remove all references from the card before deleting."
            )

        # 3. Transition to DELETE_PENDING
        now = datetime.now(UTC)
        media.state = MediaState.DELETE_PENDING.value
        media.deleted_at = now
        media.deleted_by = current_user.id
        media.updated_at = now

        self.session.add(
            AuditEvent(
                action=AuditAction.DELETE,
                resource_type="ModelCardMedia",
                resource_id=str(media_id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "model_id": str(model_id),
                    "filename": media.original_filename,
                    "state": MediaState.DELETE_PENDING.value,
                },
            )
        )
        await self.session.commit()

        # 4. Attempt immediate physical deletion
        if self.storage_service:
            try:
                self.storage_service.delete(media.bucket, media.object_key)
                media_stmt = select(ModelCardMedia).where(
                    ModelCardMedia.model_id == model_id,
                    ModelCardMedia.id == media_id,
                ).with_for_update()
                res = await self.session.execute(media_stmt)
                del_media = res.scalar_one_or_none()
                if del_media:
                    del_media.state = MediaState.DELETED.value
                    del_media.updated_at = datetime.now(UTC)
                    await self.session.commit()
            except Exception as exc:
                logger.warning(
                    "Physical storage deletion failed for media %s; retained as DELETE_PENDING: %s",
                    media_id,
                    exc,
                )

        return ModelCardMediaDeleteResponse(id=media_id, state=MediaState.DELETE_PENDING.value)
