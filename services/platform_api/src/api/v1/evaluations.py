"""FastAPI router for model evaluations and quality gate endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_current_user, get_evaluation_service
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.schemas.evaluation import (
    EvaluationCreate,
    EvaluationListItem,
    EvaluationRead,
)
from services.platform_api.src.services.evaluation_service import EvaluationService

router = APIRouter(tags=["Evaluations"])


@router.post(
    "/evaluations",
    response_model=EvaluationRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register and run model evaluation",
)
async def create_evaluation(
    data: EvaluationCreate,
    service: EvaluationService = Depends(get_evaluation_service),
    current_user: User = Depends(get_current_user),
) -> EvaluationRead:
    """Create a quality gate evaluation for a model version with automated threshold verification."""
    evaluation = await service.create_evaluation(data, current_user)
    return EvaluationRead.model_validate(evaluation)


@router.get(
    "/evaluations/{id}",
    response_model=EvaluationRead,
    status_code=status.HTTP_200_OK,
    summary="Get evaluation details",
)
async def get_evaluation(
    id: uuid.UUID,
    service: EvaluationService = Depends(get_evaluation_service),
    current_user: User = Depends(get_current_user),
) -> EvaluationRead:
    """Fetch evaluation run details by ID."""
    evaluation = await service.get_evaluation(id, current_user=current_user)
    return EvaluationRead.model_validate(evaluation)


@router.get(
    "/models/{model_id}/versions/{version_id}/evaluations",
    response_model=PaginatedResponse[EvaluationListItem],
    status_code=status.HTTP_200_OK,
    summary="List evaluations for a model version",
)
async def list_model_version_evaluations(
    model_id: uuid.UUID,
    version_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: EvaluationService = Depends(get_evaluation_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[EvaluationListItem]:
    """Retrieve paginated list of evaluations associated with a model version."""
    items, total = await service.list_evaluations(version_id, offset=offset, limit=limit)
    item_dtos = [EvaluationListItem.model_validate(item) for item in items]
    return PaginatedResponse[EvaluationListItem](
        items=item_dtos,
        total=total,
        limit=limit,
        offset=offset,
    )
