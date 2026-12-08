"""Markdown AST parsing, media reference extraction, and validation service."""

import logging
import re
import uuid
from typing import Any

from markdown_it import MarkdownIt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import InvalidMediaReferenceError
from services.platform_api.src.models.enums import MediaState
from services.platform_api.src.models.model_card_media import ModelCardMedia
from services.platform_api.src.repositories.model_card_media_repository import (
    ModelCardMediaRepository,
)

logger = logging.getLogger(__name__)

CANONICAL_MEDIA_REGEX = re.compile(
    r"^/api/v1/models/(?P<model_id>[0-9a-fA-F-]{36})/media/(?P<media_id>[0-9a-fA-F-]{36})/content$"
)
LEGACY_MEDIA_REGEX = re.compile(
    r"^/api/v1/models/(?P<model_id>[0-9a-fA-F-]{36})/card-images/(?P<filename>[^/?#\s]+)$"
)
PROHIBITED_SCHEME_REGEX = re.compile(
    r"^(?:https?:|data:|blob:|file:|s3:|ftp:|//)", re.IGNORECASE
)
FILE_SCHEME_MARKDOWN_REGEX = re.compile(r"!\[.*?\]\(\s*file:", re.IGNORECASE)
RAW_HTML_MEDIA_REGEX = re.compile(
    r"<(?:img|picture|source|video|figure|iframe|embed|object)\b", re.IGNORECASE
)


class ModelCardMarkdownService:
    """Service to parse, validate, and synchronize media references in Model Card Markdown."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.media_repo = ModelCardMediaRepository(session)
        # Use commonmark preset to avoid external linkify dependencies
        self._md = MarkdownIt("commonmark")

    def extract_image_sources(self, card_text: str) -> list[str]:
        """
        Parse markdown AST and return all image source strings.
        Rejects raw HTML image/media tags.
        Safely ignores code blocks and inline code.
        """
        tokens = self._md.parse(card_text)
        image_sources: list[str] = []

        def _traverse(token_list: list[Any]) -> None:
            for token in token_list:
                # Check for prohibited raw HTML image/media elements
                if token.type in ("html_block", "html_inline"):
                    if RAW_HTML_MEDIA_REGEX.search(token.content):
                        raise InvalidMediaReferenceError(
                            "Raw HTML image or media tags are not permitted in Model Card markdown. "
                            "Use standard Markdown image syntax: ![alt](/api/v1/models/...)",
                            code="INVALID_MEDIA_REFERENCE",
                        )

                # Collect image sources from AST image tokens
                if token.type == "image":
                    src = token.attrs.get("src") if token.attrs else None
                    if src:
                        image_sources.append(src)

                # Recursively walk child tokens
                if getattr(token, "children", None):
                    _traverse(token.children)

        _traverse(tokens)
        return image_sources

    async def validate_and_resolve_references(
        self,
        model_id: uuid.UUID,
        card_text: str | None,
    ) -> tuple[set[uuid.UUID], str | None]:
        """
        Validates all image references in the model card markdown:
        1. Ensures only canonical model-scoped media routes are referenced.
        2. Resolves and normalizes legacy alias routes (/models/{id}/card-images/{name}).
        3. Locks and validates that referenced media items exist, belong to this model, and are READY.
        4. Rejects external URLs, data/blob URLs, path traversal, queries, and fragments.

        Returns:
            Tuple of (set_of_referenced_media_uuids, normalized_card_text).
        """
        if not card_text or not card_text.strip():
            return set(), card_text

        if FILE_SCHEME_MARKDOWN_REGEX.search(card_text):
            raise InvalidMediaReferenceError(
                "Local file:// protocol image references are prohibited.",
                code="INVALID_MEDIA_REFERENCE",
            )

        raw_sources = self.extract_image_sources(card_text)
        if not raw_sources:
            return set(), card_text

        canonical_refs: set[uuid.UUID] = set()
        legacy_replacements: list[tuple[str, str]] = []

        for src in raw_sources:
            src_clean = src.strip()

            # Disallow external or pseudo protocols
            if PROHIBITED_SCHEME_REGEX.match(src_clean):
                raise InvalidMediaReferenceError(
                    f"External or protocol-relative image reference '{src_clean}' is prohibited. "
                    "Images must be uploaded to the model card media gallery.",
                    code="INVALID_MEDIA_REFERENCE",
                )

            # Disallow query, fragment, traversal
            if any(c in src_clean for c in ("?", "#", "..")):
                raise InvalidMediaReferenceError(
                    f"Query parameters, fragments, or path traversal are prohibited in image path: '{src_clean}'.",
                    code="INVALID_MEDIA_REFERENCE",
                )

            canonical_match = CANONICAL_MEDIA_REGEX.match(src_clean)
            legacy_match = LEGACY_MEDIA_REGEX.match(src_clean)

            if canonical_match:
                url_model_id = uuid.UUID(canonical_match.group("model_id"))
                if url_model_id != model_id:
                    raise InvalidMediaReferenceError(
                        f"Cross-model media reference prohibited. Referenced model {url_model_id} does not match current model {model_id}.",
                        code="INVALID_MEDIA_REFERENCE",
                    )
                media_id = uuid.UUID(canonical_match.group("media_id"))
                canonical_refs.add(media_id)
            elif legacy_match:
                url_model_id = uuid.UUID(legacy_match.group("model_id"))
                if url_model_id != model_id:
                    raise InvalidMediaReferenceError(
                        f"Cross-model legacy image reference prohibited: '{src_clean}'.",
                        code="INVALID_MEDIA_REFERENCE",
                    )
                legacy_filename = legacy_match.group("filename")
                alias = await self.media_repo.get_legacy_alias(model_id, legacy_filename)
                if not alias:
                    raise InvalidMediaReferenceError(
                        f"Legacy image reference '{legacy_filename}' could not be resolved for model {model_id}.",
                        code="INVALID_MEDIA_REFERENCE",
                    )
                canonical_refs.add(alias.media_id)
                canonical_dest = f"/api/v1/models/{model_id}/media/{alias.media_id}/content"
                legacy_replacements.append((src_clean, canonical_dest))
            else:
                raise InvalidMediaReferenceError(
                    f"Unsupported image destination '{src_clean}'. Only canonical model media routes are permitted.",
                    code="INVALID_MEDIA_REFERENCE",
                )

        # Normalize legacy references to canonical format in markdown content
        normalized_text = card_text
        for old_src, new_src in legacy_replacements:
            normalized_text = normalized_text.replace(old_src, new_src)

        # Validate database presence and READY state with lock in UUID order
        if canonical_refs:
            sorted_media_ids = sorted(canonical_refs)
            stmt = (
                select(ModelCardMedia)
                .where(
                    ModelCardMedia.model_id == model_id,
                    ModelCardMedia.id.in_(sorted_media_ids),
                )
                .order_by(ModelCardMedia.id.asc())
                .with_for_update()
            )
            res = await self.session.execute(stmt)
            found_records = {m.id: m for m in res.scalars().all()}

            missing = canonical_refs - set(found_records.keys())
            if missing:
                missing_str = ", ".join(str(m) for m in missing)
                raise InvalidMediaReferenceError(
                    f"Referenced media ID(s) do not exist for this model: {missing_str}",
                    code="INVALID_MEDIA_REFERENCE",
                )

            for m_id, m_rec in found_records.items():
                if m_rec.state != MediaState.READY.value:
                    raise InvalidMediaReferenceError(
                        f"Referenced media '{m_id}' is not in READY state (current: {m_rec.state}).",
                        code="MEDIA_NOT_READY",
                    )

        return canonical_refs, normalized_text
