"""FastAPI router for Model Card Media attachments, content streaming, and gallery management."""

import uuid
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import Response, StreamingResponse

from services.platform_api.src.api.deps import (
    get_model_card_media_service,
    get_strict_current_user,
)
from services.platform_api.src.models.enums import MediaState
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.model_card_media import (
    ModelCardMediaDeleteResponse,
    ModelCardMediaListResponse,
    ModelCardMediaRead,
)
from services.platform_api.src.services.model_card_media_service import (
    ModelCardMediaService,
)

router = APIRouter(prefix="/models/{model_id}/media", tags=["Model Card Media"])


@router.get(
    "",
    response_model=ModelCardMediaListResponse,
    status_code=status.HTTP_200_OK,
    summary="List media attachments in Model Card gallery",
)
async def list_model_card_media(
    model_id: uuid.UUID,
    limit: int = Query(24, ge=1, le=100, description="Page limit"),
    cursor: str | None = Query(None, description="Opaque pagination cursor (timestamp|uuid)"),
    search: str | None = Query(None, max_length=128, description="Filename search filter"),
    usage: str = Query("all", pattern="^(all|used|unused)$", description="Filter by saved card usage"),
    service: ModelCardMediaService = Depends(get_model_card_media_service),
    current_user: User = Depends(get_strict_current_user),
) -> ModelCardMediaListResponse:
    """Retrieve paginated READY media items for the model gallery with effective user capabilities."""
    return await service.list_gallery(
        model_id,
        current_user,
        limit=limit,
        cursor=cursor,
        search=search,
        usage=usage,
    )


@router.post(
    "",
    response_model=ModelCardMediaRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload image attachment for a Model Card",
)
async def upload_model_card_media(
    model_id: uuid.UUID,
    file: UploadFile = File(..., description="Image file (PNG, JPEG, WebP)"),
    service: ModelCardMediaService = Depends(get_model_card_media_service),
    current_user: User = Depends(get_strict_current_user),
) -> ModelCardMediaRead:
    """Upload an image file with strict validation, server-side decoding, and quota reservation."""
    return await service.upload_media(model_id, file, current_user)


@router.get(
    "/{media_id}",
    response_model=ModelCardMediaRead,
    status_code=status.HTTP_200_OK,
    summary="Get Model Card media metadata",
)
async def get_model_card_media_metadata(
    model_id: uuid.UUID,
    media_id: uuid.UUID,
    service: ModelCardMediaService = Depends(get_model_card_media_service),
    current_user: User = Depends(get_strict_current_user),
) -> ModelCardMediaRead:
    """Fetch metadata and usage state for a single model card media item."""
    return await service.get_media_metadata(model_id, media_id, current_user)


@router.get(
    "/{media_id}/content",
    summary="Stream Model Card media binary content",
)
async def get_model_card_media_content(
    model_id: uuid.UUID,
    media_id: uuid.UUID,
    service: ModelCardMediaService = Depends(get_model_card_media_service),
    current_user: User = Depends(get_strict_current_user),
) -> StreamingResponse:
    """Retrieve and serve image content binary stream with private cache control."""
    stream, content_type, size, filename = await service.get_media_content(
        model_id, media_id, current_user
    )
    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Vary": "Authorization",
        "Content-Disposition": f'inline; filename="{filename}"',
    }
    if size > 0:
        headers["Content-Length"] = str(size)

    return StreamingResponse(
        stream,
        media_type=content_type,
        headers=headers,
    )


@router.delete(
    "/{media_id}",
    response_model=ModelCardMediaDeleteResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Delete a Model Card media attachment",
)
async def delete_model_card_media(
    model_id: uuid.UUID,
    media_id: uuid.UUID,
    service: ModelCardMediaService = Depends(get_model_card_media_service),
    current_user: User = Depends(get_strict_current_user),
) -> Any:
    """Request media deletion. Blocks deletion if image is referenced in the saved card."""
    result = await service.delete_media(model_id, media_id, current_user)
    if result.state == MediaState.DELETED.value:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return result
