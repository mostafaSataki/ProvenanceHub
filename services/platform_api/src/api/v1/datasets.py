"""FastAPI router for Dataset catalog and DatasetVersion endpoints."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from services.platform_api.src.api.deps import get_current_user, get_dataset_service
from services.platform_api.src.models.enums import DatasetLifecycleState
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.dataset import (
    DatasetCreate,
    DatasetListItem,
    DatasetPreviewResponse,
    DatasetRead,
    DatasetVersionCreate,
    DatasetVersionLakeFSCreate,
    DatasetVersionRead,
    DatasetVersionStateResponse,
    DatasetVersionStateUpdate,
    LakeFSBranchCreateRequest,
    LakeFSBranchItem,
    LakeFSCommitAndVersionRequest,
    LakeFSDiffItem,
    LakeFSObjectItem,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
)
from services.platform_api.src.services.dataset_service import DatasetService

router = APIRouter(tags=["Datasets & Versions"])


@router.post(
    "/datasets",
    response_model=DatasetRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new dataset in catalog",
)
async def register_dataset(
    data: DatasetCreate,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetRead:
    """Register a new Dataset under a project with team ownership validation."""
    dataset = await service.create_dataset(data, current_user)
    return DatasetRead.model_validate(dataset)


@router.get(
    "/datasets",
    response_model=PaginatedResponse[DatasetListItem],
    status_code=status.HTTP_200_OK,
    summary="List datasets with pagination",
)
async def list_datasets(
    project_id: uuid.UUID | None = Query(None, description="Filter by project ID"),
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[DatasetListItem]:
    """Retrieve paginated list of catalog datasets."""
    items, total = await service.list_datasets(
        project_id=project_id, offset=offset, limit=limit, current_user=current_user
    )
    item_datasets = [DatasetListItem.model_validate(d) for d in items]
    return PaginatedResponse[DatasetListItem](
        items=item_datasets,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/datasets/{id}",
    response_model=DatasetRead,
    status_code=status.HTTP_200_OK,
    summary="Get dataset by ID",
)
async def get_dataset(
    id: uuid.UUID,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetRead:
    """Retrieve dataset details by primary key."""
    dataset = await service.get_dataset(id, current_user=current_user)
    return DatasetRead.model_validate(dataset)


@router.post(
    "/datasets/{id}/versions",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new dataset version",
)
async def create_dataset_version(
    id: uuid.UUID,
    data: DatasetVersionCreate,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetVersionRead:
    """Create a new version for a dataset with checksum verification and uniqueness checks."""
    version = await service.create_dataset_version(id, data, current_user)
    return DatasetVersionRead.model_validate(version)


@router.get(
    "/datasets/{id}/versions",
    response_model=PaginatedResponse[DatasetVersionRead],
    status_code=status.HTTP_200_OK,
    summary="List versions of a dataset",
)
async def list_dataset_versions(
    id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    state: DatasetLifecycleState | None = Query(None, description="Filter by lifecycle state"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[DatasetVersionRead]:
    """List all versions for a given dataset."""
    items, total = await service.list_dataset_versions(
        id, offset=offset, limit=limit, lifecycle_state=state
    )
    item_versions = [DatasetVersionRead.model_validate(v) for v in items]
    return PaginatedResponse[DatasetVersionRead](
        items=item_versions,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/dataset-versions/{id}",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_200_OK,
    summary="Get dataset version by ID",
)
async def get_dataset_version(
    id: uuid.UUID,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetVersionRead:
    """Retrieve dataset version details by primary key."""
    version = await service.get_dataset_version(id)
    return DatasetVersionRead.model_validate(version)


@router.patch(
    "/dataset-versions/{id}/state",
    response_model=DatasetVersionStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Transition dataset version lifecycle state",
)
async def transition_dataset_version_state(
    id: uuid.UUID,
    data: DatasetVersionStateUpdate,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetVersionStateResponse:
    """Execute a lifecycle state transition on a dataset version."""
    version = await service.transition_dataset_version_state(id, data, current_user)
    return DatasetVersionStateResponse(
        id=version.id,
        lifecycle_state=version.lifecycle_state,
        is_frozen=version.is_frozen,
        updated_at=datetime.now(UTC),
    )


@router.post(
    "/datasets/{id}/versions/lakefs-commit",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a dataset version from a lakeFS commit",
)
async def create_dataset_version_from_lakefs(
    id: uuid.UUID,
    data: DatasetVersionLakeFSCreate,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetVersionRead:
    """Create a new DatasetVersion linked to an immutable lakeFS commit.

    The referenced lakeFS commit is validated for existence before the version
    is created with state VERSIONED and is_frozen=True, ensuring full immutability.
    """
    version = await service.create_version_from_lakefs_commit(id, data, current_user)
    return DatasetVersionRead.model_validate(version)


@router.post(
    "/datasets/{id}/versions/upload-url",
    response_model=PresignedUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Get presigned S3 PUT URL for dataset file upload",
)
async def get_dataset_upload_url(
    id: uuid.UUID,
    data: PresignedUploadRequest,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> PresignedUploadResponse:
    """Generate a temporary presigned PUT URL allowing clients to upload a dataset directly to object storage."""
    return await service.generate_presigned_upload(id, data, current_user)


@router.post(
    "/datasets/{id}/versions/upload",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Direct multipart file upload for a dataset version",
)
async def upload_dataset_direct(
    id: uuid.UUID,
    version_tag: str = Form(..., description="Semantic version or release tag"),
    file: UploadFile = File(..., description="Dataset archive or data file"),
    record_count: int | None = Form(None, description="Optional record count"),
    source_model_version_id: uuid.UUID | None = Form(None, description="Optional generator model version ID"),
    generation_run_id: uuid.UUID | None = Form(None, description="Optional generation run ID"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetVersionRead:
    """Upload dataset file stream directly, calculate SHA-256 and size, and create version."""
    version = await service.upload_file_direct(
        dataset_id=id,
        version_tag=version_tag,
        file_stream=file.file,
        filename=file.filename or f"dataset-{version_tag}",
        current_user=current_user,
        source_model_version_id=source_model_version_id,
        generation_run_id=generation_run_id,
        record_count=record_count,
        content_type=file.content_type or "application/octet-stream",
    )
    return DatasetVersionRead.model_validate(version)


@router.get(
    "/dataset-versions/{id}/download-url",
    response_model=PresignedDownloadResponse,
    status_code=status.HTTP_200_OK,
    summary="Get presigned S3 GET URL for dataset file download",
)
async def get_dataset_download_url(
    id: uuid.UUID,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> PresignedDownloadResponse:
    """Generate a temporary presigned GET URL allowing authorized users to download the dataset payload."""
    return await service.generate_presigned_download(id, current_user)


@router.get(
    "/dataset-versions/{id}/preview",
    response_model=DatasetPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Preview dataset schema and sample rows",
)
async def preview_dataset_version(
    id: uuid.UUID,
    limit: int = Query(10, ge=1, le=100, description="Max rows to preview"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetPreviewResponse:
    """Retrieve column schema and head sample records from dataset storage."""
    return await service.preview_dataset_records(id, current_user, limit=limit)


@router.get(
    "/datasets/{id}/lakefs/branches",
    response_model=list[LakeFSBranchItem],
    status_code=status.HTTP_200_OK,
    summary="List branches for dataset lakeFS repository",
)
async def list_dataset_lakefs_branches(
    id: uuid.UUID,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> list[LakeFSBranchItem]:
    """List branches available in the dataset's associated lakeFS repository."""
    dataset = await service.get_dataset(id, current_user=current_user)
    repo_name = await service.resolve_lakefs_repo_name(dataset)
    await service.lakefs_service.ensure_repository(repo_name)
    results = await service.lakefs_service.list_branches(repository=repo_name)
    return [LakeFSBranchItem.model_validate(item) for item in results]


