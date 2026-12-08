"""Telemetry, SDK failure tracking, and storage metric endpoints."""

import time
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from services.platform_api.src.api.deps import get_current_user
from services.platform_api.src.core.metrics import (
    get_metrics_registry,
    record_sdk_failure,
    set_storage_usage,
)
from services.platform_api.src.models.user import User

router = APIRouter(prefix="/telemetry", tags=["Telemetry & Observability"])


class SDKFailureReport(BaseModel):
    """Payload sent by SDK when client-side errors or connection drops occur."""

    error_class: str = Field(
        ..., description="Exception class or category (e.g. APIConnectionError, Timeout)"
    )
    endpoint: str = Field(..., description="Target API endpoint that failed")
    method: str = Field(default="POST", description="HTTP method")
    detail: str | None = Field(default=None, description="Optional sanitized error message")
    client_version: str | None = Field(default="0.1.0", description="Version of provenance_hub SDK")


class SDKFailureResponse(BaseModel):
    """Acknowledgment of recorded telemetry event."""

    status: str = "recorded"
    recorded_at: float


class StorageMetricsUpdate(BaseModel):
    """Storage space reported per bucket in bytes."""

    buckets: dict[str, int] = Field(
        ...,
        description="Map of bucket names to size in bytes",
        examples=[{"platform-artifacts": 104857600, "datasets": 524288000}],
    )


@router.post(
    "/sdk-failure",
    response_model=SDKFailureResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Report client-side SDK error or connection failure",
)
async def report_sdk_failure(report: SDKFailureReport) -> SDKFailureResponse:
    """Record an SDK error event into provenancehub_sdk_failures_total metric."""
    record_sdk_failure(error_class=report.error_class, endpoint=report.endpoint)
    return SDKFailureResponse(status="recorded", recorded_at=time.time())


@router.post(
    "/storage-stats",
    status_code=status.HTTP_200_OK,
    summary="Update S3/RustFS bucket storage gauges",
)
async def update_storage_stats(update: StorageMetricsUpdate) -> dict[str, Any]:
    """Update Prometheus gauge provenancehub_storage_usage_bytes for each bucket."""
    for bucket_name, size_bytes in update.buckets.items():
        set_storage_usage(bucket=bucket_name, size_bytes=size_bytes)
    return {"status": "updated", "updated_buckets": list(update.buckets.keys())}


@router.get(
    "/storage-stats",
    status_code=status.HTTP_200_OK,
    summary="Retrieve current storage metrics per bucket",
)
async def get_storage_stats(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return currently recorded storage metric values."""
    reg = get_metrics_registry()
    storage_gauge = reg.storage_usage
    results: dict[str, float] = {}
    with storage_gauge._lock:
        for label_tuple, val in storage_gauge._values.items():
            bucket = label_tuple[0] if label_tuple else "default"
            results[bucket] = val
    return {"storage_usage_bytes": results}
