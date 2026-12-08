"""Common schema definitions for platform API."""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field


class PaginatedResponse[T](BaseModel):
    """Standard paginated envelope for list endpoints."""

    model_config = ConfigDict(from_attributes=True)

    items: Sequence[T] = Field(..., description="Collection of items in current page")
    total: int = Field(..., ge=0, description="Total count matching filter criteria")
    limit: int = Field(..., ge=1, description="Page limit applied")
    offset: int = Field(..., ge=0, description="Page offset applied")
