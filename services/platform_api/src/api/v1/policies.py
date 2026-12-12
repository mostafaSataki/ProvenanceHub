"""FastAPI router for declarative AI governance policy evaluation."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, status

from services.platform_api.src.api.deps import get_current_user, get_policy_service
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.policy import (
    GovernancePolicySpec,
    PolicyEvaluationReport,
)
from services.platform_api.src.services.policy_service import PolicyService

router = APIRouter(tags=["Governance Policies"])


@router.get(
    "/policies/default",
    response_model=GovernancePolicySpec,
    status_code=status.HTTP_200_OK,
    summary="Get the default enterprise governance policy specification",
)
async def get_default_policy(
    current_user: User = Depends(get_current_user),
) -> GovernancePolicySpec:
    """Return the default GovernancePolicySpec used when no custom policy is supplied."""
    return GovernancePolicySpec()


@router.post(
    "/policies/evaluate/{model_version_id}",
    response_model=PolicyEvaluationReport,
    status_code=status.HTTP_200_OK,
    summary="Evaluate a model version against a declarative governance policy",
)
async def evaluate_policy(
    model_version_id: uuid.UUID,
    policy: GovernancePolicySpec = Body(default_factory=GovernancePolicySpec),
    service: PolicyService = Depends(get_policy_service),
    current_user: User = Depends(get_current_user),
) -> PolicyEvaluationReport:
    """Evaluate a ModelVersion against default or custom governance rules."""
    return await service.evaluate_model_version(
        model_version_id=model_version_id,
        policy=policy,
        current_user=current_user,
    )
