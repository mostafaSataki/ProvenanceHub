"""FastAPI router for TrainingRun tracking and MLflow integration endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_training_run_service
from services.platform_api.src.models.enums import RunStatus
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.run import (
    RunArtifactLog,
    RunMetricLog,
    RunMockDataSeed,
    RunStatusUpdate,
    TrainingRunCreate,
    TrainingRunRead,
)
from services.platform_api.src.services.training_run_service import TrainingRunService

router = APIRouter(tags=["Training Runs & Experiments"])


@router.post(
    "/runs",
    response_model=TrainingRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register and initialize a new training run",
)
async def create_training_run(
    data: TrainingRunCreate,
    service: TrainingRunService = Depends(get_training_run_service),
    current_user: User = Depends(get_current_user),
) -> TrainingRunRead:
    """Create a new training run, register MLflow run, and sync initial parameters."""
    run = await service.create_run(data, current_user)
    return TrainingRunRead.model_validate(run)


@router.get(
    "/runs",
    response_model=PaginatedResponse[TrainingRunRead],
    status_code=status.HTTP_200_OK,
    summary="List all training runs across experiments",
)
async def list_all_runs(
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    run_status: RunStatus | None = Query(None, alias="status", description="Filter by status"),
    service: TrainingRunService = Depends(get_training_run_service),
    _: User = Depends(get_current_user),
) -> PaginatedResponse[TrainingRunRead]:
    """Retrieve paginated training runs across all experiments."""
    items, total = await service.list_all_runs(offset=offset, limit=limit, status=run_status)
    return PaginatedResponse[TrainingRunRead](
        items=[TrainingRunRead.model_validate(r) for r in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(

    "/runs/{id}",
    response_model=TrainingRunRead,
    status_code=status.HTTP_200_OK,
    summary="Get training run details by ID",
)
async def get_training_run(
    id: uuid.UUID,
    service: TrainingRunService = Depends(get_training_run_service),
    current_user: User = Depends(get_current_user),
) -> TrainingRunRead:
    """Retrieve detailed state of a training run by its UUID."""
    run = await service.get_run(id, current_user=current_user)
    return TrainingRunRead.model_validate(run)


@router.get(
    "/experiments/{experiment_id}/runs",
    response_model=PaginatedResponse[TrainingRunRead],
    status_code=status.HTTP_200_OK,
    summary="List training runs for an experiment",
)
async def list_experiment_runs(
    experiment_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    run_status: RunStatus | None = Query(None, alias="status", description="Filter by status"),
    service: TrainingRunService = Depends(get_training_run_service),
    _: User = Depends(get_current_user),
) -> PaginatedResponse[TrainingRunRead]:
    """Retrieve paginated training runs under a specific experiment."""
    items, total = await service.list_runs(
        experiment_id=experiment_id, offset=offset, limit=limit, status=run_status
    )
    return PaginatedResponse[TrainingRunRead](
        items=[TrainingRunRead.model_validate(r) for r in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/runs/{id}/metrics",
    response_model=TrainingRunRead,
    status_code=status.HTTP_200_OK,
    summary="Log numeric metrics to training run and MLflow",
)
async def log_run_metrics(
    id: uuid.UUID,
    data: RunMetricLog,
    service: TrainingRunService = Depends(get_training_run_service),
    current_user: User = Depends(get_current_user),
) -> TrainingRunRead:
    """Append metrics to a training run, transitioning to RUNNING if PENDING."""
    run = await service.log_metrics(id, data, current_user)
    return TrainingRunRead.model_validate(run)


@router.post(
    "/runs/{id}/artifacts",
    response_model=TrainingRunRead,
    status_code=status.HTTP_200_OK,
    summary="Log artifact storage reference to training run and MLflow",
)
async def log_run_artifact(
    id: uuid.UUID,
    data: RunArtifactLog,
    service: TrainingRunService = Depends(get_training_run_service),
    current_user: User = Depends(get_current_user),
) -> TrainingRunRead:
    """Record artifact storage location tags in MLflow and training run config."""
    run = await service.log_artifact(id, data, current_user)
    return TrainingRunRead.model_validate(run)


@router.patch(
    "/runs/{id}/status",
    response_model=TrainingRunRead,
    status_code=status.HTTP_200_OK,
    summary="Update training run lifecycle status and sync to MLflow",
)
async def update_run_status(
    id: uuid.UUID,
    data: RunStatusUpdate,
    service: TrainingRunService = Depends(get_training_run_service),
    current_user: User = Depends(get_current_user),
) -> TrainingRunRead:
    """Update status (RUNNING, COMPLETED, FAILED, KILLED). Preserves terminal runs."""
    run = await service.update_run_status(id, data, current_user)
    return TrainingRunRead.model_validate(run)


@router.post(
    "/runs/{id}/mock-data",
    response_model=TrainingRunRead,
    status_code=status.HTTP_200_OK,
    summary="Generate realistic fake training metrics, telemetry and status for demo/testing",
)
async def generate_mock_data(
    id: uuid.UUID,
    data: RunMockDataSeed = RunMockDataSeed(),
    service: TrainingRunService = Depends(get_training_run_service),
    current_user: User = Depends(get_current_user),
) -> TrainingRunRead:
    """Populate realistic fake telemetry, convergence curves, and hardware stats for a training run."""
    run = await service.seed_mock_data(
        run_id=id,
        current_user=current_user,
        status=data.status,
        reset_empty=data.reset_empty,
    )
    return TrainingRunRead.model_validate(run)

