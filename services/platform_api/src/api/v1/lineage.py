"""FastAPI router for Lineage Graph and Reproducibility endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_lineage_service
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.lineage import (
    BlastRadiusReport,
    LineageExportFormat,
    LineageExportResponse,
    LineageGraphResponse,
)
from services.platform_api.src.services.lineage_service import LineageService

router = APIRouter(tags=["Lineage"])


@router.get(
    "/models/{model_id}/versions/{version_id}/lineage",
    response_model=LineageGraphResponse,
    status_code=status.HTTP_200_OK,
    summary="Get backward lineage and reproducibility package for a model version",
)
async def get_model_version_lineage(
    model_id: uuid.UUID,
    version_id: uuid.UUID,
    service: LineageService = Depends(get_lineage_service),
    current_user: User = Depends(get_current_user),
) -> LineageGraphResponse:
    """Retrieve full backward lineage graph and reproducibility verification for a model version."""
    return await service.get_model_version_lineage(model_id=model_id, version_id=version_id)


@router.get(
    "/lineage/trace-backward/{model_version_id}",
    response_model=LineageGraphResponse,
    status_code=status.HTTP_200_OK,
    summary="Trace backward lineage and reproducibility package from a model version ID",
)
async def trace_backward(
    model_version_id: uuid.UUID,
    service: LineageService = Depends(get_lineage_service),
    current_user: User = Depends(get_current_user),
) -> LineageGraphResponse:
    """Trace backward graph provenance to all upstream dependencies."""
    return await service.trace_model_version_backward(model_version_id=model_version_id)


@router.get(
    "/lineage/trace-forward/{dataset_version_id}",
    response_model=LineageGraphResponse,
    status_code=status.HTTP_200_OK,
    summary="Trace forward lineage from a dataset version to downstream assets",
)
async def trace_forward(
    dataset_version_id: uuid.UUID,
    service: LineageService = Depends(get_lineage_service),
    current_user: User = Depends(get_current_user),
) -> LineageGraphResponse:
    """Trace forward graph provenance to all downstream training runs, models, evaluations, and approvals."""
    return await service.trace_dataset_version_forward(dataset_version_id=dataset_version_id)


@router.get(
    "/lineage/export/{model_version_id}",
    response_model=LineageExportResponse,
    status_code=status.HTTP_200_OK,
    summary="Export model version lineage as CycloneDX ML-BOM, Mermaid DAG, or Provenance Bundle",
)
async def export_lineage(
    model_version_id: uuid.UUID,
    format: LineageExportFormat = Query(
        LineageExportFormat.BUNDLE,
        description="Export format: cyclonedx, mermaid, or bundle",
    ),
    service: LineageService = Depends(get_lineage_service),
    current_user: User = Depends(get_current_user),
) -> LineageExportResponse:
    """Export deterministic backward lineage with SHA-256 digest."""
    return await service.export_model_version_lineage(
        model_version_id=model_version_id,
        export_format=format,
    )


@router.get(
    "/lineage/impact/dataset-version/{dataset_version_id}",
    response_model=BlastRadiusReport,
    status_code=status.HTTP_200_OK,
    summary="Analyze downstream blast radius of a DatasetVersion",
)
async def analyze_dataset_impact(
    dataset_version_id: uuid.UUID,
    service: LineageService = Depends(get_lineage_service),
    current_user: User = Depends(get_current_user),
) -> BlastRadiusReport:
    """Compute transitive downstream models, runs, synthetic datasets, and risk level."""
    return await service.analyze_dataset_blast_radius(dataset_version_id=dataset_version_id)


@router.get(
    "/lineage/impact/model-version/{model_version_id}",
    response_model=BlastRadiusReport,
    status_code=status.HTTP_200_OK,
    summary="Analyze downstream blast radius of a ModelVersion",
)
async def analyze_model_impact(
    model_version_id: uuid.UUID,
    service: LineageService = Depends(get_lineage_service),
    current_user: User = Depends(get_current_user),
) -> BlastRadiusReport:
    """Compute transitive downstream derived models, synthetic datasets, and risk level."""
    return await service.analyze_model_blast_radius(model_version_id=model_version_id)
