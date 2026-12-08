"""Pydantic schemas for Dataset and DatasetVersion catalog entities."""

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

from services.platform_api.src.models.enums import DatasetLifecycleState

SEMVER_OR_TAG_REGEX = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

SHA256_REGEX = re.compile(r"^[a-fA-F0-9]{64}$")


class DatasetCreate(BaseModel):
    """Payload to register a new Dataset."""

    model_config = ConfigDict(extra="ignore")

    project_id: uuid.UUID = Field(..., description="Target project ID")
    name: str = Field(..., min_length=1, max_length=128, description="Dataset name")
    description: str | None = Field(None, description="Detailed dataset description")
    format: str = Field(
        ..., min_length=1, max_length=64, description="Dataset format (e.g. parquet, jsonl)"
    )
    lakefs_repo: str | None = Field(
        None, max_length=128, description="LakeFS repository namespace"
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Dataset name cannot be empty")
        return v

    @field_validator("format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        v = v.strip().lower()
        if not v:
            raise ValueError("Dataset format cannot be empty")
        return v


class DatasetRead(BaseModel):
    """Full Dataset representation returned by API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    format: str
    lakefs_repo: str | None = None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class DatasetListItem(BaseModel):
    """Item in datasets list endpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None = None
    format: str
    lakefs_repo: str | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime


class DatasetVersionCreate(BaseModel):
    """Payload to create a new DatasetVersion."""

    model_config = ConfigDict(extra="forbid")

    version_tag: str = Field(
        ..., min_length=1, max_length=64, description="Semantic version or release tag"
    )
    storage_uri: str = Field(
        ..., min_length=5, max_length=512, description="Storage URI (s3://... or file://...)"
    )
    checksum_sha256: str = Field(
        ..., description="64-character hex SHA-256 checksum of dataset archive/payload"
    )
    size_bytes: int = Field(..., gt=0, description="Total size in bytes")
    record_count: int | None = Field(None, ge=0, description="Total record or sample count")
    source_model_version_id: uuid.UUID | None = Field(
        None, description="Optional generator model version ID if dataset was synthetically generated"
    )
    generation_run_id: uuid.UUID | None = Field(
        None, description="Optional generation/synthesis run ID"
    )
    lakefs_repo: str | None = Field(
        None, max_length=128, description="LakeFS repository name if versioned in lakeFS"
    )
    lakefs_branch: str | None = Field(None, max_length=128, description="LakeFS branch name")
    lakefs_commit_id: str | None = Field(None, max_length=128, description="LakeFS commit hash")
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary metadata and statistics"
    )

    @field_validator("version_tag")
    @classmethod
    def validate_version_tag(cls, v: str) -> str:
        v = v.strip()
        if not SEMVER_OR_TAG_REGEX.match(v):
            raise ValueError(
                f"Version tag '{v}' must be a valid semantic version (e.g. 1.0.0, v1.0.0)"
            )
        return v

    @field_validator("checksum_sha256")
    @classmethod
    def validate_checksum(cls, v: str) -> str:
        v = v.strip().lower()
        if not SHA256_REGEX.match(v):
            raise ValueError("Checksum must be a valid 64-character hexadecimal SHA-256 hash")
        return v

    @field_validator("storage_uri")
    @classmethod
    def validate_storage_uri(cls, v: str) -> str:
        v = v.strip()
        if not (v.startswith("s3://") or v.startswith("file://")):
            raise ValueError("Storage URI must begin with s3:// or file://")
        return v


class DatasetVersionRead(BaseModel):
    """Full DatasetVersion representation returned by API."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    dataset_id: uuid.UUID
    version_tag: str
    storage_uri: str
    checksum_sha256: str
    size_bytes: int
    record_count: int | None
    source_model_version_id: uuid.UUID | None = None
    generation_run_id: uuid.UUID | None = None
    lakefs_repo: str | None
    lakefs_branch: str | None
    lakefs_commit_id: str | None
    lifecycle_state: DatasetLifecycleState
    is_frozen: bool
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("metadata_", "metadata"),
    )
    created_by: uuid.UUID
    created_at: datetime


class DatasetVersionStateUpdate(BaseModel):
    """Request payload to transition dataset version lifecycle state."""

    model_config = ConfigDict(extra="forbid")

    target_state: DatasetLifecycleState = Field(..., description="Target lifecycle state")
    reason: str = Field(default="", description="Reason or justification for state change")


class DatasetVersionStateResponse(BaseModel):
    """Response after state transition."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lifecycle_state: DatasetLifecycleState
    is_frozen: bool
    updated_at: datetime


class DatasetVersionLakeFSCreate(BaseModel):
    """Payload to create a DatasetVersion from an existing lakeFS commit.

    The storage_uri is deterministically resolved to ``lakefs://{lakefs_repo}/{lakefs_commit_id}``
    on the server side, so the client only provides the lakeFS coordinates.
    """

    model_config = ConfigDict(extra="forbid")

    version_tag: str = Field(
        ..., min_length=1, max_length=64, description="Semantic version or release tag"
    )
    lakefs_repo: str = Field(
        ..., min_length=1, max_length=128, description="lakeFS repository name"
    )
    lakefs_branch: str = Field(
        ..., min_length=1, max_length=128, description="lakeFS branch name (e.g. main)"
    )
    lakefs_commit_id: str = Field(
        ..., min_length=1, max_length=128, description="lakeFS commit SHA / identifier"
    )
    size_bytes: int = Field(..., ge=0, description="Total size in bytes")
    checksum_sha256: str | None = Field(
        None, description="Optional SHA-256 hex checksum; if absent commit ID is used for lineage"
    )
    record_count: int | None = Field(None, ge=0, description="Total record or sample count")
    source_model_version_id: uuid.UUID | None = Field(
        None, description="Optional generator model version ID if dataset was synthetically generated"
    )
    generation_run_id: uuid.UUID | None = Field(
        None, description="Optional generation/synthesis run ID"
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary metadata and statistics"
    )

    @field_validator("version_tag")
    @classmethod
    def validate_version_tag(cls, v: str) -> str:
        v = v.strip()
        if not SEMVER_OR_TAG_REGEX.match(v):
            raise ValueError(
                f"Version tag '{v}' must be a valid semantic version (e.g. 1.0.0, v1.0.0)"
            )
        return v

    @field_validator("checksum_sha256")
    @classmethod
    def validate_checksum(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip().lower()
        if not SHA256_REGEX.match(v):
            raise ValueError("Checksum must be a valid 64-character hexadecimal SHA-256 hash")
        return v


class PresignedUploadRequest(BaseModel):
    """Payload to request presigned upload URL for direct storage upload."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(..., min_length=1, max_length=255, description="File name (e.g. data.parquet)")
    version_tag: str = Field(..., min_length=1, max_length=64, description="Target version tag")
    content_type: str = Field(default="application/octet-stream", description="MIME content type")


class PresignedUploadResponse(BaseModel):
    """Response containing presigned PUT upload URL."""

    upload_url: str = Field(..., description="Presigned S3 PUT URL")
    storage_uri: str = Field(..., description="Canonical S3 URI (s3://bucket/key)")
    bucket: str = Field(..., description="Target S3 bucket")
    key: str = Field(..., description="S3 object key")
    expires_in: int = Field(default=3600, description="Expiration in seconds")


class PresignedDownloadResponse(BaseModel):
    """Response containing presigned GET download URL."""

    download_url: str = Field(..., description="Presigned S3 GET URL")
    storage_uri: str = Field(..., description="Canonical S3 URI")
    filename: str = Field(..., description="File basename")
    expires_in: int = Field(default=3600, description="Expiration in seconds")


class DatasetPreviewResponse(BaseModel):
    """Response containing schema and preview sample rows of a dataset version."""

    format: str = Field(..., description="Detected format (jsonl, parquet, csv, etc.)")
    columns: list[str] = Field(default_factory=list, description="Column names / keys")
    row_count_previewed: int = Field(..., description="Number of sample records returned")
    sample_records: list[dict[str, Any]] = Field(default_factory=list, description="Sample records")
    total_records_previewed: int = Field(default=0, description="Total records previewed (alias)")
    records: list[dict[str, Any]] = Field(default_factory=list, description="Records (frontend alias)")


class LakeFSBranchItem(BaseModel):
    """lakeFS branch descriptor."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Branch identifier / name")
    commit_id: str = Field(..., description="Head commit ID")
    is_default: bool = Field(default=False, description="Whether this is repository default branch")


class LakeFSBranchCreateRequest(BaseModel):
    """Request to create a zero-copy branch in lakeFS."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=128, description="New branch name")
    source: str = Field(default="main", min_length=1, max_length=128, description="Source branch to fork from")


class LakeFSObjectItem(BaseModel):
    """lakeFS object / file descriptor."""

    model_config = ConfigDict(extra="ignore")

    path: str = Field(..., description="Object relative path")
    path_type: str = Field(default="object", description="object or common_prefix")
    physical_address: str | None = Field(None, description="Underlying S3 physical path")
    checksum: str | None = Field(None, description="MD5 / SHA checksum")
    size_bytes: int | None = Field(None, description="Object size in bytes")
    mtime: int | None = Field(None, description="Last modification timestamp (unix epoch)")


class LakeFSDiffItem(BaseModel):
    """lakeFS diff change entry."""

    model_config = ConfigDict(extra="ignore")

    path: str = Field(..., description="Relative file path")
    path_type: str = Field(default="object", description="object or common_prefix")
    type: str = Field(..., description="added, removed, or changed")
    size_bytes: int | None = Field(None, description="File size if available")


class LakeFSCommitAndVersionRequest(BaseModel):
    """Payload to commit staged lakeFS changes and register DatasetVersion in ProvenanceHub."""

    model_config = ConfigDict(extra="forbid")

    branch: str = Field(default="main", description="Target lakeFS branch")
    commit_message: str = Field(..., min_length=1, max_length=512, description="Commit message")
    version_tag: str = Field(..., min_length=1, max_length=64, description="Semantic version tag")
    record_count: int | None = Field(None, ge=0, description="Clean sample count")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Custom metadata dictionary")

    @field_validator("version_tag")
    @classmethod
    def validate_version_tag(cls, v: str) -> str:
        v = v.strip()
        if not SEMVER_OR_TAG_REGEX.match(v):
            raise ValueError(
                f"Version tag '{v}' must be a valid semantic version (e.g. 1.0.0, v1.0.0)"
            )
        return v

