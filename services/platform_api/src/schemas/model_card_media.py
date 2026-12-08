"""Pydantic schemas for Model Card Media endpoints."""

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def _escape_markdown_alt(name: str) -> str:
    """Derive clean, escaped alternative text from original filename."""
    # Strip extension
    base = re.sub(r"\.[^/.]+$", "", name)
    # Remove control characters and markdown brackets/parentheses
    clean = re.sub(r"[\[\]\(\)\"\'\\`*_~<>]", " ", base).strip()
    return clean or "Model Card Image"


class ModelCardMediaUser(BaseModel):
    """Minimal representation of media uploader."""

    id: uuid.UUID
    username: str | None = None
    full_name: str | None = None


class ModelCardMediaRead(BaseModel):
    """Public representation of an authorized Model Card Media artifact."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int | None = None
    sha256: str | None = None
    width: int | None = None
    height: int | None = None
    uploaded_by: uuid.UUID
    uploader: ModelCardMediaUser | None = None
    created_at: datetime
    state: str
    in_use: bool = False
    content_path: str = Field(default="")
    markdown: str = Field(default="")

    @classmethod
    def from_orm_with_context(
        cls,
        media: Any,
        in_use: bool = False,
    ) -> "ModelCardMediaRead":
        """Build schema with generated API content path and Markdown snippet."""
        content_path = f"/api/v1/models/{media.model_id}/media/{media.id}/content"
        alt = _escape_markdown_alt(media.original_filename)
        markdown = f"![{alt}]({content_path})"

        uploader_obj = None
        if getattr(media, "uploader", None) is not None:
            uploader_obj = ModelCardMediaUser(
                id=media.uploader.id,
                username=media.uploader.username,
                full_name=media.uploader.full_name,
            )

        return cls(
            id=media.id,
            model_id=media.model_id,
            original_filename=media.original_filename,
            content_type=media.content_type,
            size_bytes=media.size_bytes,
            sha256=media.sha256,
            width=media.width,
            height=media.height,
            uploaded_by=media.uploaded_by,
            uploader=uploader_obj,
            created_at=media.created_at,
            state=media.state,
            in_use=in_use,
            content_path=content_path,
            markdown=markdown,
        )


class ModelCardMediaCapabilities(BaseModel):
    """Effective user permissions on the current model card and media gallery."""

    can_view: bool = False
    can_upload: bool = False
    can_delete: bool = False
    can_edit_card: bool = False


class ModelCardMediaLimits(BaseModel):
    """Enforced limits for model card media attachments."""

    max_file_size_bytes: int = 10 * 1024 * 1024  # 10 MiB
    max_dimension_pixels: int = 12000
    max_total_pixels: int = 40_000_000
    max_items_per_model: int = 200
    max_bytes_per_model: int = 500 * 1024 * 1024  # 500 MiB


class ModelCardMediaQuota(BaseModel):
    """Current quota usage for model card media."""

    active_items: int = 0
    total_bytes: int = 0


class ModelCardMediaListResponse(BaseModel):
    """Paginated response for Model Card Media gallery."""

    items: list[ModelCardMediaRead]
    next_cursor: str | None = None
    capabilities: ModelCardMediaCapabilities
    limits: ModelCardMediaLimits = Field(default_factory=ModelCardMediaLimits)
    quota: ModelCardMediaQuota = Field(default_factory=ModelCardMediaQuota)


class ModelCardMediaDeleteResponse(BaseModel):
    """Response returned upon successful media deletion request."""

    id: uuid.UUID
    state: str = "DELETE_PENDING"
