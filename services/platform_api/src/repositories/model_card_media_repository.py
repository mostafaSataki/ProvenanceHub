"""Repository for Model Card Media, References, and Legacy Aliases."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import and_, case, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.enums import MediaState
from services.platform_api.src.models.model_card_media import (
    ModelCardMedia,
    ModelCardMediaLegacyAlias,
    ModelCardMediaReference,
)
from services.platform_api.src.repositories.base import BaseRepository


class ModelCardMediaRepository(BaseRepository[ModelCardMedia]):
    """Data access repository for model card media metadata."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(ModelCardMedia, session)

    async def get_by_model_and_id(
        self,
        model_id: uuid.UUID,
        media_id: uuid.UUID,
        *,
        for_update: bool = False,
        include_deleted: bool = False,
    ) -> ModelCardMedia | None:
        """Fetch media record strictly scoped to a specific model."""
        stmt = select(ModelCardMedia).where(
            ModelCardMedia.model_id == model_id,
            ModelCardMedia.id == media_id,
        )
        if not include_deleted:
            stmt = stmt.where(ModelCardMedia.state != MediaState.DELETED.value)
        if for_update:
            stmt = stmt.with_for_update()
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_bucket_and_key(
        self,
        bucket: str,
        object_key: str,
    ) -> ModelCardMedia | None:
        """Fetch media record by exact storage locator."""
        stmt = select(ModelCardMedia).where(
            ModelCardMedia.bucket == bucket,
            ModelCardMedia.object_key == object_key,
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_model_quota_usage(
        self,
        model_id: uuid.UUID,
    ) -> tuple[int, int]:
        """Compute active media count and total stored/reserved bytes for a model.

        Active states: UPLOADING, READY, DELETE_PENDING.
        Returns: (active_count, total_bytes)
        """
        active_states = (
            MediaState.UPLOADING.value,
            MediaState.READY.value,
            MediaState.DELETE_PENDING.value,
        )
        effective_bytes = case(
            (
                ModelCardMedia.state == MediaState.UPLOADING.value,
                func.coalesce(ModelCardMedia.reserved_bytes, 0),
            ),
            else_=func.coalesce(ModelCardMedia.size_bytes, 0),
        )
        stmt = select(
            func.count(ModelCardMedia.id),
            func.coalesce(func.sum(effective_bytes), 0),
        ).where(
            ModelCardMedia.model_id == model_id,
            ModelCardMedia.state.in_(active_states),
        )
        res = await self.session.execute(stmt)
        row = res.one()
        return int(row[0]), int(row[1])

    async def list_gallery(
        self,
        model_id: uuid.UUID,
        *,
        limit: int = 24,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
        search: str | None = None,
        usage: str = "all",
    ) -> tuple[list[ModelCardMedia], set[uuid.UUID], bool, str | None]:
        """List READY media for a model gallery with stable cursor pagination and usage flags.

        usage: "all" | "used" | "unused"
        Returns: (items, set_of_used_media_ids, has_more, next_cursor)
        """
        # Determine in-use IDs for this model
        ref_stmt = select(ModelCardMediaReference.media_id).where(
            ModelCardMediaReference.model_id == model_id
        )
        ref_res = await self.session.execute(ref_stmt)
        used_ids = set(ref_res.scalars().all())

        base_stmt = select(ModelCardMedia).where(
            ModelCardMedia.model_id == model_id,
            ModelCardMedia.state == MediaState.READY.value,
        )

        if search and search.strip():
            clean_search = f"%{search.strip().lower()}%"
            base_stmt = base_stmt.where(
                func.lower(ModelCardMedia.original_filename).like(clean_search)
            )

        if usage == "used":
            if not used_ids:
                return [], set(), False, None
            base_stmt = base_stmt.where(ModelCardMedia.id.in_(used_ids))
        elif usage == "unused":
            if used_ids:
                base_stmt = base_stmt.where(ModelCardMedia.id.not_in(used_ids))

        # Cursor pagination: stable descending order by (created_at DESC, id DESC)
        if cursor_created_at is not None and cursor_id is not None:
            base_stmt = base_stmt.where(
                or_(
                    ModelCardMedia.created_at < cursor_created_at,
                    and_(
                        ModelCardMedia.created_at == cursor_created_at,
                        ModelCardMedia.id < cursor_id,
                    ),
                )
            )

        base_stmt = base_stmt.order_by(
            ModelCardMedia.created_at.desc(),
            ModelCardMedia.id.desc(),
        ).limit(limit + 1)

        res = await self.session.execute(base_stmt)
        records = list(res.scalars().all())

        has_more = len(records) > limit
        if has_more:
            items = records[:limit]
            last_item = items[-1]
            iso_time = last_item.created_at.astimezone(UTC).isoformat()
            next_cursor = f"{iso_time}|{last_item.id}"
        else:
            items = records
            next_cursor = None

        return items, used_ids, has_more, next_cursor

    async def get_referenced_media_ids(self, model_id: uuid.UUID) -> set[uuid.UUID]:
        """Return all media IDs currently referenced by the model's saved card."""
        stmt = select(ModelCardMediaReference.media_id).where(
            ModelCardMediaReference.model_id == model_id
        )
        res = await self.session.execute(stmt)
        return set(res.scalars().all())

    async def is_media_referenced(self, model_id: uuid.UUID, media_id: uuid.UUID) -> bool:
        """Check whether a specific media item is currently referenced by the saved card."""
        stmt = select(func.count()).select_from(ModelCardMediaReference).where(
            ModelCardMediaReference.model_id == model_id,
            ModelCardMediaReference.media_id == media_id,
        )
        res = await self.session.execute(stmt)
        count_val = res.scalar()
        return bool(count_val and count_val > 0)

    async def sync_references(
        self,
        model_id: uuid.UUID,
        new_media_ids: set[uuid.UUID],
    ) -> None:
        """Atomically replace the reference set for a model card."""
        # Delete existing references for this model
        del_stmt = delete(ModelCardMediaReference).where(
            ModelCardMediaReference.model_id == model_id
        )
        await self.session.execute(del_stmt)

        # Insert new distinct references
        if new_media_ids:
            for m_id in sorted(new_media_ids):
                self.session.add(
                    ModelCardMediaReference(
                        model_id=model_id,
                        media_id=m_id,
                    )
                )
        await self.session.flush()

    async def get_legacy_alias(
        self,
        model_id: uuid.UUID,
        legacy_filename: str,
    ) -> ModelCardMediaLegacyAlias | None:
        """Lookup an authorized legacy alias mapping."""
        stmt = select(ModelCardMediaLegacyAlias).where(
            ModelCardMediaLegacyAlias.model_id == model_id,
            ModelCardMediaLegacyAlias.legacy_filename == legacy_filename,
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def create_legacy_alias(
        self,
        model_id: uuid.UUID,
        legacy_filename: str,
        media_id: uuid.UUID,
    ) -> ModelCardMediaLegacyAlias:
        """Register a legacy alias pointing to a media record."""
        alias = ModelCardMediaLegacyAlias(
            model_id=model_id,
            legacy_filename=legacy_filename,
            media_id=media_id,
        )
        self.session.add(alias)
        await self.session.flush()
        return alias

    async def get_stale_uploading(
        self,
        *,
        older_than: datetime,
        limit: int = 50,
    ) -> Sequence[ModelCardMedia]:
        """Retrieve abandoned UPLOADING media records whose lease expired."""
        stmt = (
            select(ModelCardMedia)
            .where(
                ModelCardMedia.state == MediaState.UPLOADING.value,
                or_(
                    ModelCardMedia.upload_expires_at < older_than,
                    and_(
                        ModelCardMedia.upload_expires_at.is_(None),
                        ModelCardMedia.created_at < older_than,
                    ),
                ),
            )
            .order_by(ModelCardMedia.created_at.asc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return res.scalars().all()

    async def get_pending_deletions(
        self,
        *,
        limit: int = 50,
        due_before: datetime | None = None,
    ) -> Sequence[ModelCardMedia]:
        """Retrieve DELETE_PENDING records eligible for physical removal."""
        stmt = select(ModelCardMedia).where(
            ModelCardMedia.state == MediaState.DELETE_PENDING.value
        )
        if due_before is not None:
            stmt = stmt.where(
                or_(
                    ModelCardMedia.next_retry_at.is_(None),
                    ModelCardMedia.next_retry_at <= due_before,
                )
            )
        stmt = stmt.order_by(ModelCardMedia.updated_at.asc()).limit(limit)
        res = await self.session.execute(stmt)
        return res.scalars().all()