@router.post(
    "/datasets/{id}/lakefs/branches",
    response_model=LakeFSBranchItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create a zero-copy branch in dataset lakeFS repository",
)
async def create_dataset_lakefs_branch(
    id: uuid.UUID,
    data: LakeFSBranchCreateRequest,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> LakeFSBranchItem:
    """Create a zero-copy branch in lakeFS from a source branch."""
    dataset = await service.get_dataset(id, current_user=current_user)
    repo_name = await service.resolve_lakefs_repo_name(dataset)
    await service.lakefs_service.ensure_repository(repo_name)
    result = await service.lakefs_service.create_branch(
        repository=repo_name,
        name=data.name,
        source=data.source,
    )
    return LakeFSBranchItem(
        id=data.name,
        commit_id=str(result) if isinstance(result, str) else result.get("commit_id", ""),
        is_default=False,
    )


@router.get(
    "/datasets/{id}/lakefs/objects",
    response_model=list[LakeFSObjectItem],
    status_code=status.HTTP_200_OK,
    summary="List objects in dataset lakeFS repository branch",
)
async def list_dataset_lakefs_objects(
    id: uuid.UUID,
    branch: str = Query("main", description="Target lakeFS branch"),
    prefix: str = Query("", description="Object key prefix filter"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> list[LakeFSObjectItem]:
    """List objects/files in the dataset's associated lakeFS repository branch."""
    dataset = await service.get_dataset(id, current_user=current_user)
    repo_name = await service.resolve_lakefs_repo_name(dataset)
    results = await service.lakefs_service.list_objects(
        repository=repo_name, ref=branch, prefix=prefix
    )
    return [LakeFSObjectItem.model_validate(item) for item in results]


@router.get(
    "/datasets/{id}/lakefs/diff",
    response_model=list[LakeFSDiffItem],
    status_code=status.HTTP_200_OK,
    summary="List uncommitted changes on dataset lakeFS branch",
)
async def get_dataset_lakefs_diff(
    id: uuid.UUID,
    branch: str = Query("main", description="Target lakeFS branch"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> list[LakeFSDiffItem]:
    """Retrieve uncommitted changes (staging diff) on the lakeFS branch."""
    dataset = await service.get_dataset(id, current_user=current_user)
    repo_name = await service.resolve_lakefs_repo_name(dataset)
    results = await service.lakefs_service.get_diff(repository=repo_name, branch=branch)
    return [LakeFSDiffItem.model_validate(item) for item in results]


@router.post(
    "/datasets/{id}/lakefs/upload",
    response_model=LakeFSObjectItem,
    status_code=status.HTTP_200_OK,
    summary="Upload a file directly to dataset lakeFS repository branch",
)
async def upload_dataset_lakefs_object(
    id: uuid.UUID,
    file: UploadFile = File(...),
    path: str = Form(..., description="Target file path in lakeFS"),
    branch: str = Form("main", description="Target branch"),
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> LakeFSObjectItem:
    """Upload a file directly to lakeFS branch staging area."""
    dataset = await service.get_dataset(id, current_user=current_user)
    repo_name = await service.resolve_lakefs_repo_name(dataset)
    content = await file.read()
    content_type = file.content_type or "application/octet-stream"
    result = await service.lakefs_service.upload_object(
        repository=repo_name,
        branch=branch,
        path=path.strip("/"),
        content=content,
        content_type=content_type,
    )
    return LakeFSObjectItem.model_validate(result)


@router.post(
    "/datasets/{id}/lakefs/commit-and-version",
    response_model=DatasetVersionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Commit lakeFS changes and register DatasetVersion in platform",
)
async def commit_lakefs_and_create_version(
    id: uuid.UUID,
    data: LakeFSCommitAndVersionRequest,
    service: DatasetService = Depends(get_dataset_service),
    current_user: User = Depends(get_current_user),
) -> DatasetVersionRead:
    """Commit uncommitted lakeFS changes on branch and automatically register DatasetVersion."""
    version = await service.commit_lakefs_and_create_version(
        dataset_id=id,
        branch=data.branch,
        commit_message=data.commit_message,
        version_tag=data.version_tag,
        record_count=data.record_count,
        custom_metadata=data.metadata,
        current_user=current_user,
    )
    return DatasetVersionRead.model_validate(version)

