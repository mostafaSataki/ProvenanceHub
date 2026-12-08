"""Pydantic schemas for Model and ModelVersion catalog entities."""

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from services.platform_api.src.models.enums import ModelLifecycleState

SEMVER_REGEX = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)

SHA256_REGEX = re.compile(r"^[a-fA-F0-9]{64}$")


def _sanitize_str(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        return v if v else None
    return v


class ModelCreate(BaseModel):
    """Payload to register a new Model in catalog."""

    model_config = ConfigDict(extra="ignore")

    project_id: uuid.UUID = Field(..., description="Target project ID")
    name: str = Field(..., min_length=1, max_length=128, description="Unique model name in project")
    description: str | None = Field(None, description="Detailed model description")
    model_card: str | None = Field(
        None, max_length=256000, description="Markdown-formatted Model Card / README content"
    )
    framework: str = Field(
        ..., min_length=1, max_length=64, description="ML framework (e.g. PyTorch, vLLM)"
    )
    architecture_family: str = Field(
        ..., min_length=1, max_length=128, description="Model architecture family (e.g. YOLO, Transformer, LayoutLM)"
    )
    architecture_class: str | None = Field(
        None, max_length=128, description="Specific architecture class (e.g. LayoutLMv3ForTokenClassification)"
    )
    model_variant: str | None = Field(
        None, max_length=128, description="Specific model variant (e.g. DocLayout-YOLO, YOLO11, Qwen2.5-7B)"
    )
    runtime_engine: str | None = Field(
        None, max_length=64, description="Runtime or serving engine (e.g. TensorRT, vLLM, Triton)"
    )
    model_format: str | None = Field(
        None, max_length=64, description="Model format (e.g. Safetensors, ONNX, PyTorch, GGUF)"
    )
    architecture: str | None = Field(
        None, max_length=128, description="Legacy architecture alias for backward compatibility"
    )
    parameter_count: int | None = Field(None, ge=0, description="Total parameter count")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Model name cannot be empty")
        return v

    @field_validator(
        "description",
        "architecture_class",
        "model_variant",
        "runtime_engine",
        "model_format",
        mode="before",
    )
    @classmethod
    def sanitize_optional_fields(cls, v: Any) -> str | None:
        return _sanitize_str(v)

    @field_validator("model_card", mode="before")
    @classmethod
    def sanitize_model_card(cls, v: Any) -> str | None:
        if v is None:
            return None
        if isinstance(v, str):
            return v.strip()
        return str(v)

    @field_validator("architecture_family", mode="before")
    @classmethod
    def sanitize_family(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v).strip()

    @model_validator(mode="before")
    @classmethod
    def resolve_architecture_fallback(cls, data: Any) -> Any:
        if isinstance(data, dict):
            arch_family = data.get("architecture_family")
            arch = data.get("architecture")
            if (not arch_family or (isinstance(arch_family, str) and not arch_family.strip())) and arch:
                data["architecture_family"] = str(arch).strip()
            if not data.get("architecture"):
                data["architecture"] = data.get("architecture_class") or data.get("architecture_family")
        return data

    @model_validator(mode="after")
    def validate_family_not_empty(self) -> "ModelCreate":
        if not self.architecture_family:
            raise ValueError("architecture_family cannot be empty")
        return self


class ModelUpdate(BaseModel):
    """Payload to update an existing Model."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(None, min_length=1, max_length=128, description="Updated model name")
    description: str | None = Field(None, description="Updated model description")
    model_card: str | None = Field(
        None, max_length=256000, description="Updated Markdown-formatted Model Card / README content"
    )
    framework: str | None = Field(None, min_length=1, max_length=64, description="Updated framework")
    architecture_family: str | None = Field(
        None, min_length=1, max_length=128, description="Updated architecture family"
    )
    architecture_class: str | None = Field(None, max_length=128, description="Updated architecture class")
    model_variant: str | None = Field(None, max_length=128, description="Updated model variant")
    runtime_engine: str | None = Field(None, max_length=64, description="Updated runtime engine")
    model_format: str | None = Field(None, max_length=64, description="Updated model format")
    architecture: str | None = Field(None, max_length=128, description="Legacy architecture alias")
    parameter_count: int | None = Field(None, ge=0, description="Updated parameter count")
    updated_at: datetime | None = Field(
        None, description="Timestamp of the model being edited for optimistic concurrency control"
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("Model name cannot be empty")
        return v

    @field_validator(
        "description",
        "architecture_class",
        "model_variant",
        "runtime_engine",
        "model_format",
        mode="before",
    )
    @classmethod
    def sanitize_optional_fields(cls, v: Any) -> str | None:
        return _sanitize_str(v)

    @field_validator("model_card", mode="before")
    @classmethod
    def sanitize_model_card(cls, v: Any) -> str | None:
        if v is None:
            return None
        if isinstance(v, str):
            return v.strip()
        return str(v)

    @field_validator("architecture_family", mode="before")
    @classmethod
    def sanitize_family(cls, v: Any) -> str | None:
        if v is None:
            return None
        trimmed = str(v).strip()
        return trimmed if trimmed else None

    @model_validator(mode="before")
    @classmethod
    def resolve_update_fallback(cls, data: Any) -> Any:
        if isinstance(data, dict):
            arch_family = data.get("architecture_family")
            arch = data.get("architecture")
            if (not arch_family or (isinstance(arch_family, str) and not arch_family.strip())) and arch:
                data["architecture_family"] = str(arch).strip()
        return data


class ModelRead(BaseModel):
    """Full Model representation returned by API."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    model_card: str | None = None
    framework: str
    architecture_family: str
    architecture_class: str | None = None
    model_variant: str | None = None
    runtime_engine: str | None = None
    model_format: str | None = None
    architecture: str | None = None
    parameter_count: int | None
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def ensure_architecture(self) -> "ModelRead":
        if not self.architecture:
            self.architecture = self.architecture_class or self.architecture_family
        return self


class ModelListItem(BaseModel):
    """Item in models list endpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None = None
    framework: str
    architecture_family: str
    architecture_class: str | None = None
    model_variant: str | None = None
    runtime_engine: str | None = None
    model_format: str | None = None
    architecture: str | None = None
    parameter_count: int | None = None
    owner_id: uuid.UUID | None = None
    created_at: datetime

    @model_validator(mode="after")
    def ensure_architecture(self) -> "ModelListItem":
        if not self.architecture:
            self.architecture = self.architecture_class or self.architecture_family
        return self


class ModelVersionCreate(BaseModel):
    """Payload to create a new ModelVersion."""

    model_config = ConfigDict(extra="ignore")

    version_tag: str = Field(..., min_length=1, max_length=64, description="Semantic version tag")
    bucket: str | None = Field(None, description="Storage bucket containing the artifact")
    key: str | None = Field(None, description="Object key or path within the storage bucket")
    storage_provider: str = Field(default="rustfs", description="Storage provider identifier")
    training_run_id: uuid.UUID | None = Field(None, description="Originating training run ID")
    base_model_version_id: uuid.UUID | None = Field(
        None, description="Base model version if fine-tuned"
    )
    quantization: str | None = Field(
        None, max_length=32, description="Quantization scheme (e.g. none, INT8, FP8)"
    )
    storage_uri: str | None = Field(
        None, min_length=5, max_length=512, description="Object storage URI (s3://...)"
    )
    weights_checksum_sha256: str | None = Field(
        None, description="64-character hex SHA-256 checksum of weights"
    )
    size_bytes: int | None = Field(None, ge=0, description="Total artifact size in bytes")
    parameters_count: int | None = Field(None, ge=0, description="Total parameter count")
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary metadata attributes"
    )

    @field_validator("version_tag")
    @classmethod
    def validate_version_tag(cls, v: str) -> str:
        v = v.strip()
        if not SEMVER_REGEX.match(v):
            raise ValueError(
                f"Version tag '{v}' is not a valid semantic version (e.g. 1.0.0, v1.2.3)"
            )
        return v

    @field_validator("weights_checksum_sha256")
    @classmethod
    def validate_checksum(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip().lower()
        if not SHA256_REGEX.match(v):
            raise ValueError("Checksum must be a valid 64-character hexadecimal SHA-256 hash")
        return v

    @field_validator("storage_uri")
    @classmethod
    def validate_storage_uri(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not (v.startswith("s3://") or v.startswith("file://")):
            raise ValueError("Storage URI must begin with s3:// or file://")
        return v

    @model_validator(mode="after")
    def validate_storage_spec(self) -> "ModelVersionCreate":
        if self.bucket and self.key:
            clean_bucket = self.bucket.strip().strip("/")
            clean_key = self.key.strip().lstrip("/")
            if not self.storage_uri:
                self.storage_uri = f"s3://{clean_bucket}/{clean_key}"
        elif not self.storage_uri:
            raise ValueError("Either ('bucket' and 'key') or 'storage_uri' must be provided.")
        return self


class ModelVersionRead(BaseModel):
    """Full ModelVersion representation returned by API."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    model_id: uuid.UUID
    version_tag: str
    training_run_id: uuid.UUID | None
    base_model_version_id: uuid.UUID | None
    quantization: str | None
    storage_provider: str = "rustfs"
    bucket: str | None = None
    object_key: str | None = None
    storage_uri: str
    weights_checksum_sha256: str | None = None
    size_bytes: int | None = None
    status: str = "READY"
    checksum_calculated_at: datetime | None = None
    error_message: str | None = None
    lifecycle_state: ModelLifecycleState
    is_frozen: bool
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("metadata_", "metadata"),
    )
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime | None = None


