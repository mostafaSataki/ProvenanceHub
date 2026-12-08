"""Pydantic schemas for object storage browsing and metadata."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StorageBucketItem(BaseModel):
    """Storage bucket summary representation."""

    model_config = ConfigDict(from_attributes=True)

    name: str = Field(..., description="Unique name of the storage bucket")


class StorageObjectItem(BaseModel):
    """File or directory item in storage object listing."""

    model_config = ConfigDict(from_attributes=True)

    name: str = Field(..., description="Display name of the file or directory")
    key: str = Field(..., description="Full storage object key or prefix")
    bucket: str = Field(..., description="Bucket containing the object")
    size_bytes: int = Field(0, ge=0, description="Size of object in bytes (0 for directories)")
    is_directory: bool = Field(..., description="True if item represents a directory/prefix")
    is_prefix: bool = Field(False, description="Alias for is_directory")
    last_modified: datetime | str | None = Field(
        None, description="ISO timestamp of last modification"
    )

    @classmethod
    def model_validate(cls, obj: Any, *args: Any, **kwargs: Any) -> "StorageObjectItem":
        if isinstance(obj, dict):
            is_dir = bool(obj.get("is_directory") or obj.get("is_prefix") or str(obj.get("key", "")).endswith("/"))
            obj["is_directory"] = is_dir
            obj["is_prefix"] = is_dir
        return super().model_validate(obj, *args, **kwargs)


class StorageObjectMetadata(BaseModel):
    """Detailed metadata for a single stored object."""

    model_config = ConfigDict(from_attributes=True)

    bucket: str = Field(..., description="Storage bucket name")
    key: str = Field(..., description="Storage object key")
    size_bytes: int = Field(..., ge=0, description="Object size in bytes")
    content_type: str = Field("application/octet-stream", description="MIME content type")
    sha256: str | None = Field(None, description="SHA-256 hash if pre-computed or recorded")
    last_modified: datetime | str | None = Field(
        None, description="ISO timestamp of last modification"
    )
