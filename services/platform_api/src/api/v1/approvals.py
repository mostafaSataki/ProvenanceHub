"""FastAPI router for model approvals and promotions governance."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from services.platform_api.src.api.deps import get_approval_service, get_current_user
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.approval import (
    ApprovalDecisionCreate,
    ApprovalRead,
    ApprovalRequestCreate,
    PromotionCreate,
    PromotionRead,
)
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.services.approval_service import ApprovalService

router = APIRouter(tags=["Approvals & Promotions"])


@router.post(
    "/approvals",
    response_model=ApprovalRead,
    status_code=status.HTTP_201_CREATED,
    summary="Submit model version for formal approval",
)
async def request_approval(
    data: ApprovalRequestCreate,
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> ApprovalRead:
    """Submit a model version for approval review (enforces evaluation gate)."""
    approval = await service.request_approval(data, current_user)
    return ApprovalRead.model_validate(approval)


@router.get(
    "/approvals",
    response_model=PaginatedResponse[ApprovalRead],
    status_code=status.HTTP_200_OK,
    summary="List approvals",
)
async def list_approvals(
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[ApprovalRead]:
    """List all approval requests."""
    items, total = await service.list_approvals(offset=offset, limit=limit)
    return PaginatedResponse[ApprovalRead](
        items=[ApprovalRead.model_validate(a) for a in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(

    "/approvals/{id}",
    response_model=ApprovalRead,
    status_code=status.HTTP_200_OK,
    summary="Get approval details",
)
async def get_approval(
    id: uuid.UUID,
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> ApprovalRead:
    """Retrieve approval record details by ID."""
    approval = await service.get_approval(id)
    return ApprovalRead.model_validate(approval)


@router.get(
    "/models/{model_id}/versions/{version_id}/approval",
    response_model=ApprovalRead,
    status_code=status.HTTP_200_OK,
    summary="Get approval for a model version",
)
async def get_model_version_approval(
    model_id: uuid.UUID,
    version_id: uuid.UUID,
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> ApprovalRead:
    """Retrieve formal approval record attached to a model version."""
    approval = await service.get_approval_by_model_version(version_id)
    return ApprovalRead.model_validate(approval)


@router.post(
    "/approvals/{id}/decide",
    response_model=ApprovalRead,
    status_code=status.HTTP_200_OK,
    summary="Record formal approval or rejection decision",
)
async def decide_approval(
    id: uuid.UUID,
    data: ApprovalDecisionCreate,
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> ApprovalRead:
    """Authorize or reject a model version release (enforces APPROVER/ADMIN RBAC)."""
    approval = await service.decide_approval(id, data, current_user)
    return ApprovalRead.model_validate(approval)


@router.post(
    "/model-versions/{id}/promotions",
    response_model=PromotionRead,
    status_code=status.HTTP_201_CREATED,
    summary="Promote an approved model version",
)
async def promote_model(
    id: uuid.UUID,
    data: PromotionCreate,
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> PromotionRead:
    """Promote an approved model version to RELEASED or DEPLOYED stage."""
    promotion = await service.promote_model(id, data, current_user)
    return PromotionRead.model_validate(promotion)


@router.get(
    "/model-versions/{id}/promotions",
    response_model=PaginatedResponse[PromotionRead],
    status_code=status.HTTP_200_OK,
    summary="List promotion history for a model version",
)
async def list_model_version_promotions(
    id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100, description="Page limit"),
    offset: int = Query(0, ge=0, description="Page offset"),
    service: ApprovalService = Depends(get_approval_service),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[PromotionRead]:
    """Retrieve paginated promotion events for a model version."""
    items, total = await service.list_promotions(id, offset=offset, limit=limit)
    item_dtos = [PromotionRead.model_validate(item) for item in items]
    return PaginatedResponse[PromotionRead](
        items=item_dtos,
        total=total,
        limit=limit,
        offset=offset,
    )
