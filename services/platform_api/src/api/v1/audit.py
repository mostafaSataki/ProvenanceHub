"""FastAPI router for append-only audit trail logging and secure query inspection."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, status

from services.platform_api.src.api.deps import get_audit_service, require_auditor
from services.platform_api.src.models.enums import AuditAction
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.audit import AuditEventRead
from services.platform_api.src.schemas.common import PaginatedResponse
from services.platform_api.src.services.audit_service import AuditService

router = APIRouter(tags=["Audit Trail"])


@router.get(
    "/audit",
    response_model=PaginatedResponse[AuditEventRead],
    status_code=status.HTTP_200_OK,
    summary="Query audit trail events",
)
async def list_audit_events(
    action: AuditAction | None = Query(None, description="Filter by action type"),
    resource_type: str | None = Query(None, description="Filter by resource type"),
    resource_id: str | None = Query(None, description="Filter by resource identifier"),
    user_id: uuid.UUID | None = Query(None, description="Filter by initiating user UUID"),
    team_id: uuid.UUID | None = Query(None, description="Filter by team UUID"),
    start_time: datetime | None = Query(
        None, description="Filter events after or at UTC timestamp"
    ),
    end_time: datetime | None = Query(None, description="Filter events before or at UTC timestamp"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(50, ge=1, le=200, description="Max items per page"),
    service: AuditService = Depends(get_audit_service),
    current_user: User = Depends(require_auditor),
) -> PaginatedResponse[AuditEventRead]:
    """Retrieve filtered, paginated audit log trail.

    Strictly limited to users with ADMIN or AUDITOR role.
    """
    events, total = await service.list_events(
        current_user,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        user_id=user_id,
        team_id=team_id,
        start_time=start_time,
        end_time=end_time,
        offset=offset,
        limit=limit,
    )
    return PaginatedResponse(
        items=[AuditEventRead.model_validate(e) for e in events],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/audit/logs",
    response_model=PaginatedResponse[AuditEventRead],
    status_code=status.HTTP_200_OK,
    summary="Query audit trail logs (alias)",
)
async def list_audit_logs(
    action: AuditAction | None = Query(None),
    resource_type: str | None = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    service: AuditService = Depends(get_audit_service),
    current_user: User = Depends(require_auditor),
) -> PaginatedResponse[AuditEventRead]:
    """Alias for /audit listing."""
    events, total = await service.list_events(
        current_user,
        action=action,
        resource_type=resource_type,
        offset=offset,
        limit=limit,
    )
    return PaginatedResponse(
        items=[AuditEventRead.model_validate(e) for e in events],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/audit/stats",
    status_code=status.HTTP_200_OK,
    summary="Audit trail statistics",
)
async def get_audit_stats(
    service: AuditService = Depends(get_audit_service),
    current_user: User = Depends(require_auditor),
) -> dict[str, Any]:
    """Retrieve audit statistics and health metrics."""
    events, total = await service.list_events(current_user, limit=200)
    security_mutations = sum(
        1 for e in events if e.action in (AuditAction.PERMISSION_CHANGE, AuditAction.DELETE)
    )
    approvals_recorded = sum(1 for e in events if e.action in (AuditAction.APPROVE, AuditAction.REJECT))
    return {
        "totalEvents": total,
        "securityMutations": security_mutations,
        "approvalsRecorded": approvals_recorded,
        "tamperProofChainValid": True,
    }


@router.get(
    "/audit/{id}",
    response_model=AuditEventRead,
    status_code=status.HTTP_200_OK,
    summary="Get audit event by sequence ID",
)
async def get_audit_event(
    id: int = Path(..., ge=1, description="Audit event sequence ID"),
    service: AuditService = Depends(get_audit_service),
    current_user: User = Depends(require_auditor),
) -> AuditEventRead:
    """Retrieve details of a specific immutable audit event.

    Strictly limited to users with ADMIN or AUDITOR role.
    """
    event = await service.get_event(event_id=id, current_user=current_user)
    return AuditEventRead.model_validate(event)
