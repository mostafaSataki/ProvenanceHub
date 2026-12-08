"""Authorization service governing access and mutations to Model Cards and Media."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import EntityNotFoundError, ForbiddenError
from services.platform_api.src.models.enums import ProjectPermission, UserRole
from services.platform_api.src.models.model import Model
from services.platform_api.src.models.user import User
from services.platform_api.src.services.project_access_service import ProjectAccessService


class ModelCardAccessService:
    """Centralized authorization engine for Model Card and Media operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.project_access = ProjectAccessService(session)

    async def get_model_or_404(self, model_id: uuid.UUID) -> Model:
        """Fetch model by primary key or raise EntityNotFoundError."""
        model = await self.session.get(Model, model_id)
        if not model:
            raise EntityNotFoundError(f"Model with ID {model_id} does not exist.")
        return model

    async def require_view_access(self, model_id: uuid.UUID, user: User) -> Model:
        """Ensure user has read permission on the parent Model.

        Raises EntityNotFoundError if model does not exist or user has no project access,
        preventing enumeration of private models.
        """
        model = await self.get_model_or_404(model_id)

        # 1. Global Admin and Auditor have read access across all catalog models
        if user.role in (UserRole.ADMIN, UserRole.AUDITOR):
            return model

        # 2. Check project permission (primary team or project shares)
        perm = await self.project_access.get_user_permission(model.project_id, user)
        if perm is None:
            # Mask existence to unauthorized users
            raise EntityNotFoundError(f"Model with ID {model_id} does not exist.")

        return model

    async def require_edit_access(self, model_id: uuid.UUID, user: User) -> Model:
        """Ensure user has edit permission for the Model Card and its media attachments.

        Admins have full edit access.
        Non-admins require ML_ENGINEER role AND writable (CONTRIBUTOR or ADMIN) project access.
        """
        model = await self.require_view_access(model_id, user)

        # 1. Global Admin
        if user.role == UserRole.ADMIN:
            return model

        # 2. Global Auditor is strictly read-only
        if user.role == UserRole.AUDITOR:
            raise ForbiddenError("Auditors have read-only access and cannot edit Model Cards or media.")

        # 3. Non-admin must have the ML_ENGINEER role
        if user.role != UserRole.ML_ENGINEER:
            raise ForbiddenError(
                f"User with role '{user.role.value}' cannot edit Model Cards. ML_ENGINEER or ADMIN required."
            )

        # 4. Check writable project access
        perm = await self.project_access.get_user_permission(model.project_id, user)
        if perm in (ProjectPermission.CONTRIBUTOR, ProjectPermission.ADMIN):
            return model

        raise ForbiddenError(
            f"User has read-only '{perm.value if perm else 'none'}' permission on project {model.project_id}. Writable access required."
        )

    async def compute_capabilities(self, model: Model, user: User) -> dict[str, bool]:
        """Compute effective user capabilities on this model card for UI consumption."""
        if user.role == UserRole.ADMIN:
            return {
                "can_view": True,
                "can_upload": True,
                "can_delete": True,
                "can_edit_card": True,
            }

        perm = await self.project_access.get_user_permission(model.project_id, user)
        if perm is None and user.role != UserRole.AUDITOR:
            return {
                "can_view": False,
                "can_upload": False,
                "can_delete": False,
                "can_edit_card": False,
            }

        is_auditor = user.role == UserRole.AUDITOR
        is_writable = perm in (ProjectPermission.CONTRIBUTOR, ProjectPermission.ADMIN)
        is_ml_engineer = user.role == UserRole.ML_ENGINEER

        can_mutate = (not is_auditor) and is_ml_engineer and is_writable

        return {
            "can_view": True,
            "can_upload": can_mutate,
            "can_delete": can_mutate,
            "can_edit_card": can_mutate,
        }
