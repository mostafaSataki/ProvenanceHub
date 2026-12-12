"""API v1 router aggregator."""

from fastapi import APIRouter

from services.platform_api.src.api.v1.approvals import router as approvals_router
from services.platform_api.src.api.v1.audit import router as audit_router
from services.platform_api.src.api.v1.auth import router as auth_router
from services.platform_api.src.api.v1.backup import router as backup_router
from services.platform_api.src.api.v1.datasets import router as datasets_router
from services.platform_api.src.api.v1.evaluations import router as evaluations_router
from services.platform_api.src.api.v1.lineage import router as lineage_router
from services.platform_api.src.api.v1.me import router as me_router
from services.platform_api.src.api.v1.model_card_media import (
    router as model_card_media_router,
)
from services.platform_api.src.api.v1.models import router as models_router
from services.platform_api.src.api.v1.policies import router as policies_router
from services.platform_api.src.api.v1.projects import router as projects_router
from services.platform_api.src.api.v1.roles import router as roles_router
from services.platform_api.src.api.v1.runs import router as runs_router
from services.platform_api.src.api.v1.storage import router as storage_router
from services.platform_api.src.api.v1.taxonomies import router as taxonomies_router
from services.platform_api.src.api.v1.teams import router as teams_router
from services.platform_api.src.api.v1.telemetry import router as telemetry_router
from services.platform_api.src.api.v1.users import router as users_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth_router)
api_v1_router.include_router(me_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(roles_router)
api_v1_router.include_router(taxonomies_router)
api_v1_router.include_router(teams_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(models_router)
api_v1_router.include_router(model_card_media_router)
api_v1_router.include_router(datasets_router)
api_v1_router.include_router(runs_router)
api_v1_router.include_router(lineage_router)
api_v1_router.include_router(evaluations_router)
api_v1_router.include_router(approvals_router)
api_v1_router.include_router(policies_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(telemetry_router)
api_v1_router.include_router(backup_router)
api_v1_router.include_router(storage_router)

__all__ = ["api_v1_router"]