class ModelVersionStateUpdate(BaseModel):
    """Request payload to transition model version lifecycle state."""

    model_config = ConfigDict(extra="forbid")

    target_state: ModelLifecycleState = Field(..., description="Target lifecycle state")
    reason: str = Field(default="", description="Reason or justification for the state change")


class ModelVersionStateResponse(BaseModel):
    """Response after state transition."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lifecycle_state: ModelLifecycleState
    is_frozen: bool
    updated_at: datetime


class ModelVersionUpdate(BaseModel):
    """Request payload to update attributes of a model version (e.g. attach training run provenance)."""

    model_config = ConfigDict(extra="ignore")

    training_run_id: uuid.UUID | None = Field(None, description="Linked training run ID for provenance")


class ModelDownloadResponse(BaseModel):
    """Payload returning presigned download URL for model version weights."""

    model_config = ConfigDict(extra="ignore")

    download_url: str = Field("", description="Presigned S3 GET URL")
    storage_uri: str = Field(..., description="Canonical storage URI")
    filename: str = Field(..., description="Suggested filename for saving")
    expires_in: int = Field(3600, description="Validity duration in seconds")
    size_bytes: int | None = Field(None, description="Model file size in bytes")
    checksum_sha256: str | None = Field(None, description="SHA-256 integrity hash")


class ModelVersionSnapshot(BaseModel):
    """Summary snapshot of a model version for side-by-side comparison."""

    model_config = ConfigDict(from_attributes=True)

    model_version_id: uuid.UUID
    version_tag: str
    lifecycle_state: ModelLifecycleState
    quantization: str | None = None
    size_bytes: int | None = None
    weights_checksum_sha256: str | None = None
    git_repo_url: str | None = None
    git_commit_hash: str | None = None
    dataset_version_id: uuid.UUID | None = None
    dataset_commit_id: str | None = None
    base_model_version_id: uuid.UUID | None = None
    approval_decision: str | None = None
    hyperparameters: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)


class MetricDelta(BaseModel):
    """Difference between a metric in base and target model versions."""

    metric: str
    base_value: Any = None
    target_value: Any = None
    delta: float | None = None


class ProvenanceDiff(BaseModel):
    """Upstream provenance and artifact differences between two versions."""

    git_commit_changed: bool
    dataset_version_changed: bool
    base_model_changed: bool
    checksum_changed: bool
    quantization_changed: bool
    hyperparameter_diffs: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ModelVersionComparison(BaseModel):
    """Side-by-side comparison of two versions of the same model."""

    model_id: uuid.UUID
    model_name: str
    base: ModelVersionSnapshot
    target: ModelVersionSnapshot
    metric_deltas: list[MetricDelta] = Field(default_factory=list)
    provenance_diff: ProvenanceDiff

