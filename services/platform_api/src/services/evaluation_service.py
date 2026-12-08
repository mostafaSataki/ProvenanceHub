"""Evaluation service orchestrating model quality gate evaluations and threshold checks."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import AuthorizationError, EntityNotFoundError
from services.platform_api.src.core.security.rbac import Action, enforce_role_permission
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import (
    AuditAction,
    EvaluationStatus,
    ModelLifecycleState,
    UserRole,
)
from services.platform_api.src.models.evaluation import Evaluation
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.dataset_repository import DatasetVersionRepository
from services.platform_api.src.repositories.evaluation_repository import EvaluationRepository
from services.platform_api.src.repositories.model_repository import (
    ModelRepository,
    ModelVersionRepository,
)
from services.platform_api.src.schemas.evaluation import EvaluationCreate


class EvaluationService:
    """Service managing model evaluations and automated quality gate threshold checking."""

    def __init__(
        self,
        session: AsyncSession,
        eval_repo: EvaluationRepository | None = None,
        version_repo: ModelVersionRepository | None = None,
        dataset_version_repo: DatasetVersionRepository | None = None,
        model_repo: ModelRepository | None = None,
    ) -> None:
        self.session = session
        self.eval_repo = eval_repo or EvaluationRepository(session)
        self.version_repo = version_repo or ModelVersionRepository(session)
        self.dataset_version_repo = dataset_version_repo or DatasetVersionRepository(session)
        self.model_repo = model_repo or ModelRepository(session)

    @staticmethod
    def check_thresholds(
        metrics: dict[str, Any],
        thresholds: dict[str, Any],
    ) -> EvaluationStatus:
        """Evaluate computed metrics against defined acceptance thresholds.

        Rules:
        - If thresholds is empty, evaluation passes if metrics exist.
        - For dictionary threshold {'min': X, 'max': Y}, checks bounds.
        - For scalar thresholds:
            - Metrics starting with or matching loss/error/latency/perplexity: metric <= threshold
            - Quality metrics (accuracy, f1, bleu, etc.): metric >= threshold
        """
        if not thresholds:
            return EvaluationStatus.PASSED

        for metric_name, threshold_val in thresholds.items():
            if metric_name not in metrics:
                # Required threshold metric missing in computed metrics
                return EvaluationStatus.FAILED

            raw_val = metrics[metric_name]
            try:
                computed = float(raw_val)
            except (ValueError, TypeError):
                if raw_val != threshold_val:
                    return EvaluationStatus.FAILED
                continue

            if isinstance(threshold_val, dict):
                if "min" in threshold_val:
                    try:
                        if computed < float(threshold_val["min"]):
                            return EvaluationStatus.FAILED
                    except (ValueError, TypeError):
                        return EvaluationStatus.FAILED
                if "max" in threshold_val:
                    try:
                        if computed > float(threshold_val["max"]):
                            return EvaluationStatus.FAILED
                    except (ValueError, TypeError):
                        return EvaluationStatus.FAILED
            elif isinstance(threshold_val, (int, float, str)):
                try:
                    target = float(threshold_val)
                except (ValueError, TypeError):
                    if str(raw_val) != str(threshold_val):
                        return EvaluationStatus.FAILED
                    continue

                name_lower = metric_name.lower()
                if (
                    name_lower.startswith("max_")
                    or "loss" in name_lower
                    or "error" in name_lower
                    or "latency" in name_lower
                    or "perplexity" in name_lower
                    or "cost" in name_lower
                ):
                    # Lower is better
                    if computed > target:
                        return EvaluationStatus.FAILED
                else:
                    # Higher is better
                    if computed < target:
                        return EvaluationStatus.FAILED

        return EvaluationStatus.PASSED

    async def create_evaluation(
        self,
        data: EvaluationCreate,
        current_user: User,
    ) -> Evaluation:
        """Register and execute an evaluation run against a model version."""
        enforce_role_permission(current_user, Action.CREATE_EVALUATION)

        model_version = await self.version_repo.get_by_id(data.model_version_id)
        if not model_version:
            raise EntityNotFoundError(
                f"ModelVersion with ID {data.model_version_id} does not exist."
            )

        if current_user.role != UserRole.ADMIN:
            model = await self.model_repo.get_by_id(model_version.model_id)
            if model:
                is_member = await self.model_repo.is_user_team_member(
                    model.project_id, current_user.id
                )
                if not is_member:
                    raise AuthorizationError(
                        f"User {current_user.id} is not a member of the team owning project {model.project_id}."
                    )

        dataset_version = await self.dataset_version_repo.get_by_id(data.eval_dataset_version_id)
        if not dataset_version:
            raise EntityNotFoundError(
                f"DatasetVersion with ID {data.eval_dataset_version_id} does not exist."
            )

        # Automated threshold check
        eval_status = self.check_thresholds(data.metrics, data.thresholds)

        evaluation = Evaluation(
            model_version_id=data.model_version_id,
            eval_dataset_version_id=data.eval_dataset_version_id,
            evaluator_id=current_user.id,
            eval_type=data.eval_type,
            metrics=data.metrics,
            thresholds=data.thresholds,
            status=eval_status,
            report_artifact_uri=data.report_artifact_uri,
        )
        self.session.add(evaluation)

        # If evaluation passed and model is in TRAINED state, transition to EVALUATED
        if (
            eval_status == EvaluationStatus.PASSED
            and model_version.lifecycle_state == ModelLifecycleState.TRAINED
        ):
            model_version.transition_to(
                ModelLifecycleState.EVALUATED,
                reason=f"Passed evaluation quality gate '{data.eval_type}'.",
            )

        await self.session.flush()

        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Evaluation",
                resource_id=str(evaluation.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "model_version_id": str(data.model_version_id),
                    "eval_dataset_version_id": str(data.eval_dataset_version_id),
                    "eval_type": data.eval_type,
                    "status": eval_status.value,
                },
            )
        )

        await self.session.flush()
        return evaluation

    async def get_evaluation(
        self, evaluation_id: uuid.UUID, current_user: User | None = None
    ) -> Evaluation:
        """Retrieve evaluation by primary key."""
        evaluation = await self.eval_repo.get_by_id(evaluation_id)
        if not evaluation:
            raise EntityNotFoundError(f"Evaluation with ID {evaluation_id} does not exist.")

        if current_user and current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            model_version = await self.version_repo.get_by_id(evaluation.model_version_id)
            if model_version:
                model = await self.model_repo.get_by_id(model_version.model_id)
                if model:
                    is_member = await self.model_repo.is_user_team_member(
                        model.project_id, current_user.id
                    )
                    if not is_member:
                        raise AuthorizationError(
                            f"User {current_user.id} does not have access to evaluation {evaluation_id}."
                        )

        return evaluation

    async def list_evaluations(
        self,
        model_version_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Evaluation], int]:
        """List paginated evaluations for a model version."""
        model_version = await self.version_repo.get_by_id(model_version_id)
        if not model_version:
            raise EntityNotFoundError(f"ModelVersion with ID {model_version_id} does not exist.")

        return await self.eval_repo.list_by_model_version(
            model_version_id,
            offset=offset,
            limit=limit,
        )
