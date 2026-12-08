"""FastAPI router for Model catalog and ModelVersion endpoints."""

import uuid
from datetime import UTC, datetime
from typing import BinaryIO

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from services.platform_api.src.api.deps import (
    get_current_user,
    get_model_service,
    get_strict_current_user,
)
from services.platform_api.src.core.exceptions import BadRequestError
from services.platform_api.src.models.enums import ModelLifecycleState
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.model import (
    ModelCreate,
    ModelDownloadResponse,
    ModelListItem,
    ModelRead,
    ModelUpdate,
    ModelVersionComparison,
    ModelVersionCreate,
    ModelVersionRead,
    ModelVersionStateResponse,
    ModelVersionStateUpdate,
    ModelVersionUpdate,
)
from services.platform_api.src.services.model_service import ModelService

router = APIRouter(tags=["Models & Versions"])


@router.post(
    "/models",
    response_model=ModelRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new model in catalog",
)
async def register_model(
    data: ModelCreate,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelRead:
    """Register a new Model under a project with team ownership validation."""
    model = await service.create_model(data, current_user)
    return ModelRead.model_validate(model)


@router.get(
    "/models",
    response_model=PaginatedResponse[ModelListItem],
    status_code=status.HTTP_200_OK,
    summary="List models with pagination",
)
async def list_models(
    project_id: uuid.UUID | None = Query(None, description="Filter by project ID"),
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[ModelListItem]:
    """Retrieve paginated list of catalog models."""
    items, total = await service.list_models(project_id=project_id, offset=offset, limit=limit)
    item_models = [ModelListItem.model_validate(m) for m in items]
    return PaginatedResponse[ModelListItem](
        items=item_models,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/models/{id}",
    response_model=ModelRead,
    status_code=status.HTTP_200_OK,
    summary="Get model by ID",
)
async def get_model(
    id: uuid.UUID,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelRead:
    """Retrieve model details by primary key."""
    model = await service.get_model(id, current_user=current_user)
    return ModelRead.model_validate(model)


@router.patch(
    "/models/{id}",
    response_model=ModelRead,
    status_code=status.HTTP_200_OK,
    summary="Update model attributes",
)
async def update_model(
    id: uuid.UUID,
    data: ModelUpdate,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelRead:
    """Update catalog model metadata and architecture attributes."""
    model = await service.update_model(id, data, current_user)
    return ModelRead.model_validate(model)


@router.post(
    "/models/{id}/versions",
    response_model=ModelVersionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new model version",
)
async def create_model_version(
    id: uuid.UUID,
    data: ModelVersionCreate,
    background_tasks: BackgroundTasks,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionRead:
    """Create a new version for a model with semantic version and integrity checks."""
    version = await service.create_model_version(
        id, data, current_user, background_tasks=background_tasks
    )
    return ModelVersionRead.model_validate(version)


@router.post(
    "/models/{id}/versions/upload",
    response_model=ModelVersionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Direct multipart file upload for a model version",
)
async def upload_model_direct(
    id: uuid.UUID,
    version_tag: str = Form(..., description="Semantic version or release tag"),
    files: list[UploadFile] | None = File(default=None, description="One or more model files (.safetensors, .json, .zip, etc.)"),
    file: UploadFile | None = File(default=None, description="Single model weights file (backward compatibility)"),
    parameters_count: int | None = Form(None, description="Optional parameter count"),
    description: str | None = Form(None, description="Optional description"),
    git_repo_url: str | None = Form(None, description="Optional Git repo URL"),
    git_commit_hash: str | None = Form(None, description="Optional Git commit hash"),
    git_branch: str | None = Form(None, description="Optional Git branch"),
    run_name: str | None = Form(None, description="Optional run name"),
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionRead:
    """Upload model weights files or zip archive directly to platform storage, calculate checksum and create version."""
    collected_files: list[UploadFile] = []
    if files:
        collected_files.extend([f for f in files if f.filename])
    if file and file.filename and file not in collected_files:
        collected_files.append(file)

    if not collected_files:
        raise BadRequestError("At least one model weights file must be provided for upload.")

    raw_files: list[tuple[str, BinaryIO, str]] = [
        (f.filename or f"model-{version_tag}.safetensors", f.file, f.content_type or "application/octet-stream")
        for f in collected_files
    ]

    version = await service.upload_model_direct(
        model_id=id,
        version_tag=version_tag,
        files=raw_files,
        current_user=current_user,
        parameters_count=parameters_count,
        description=description,
        git_repo_url=git_repo_url,
        git_commit_hash=git_commit_hash,
        git_branch=git_branch,
        run_name=run_name,
    )
    return ModelVersionRead.model_validate(version)



@router.post(
    "/model-versions/{id}/recalculate-checksum",
    response_model=ModelVersionRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger checksum recalculation for a model version",
)
async def recalculate_model_version_checksum(
    id: uuid.UUID,
    background_tasks: BackgroundTasks,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionRead:
    """Recalculate model version SHA-256 checksum and size asynchronously."""
    version = await service.recalculate_checksum(
        id, current_user=current_user, background_tasks=background_tasks
    )
    return ModelVersionRead.model_validate(version)


@router.get(
    "/models/{id}/versions",
    response_model=PaginatedResponse[ModelVersionRead],
    status_code=status.HTTP_200_OK,
    summary="List versions of a model",
)
async def list_model_versions(
    id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    state: ModelLifecycleState | None = Query(None, description="Filter by lifecycle state"),
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[ModelVersionRead]:
    """List all versions for a given model."""
    items, total = await service.list_model_versions(
        id, offset=offset, limit=limit, lifecycle_state=state
    )
    item_versions = [ModelVersionRead.model_validate(v) for v in items]
    return PaginatedResponse[ModelVersionRead](
        items=item_versions,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/models/{id}/compare",
    response_model=ModelVersionComparison,
    status_code=status.HTTP_200_OK,
    summary="Compare two versions of a model across metrics and provenance",
)
async def compare_model_versions(
    id: uuid.UUID,
    base_version_id: uuid.UUID = Query(..., description="Baseline model version ID"),
    target_version_id: uuid.UUID = Query(..., description="Candidate target model version ID"),
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionComparison:
    """Compare two versions of the same model side by side."""
    return await service.compare_model_versions(
        model_id=id,
        base_version_id=base_version_id,
        target_version_id=target_version_id,
        current_user=current_user,
    )


@router.get(
    "/model-versions/{id}",
    response_model=ModelVersionRead,
    status_code=status.HTTP_200_OK,
    summary="Get model version by ID",
)
async def get_model_version(
    id: uuid.UUID,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionRead:
    """Retrieve model version details by primary key."""
    version = await service.get_model_version(id)
    return ModelVersionRead.model_validate(version)


@router.get(
    "/model-versions/{id}/download-url",
    response_model=ModelDownloadResponse,
    status_code=status.HTTP_200_OK,
    summary="Get presigned S3 GET URL for model weights file download",
)
async def get_model_download_url(
    id: uuid.UUID,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelDownloadResponse:
    """Generate a temporary presigned GET URL allowing authorized users to download model weights."""
    return await service.generate_presigned_download(id, current_user)



@router.patch(
    "/model-versions/{id}/state",
    response_model=ModelVersionStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Transition model version lifecycle state",
)
async def transition_model_version_state(
    id: uuid.UUID,
    data: ModelVersionStateUpdate,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionStateResponse:
    """Execute a lifecycle state transition on a model version."""
    version = await service.transition_model_version_state(id, data, current_user)
    return ModelVersionStateResponse(
        id=version.id,
        lifecycle_state=version.lifecycle_state,
        is_frozen=version.is_frozen,
        updated_at=datetime.now(UTC),
    )


@router.patch(
    "/model-versions/{id}",
    response_model=ModelVersionRead,
    status_code=status.HTTP_200_OK,
    summary="Update model version attributes (such as training run / Git provenance linkage)",
)
async def update_model_version(
    id: uuid.UUID,
    data: ModelVersionUpdate,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_current_user),
) -> ModelVersionRead:
    """Update model version attributes, e.g. linking to an originating training run."""
    version = await service.update_model_version(id, data, current_user)
    return ModelVersionRead.model_validate(version)


@router.post(
    "/models/{id}/card-images",
    status_code=status.HTTP_201_CREATED,
    summary="Upload an image for a model card",
)
async def upload_model_card_image(
    id: uuid.UUID,
    file: UploadFile = File(..., description="Image file (PNG, JPG, WEBP)"),
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_strict_current_user),
) -> dict[str, str]:
    """Upload an image to platform storage to be embedded inside a Model Card."""
    return await service.upload_card_image(id, file, current_user)


@router.get(
    "/models/{id}/card-images/{filename}",
    summary="Get an uploaded model card image",
)
async def get_model_card_image(
    id: uuid.UUID,
    filename: str,
    service: ModelService = Depends(get_model_service),
    current_user: User = Depends(get_strict_current_user),
) -> StreamingResponse:
    """Retrieve and serve a model card image directly from storage with strict authorization."""
    stream, content_type = await service.get_card_image_stream(id, filename, current_user)
    return StreamingResponse(
        stream,
        media_type=content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Vary": "Authorization",
        },
    )
