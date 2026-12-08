"""FastAPI router for internal storage browser and object metadata."""

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_storage_service
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import BadRequestError, ForbiddenError
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.storage import (
    StorageBucketItem,
    StorageObjectItem,
    StorageObjectMetadata,
)
from services.platform_api.src.services.storage_service import StorageService

router = APIRouter(prefix="/storage", tags=["Storage"])


def _validate_allowed_bucket(bucket: str) -> None:
    """Ensure bucket access is permitted under platform configuration."""
    settings = get_settings()
    allowed_buckets = getattr(settings, "STORAGE_ALLOWED_BROWSER_BUCKETS", [])
    if allowed_buckets and bucket not in allowed_buckets:
        raise ForbiddenError(f"Access to storage bucket '{bucket}' is not permitted.")


def _validate_path_traversal(path_val: str, param_name: str = "key") -> None:
    """Validate that path or key does not attempt directory traversal."""
    if not path_val:
        return
    if ".." in path_val or path_val.startswith("/"):
        raise BadRequestError(f"Invalid {param_name}: path traversal or absolute path detected.")


def _is_reserved_media_path(path_val: str) -> bool:
    """Check if path touches protected model card media namespaces."""
    if not path_val:
        return False
    norm = path_val.lstrip("/").lower()
    if norm.startswith("model-card-media"):
        return True
    if "card-images" in norm:
        return True
    return False


def _validate_not_reserved_media(bucket: str, path_val: str) -> None:
    """Disallow direct access to model card media via generic storage browser."""
    settings = get_settings()
    if bucket == settings.S3_BUCKET_PLATFORM_ARTIFACTS and _is_reserved_media_path(path_val):
        raise ForbiddenError(
            "Access to model card media artifacts via generic storage browser is restricted."
        )


@router.get(
    "/buckets",
    response_model=list[StorageBucketItem],
    status_code=status.HTTP_200_OK,
    summary="List available storage buckets",
)
async def list_buckets(
    storage_service: StorageService = Depends(get_storage_service),
    current_user: User = Depends(get_current_user),
) -> list[StorageBucketItem]:
    """Retrieve list of storage buckets accessible for artifact storage."""
    settings = get_settings()
    allowed = set(getattr(settings, "STORAGE_ALLOWED_BROWSER_BUCKETS", []))

    all_buckets = storage_service.list_buckets()
    if allowed:
        filtered = [b for b in all_buckets if b in allowed]
        # If any allowed buckets exist in settings but not yet created on remote, also ensure default allowed are listed
        for standard in allowed:
            if standard not in filtered and standard in storage_service.standard_buckets:
                filtered.append(standard)
    else:
        filtered = all_buckets

    return [StorageBucketItem(name=name) for name in sorted(filtered)]


@router.get(
    "/objects",
    response_model=list[StorageObjectItem],
    status_code=status.HTTP_200_OK,
    summary="List objects and prefixes in a bucket",
)
async def list_objects(
    bucket: str = Query(..., description="Target bucket name"),
    prefix: str = Query("", description="Folder prefix path"),
    storage_service: StorageService = Depends(get_storage_service),
    current_user: User = Depends(get_current_user),
) -> list[StorageObjectItem]:
    """List objects and directory prefixes within the selected bucket and prefix."""
    _validate_allowed_bucket(bucket)
    _validate_path_traversal(prefix, "prefix")
    _validate_not_reserved_media(bucket, prefix)

    items = storage_service.list_objects(bucket=bucket, prefix=prefix)
    settings = get_settings()
    if bucket == settings.S3_BUCKET_PLATFORM_ARTIFACTS:
        # Filter out any reserved media items from broad listings
        items = [
            item for item in items
            if not _is_reserved_media_path(item.get("key") or item.get("prefix") or "")
        ]
    return [StorageObjectItem.model_validate(item) for item in items]


@router.get(
    "/objects/metadata",
    response_model=StorageObjectMetadata,
    status_code=status.HTTP_200_OK,
    summary="Retrieve object metadata and size",
)
async def get_object_metadata(
    bucket: str = Query(..., description="Target bucket name"),
    key: str = Query(..., description="Object key"),
    storage_service: StorageService = Depends(get_storage_service),
    current_user: User = Depends(get_current_user),
) -> StorageObjectMetadata:
    """Retrieve size, MIME type, and cryptographic metadata for a specific storage object."""
    _validate_allowed_bucket(bucket)
    _validate_path_traversal(key, "key")
    _validate_not_reserved_media(bucket, key)

    meta = storage_service.get_object_metadata(bucket=bucket, key=key)
    return StorageObjectMetadata(
        bucket=meta["bucket"],
        key=meta["key"],
        size_bytes=meta["size_bytes"],
        content_type=meta.get("content_type", "application/octet-stream"),
        sha256=meta.get("sha256"),
        last_modified=meta.get("last_modified"),
    )
