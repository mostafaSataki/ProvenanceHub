"""Pydantic schemas for Task Type and Taxonomy Management."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskTypeBase(BaseModel):
    """Base schema for task type attributes."""

    name: str = Field(..., min_length=2, max_length=128, description="Display name of the task")
    category: str = Field(..., min_length=2, max_length=64, description="Category grouping (e.g. ocr, computer-vision, nlp, audio, tabular)")
    description: str = Field(default="", max_length=512, description="Short technical description of the task")
    icon_type: str = Field(default="generic", max_length=64, description="Icon identifier for frontend rendering")
    sort_order: int = Field(default=0, ge=0, description="Display sort order weight")
    is_active: bool = Field(default=True, description="Whether the task type is active for selection")


class TaskTypeCreate(TaskTypeBase):
    """Schema for registering a new custom task type."""

    slug: str = Field(
        ...,
        min_length=2,
        max_length=64,
        description="Unique identifier slug (e.g. ocr, layout-analysis)",
    )

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", cleaned):
            raise ValueError(
                "Task slug must contain only lowercase alphanumeric characters and single hyphens (e.g., 'document-parsing')."
            )
        return cleaned


class TaskTypeUpdate(BaseModel):
    """Schema for updating an existing task type."""

    name: str | None = Field(default=None, min_length=2, max_length=128)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    description: str | None = Field(default=None, max_length=512)
    icon_type: str | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)


class TaskTypeRead(TaskTypeBase):
    """Schema for reading a task type."""

    id: uuid.UUID
    slug: str
    is_builtin: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TaxonomyCategoryGroup(BaseModel):
    """Grouped taxonomy category with member tasks."""

    category: str
    label: str
    tasks: list[TaskTypeRead]


class ArchitectureFamilyBase(BaseModel):
    """Base schema for architecture family attributes."""

    name: str = Field(..., min_length=2, max_length=128, description="Display name / Family name (e.g. YOLO, TrOCR, Transformer)")
    category: str = Field(default="general", max_length=64, description="High-level category (e.g. computer-vision, ocr, nlp, audio)")
    description: str = Field(default="", max_length=512, description="Technical description of the architecture family")
    default_framework: str = Field(default="PyTorch", max_length=64, description="Default primary framework (e.g. PyTorch, HuggingFace)")
    supported_tasks: list[str] = Field(default_factory=list, description="Recommended/supported task type slugs")
    architecture_classes: list[str] = Field(default_factory=list, description="Associated Python/HF model classes")
    sort_order: int = Field(default=0, ge=0, description="Display sort order weight")
    is_active: bool = Field(default=True, description="Whether the architecture family is active for selection")


class ArchitectureFamilyCreate(ArchitectureFamilyBase):
    """Schema for registering a new custom architecture family."""

    slug: str = Field(
        ...,
        min_length=2,
        max_length=64,
        description="Unique identifier slug (e.g. trocr, yolo, vision-transformer)",
    )

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", cleaned):
            raise ValueError(
                "Architecture family slug must contain only lowercase alphanumeric characters and single hyphens."
            )
        return cleaned


class ArchitectureFamilyUpdate(BaseModel):
    """Schema for updating an existing architecture family."""

    name: str | None = Field(default=None, min_length=2, max_length=128)
    category: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=512)
    default_framework: str | None = Field(default=None, max_length=64)
    supported_tasks: list[str] | None = Field(default=None)
    architecture_classes: list[str] | None = Field(default=None)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)


class ArchitectureFamilyRead(ArchitectureFamilyBase):
    """Schema for reading an architecture family."""

    id: uuid.UUID
    slug: str
    is_builtin: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TaxonomyCategoryBase(BaseModel):
    """Base schema for domain/category attributes."""

    name: str = Field(..., min_length=2, max_length=128, description="Display name of the category / domain")
    description: str = Field(default="", max_length=512, description="Description of the category domain")
    color: str = Field(default="#3b82f6", max_length=32, description="Theme accent color hex code")
    bg_color: str = Field(default="rgba(59, 130, 246, 0.12)", max_length=64, description="CSS background color")
    icon_type: str = Field(default="layers", max_length=64, description="Icon identifier for frontend rendering")
    sort_order: int = Field(default=0, ge=0, description="Display sort order weight")
    is_active: bool = Field(default=True, description="Whether the category is active")


class TaxonomyCategoryCreate(TaxonomyCategoryBase):
    """Schema for registering a new category / domain."""

    slug: str = Field(
        ...,
        min_length=2,
        max_length=64,
        description="Unique identifier slug (e.g. ocr, computer-vision, nlp)",
    )

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", cleaned):
            raise ValueError(
                "Category slug must contain only lowercase alphanumeric characters and single hyphens."
            )
        return cleaned


class TaxonomyCategoryUpdate(BaseModel):
    """Schema for updating an existing category."""

    name: str | None = Field(default=None, min_length=2, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    color: str | None = Field(default=None, max_length=32)
    bg_color: str | None = Field(default=None, max_length=64)
    icon_type: str | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)


class TaxonomyCategoryRead(TaxonomyCategoryBase):
    """Schema for reading a category."""

    id: uuid.UUID
    slug: str
    is_builtin: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FrameworkTaxonomyBase(BaseModel):
    """Base schema for ML framework attributes."""

    name: str = Field(..., min_length=2, max_length=128, description="Display name of the framework (e.g. PyTorch, HuggingFace)")
    description: str = Field(default="", max_length=512, description="Short description of the framework")
    website_url: str = Field(default="", max_length=256, description="Documentation or project URL")
    color: str = Field(default="#3b82f6", max_length=32, description="Accent color hex code")
    icon_type: str = Field(default="cpu", max_length=64, description="Icon identifier for frontend rendering")
    sort_order: int = Field(default=0, ge=0, description="Display sort order weight")
    is_active: bool = Field(default=True, description="Whether the framework is active for selection")


class FrameworkTaxonomyCreate(FrameworkTaxonomyBase):
    """Schema for registering a new framework."""

    slug: str = Field(
        ...,
        min_length=2,
        max_length=64,
        description="Unique identifier slug (e.g. pytorch, huggingface, onnx)",
    )

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", cleaned):
            raise ValueError(
                "Framework slug must contain only lowercase alphanumeric characters and single hyphens."
            )
        return cleaned


class FrameworkTaxonomyUpdate(BaseModel):
    """Schema for updating an existing framework."""

    name: str | None = Field(default=None, min_length=2, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    website_url: str | None = Field(default=None, max_length=256)
    color: str | None = Field(default=None, max_length=32)
    icon_type: str | None = Field(default=None, max_length=64)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = Field(default=None)


class FrameworkTaxonomyRead(FrameworkTaxonomyBase):
    """Schema for reading a framework."""

    id: uuid.UUID
    slug: str
    is_builtin: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


