import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import (
    AuthorizationError,
    EntityNotFoundError,
    StateTransitionError,
)
from services.platform_api.src.core.metrics import record_model_promotion
from services.platform_api.src.core.security.rbac import (
    Action,
    check_role_permission,
    enforce_role_permission,
)
from services.platform_api.src.models.approval import Approval, Promotion
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import (
    ApprovalDecision,
    AuditAction,
    EvaluationStatus,
    ModelLifecycleState,
    UserRole,
)
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.approval_repository import (
    ApprovalRepository,
    PromotionRepository,
)
from services.platform_api.src.repositories.evaluation_repository import EvaluationRepository
from services.platform_api.src.repositories.model_repository import (
    ModelRepository,
    ModelVersionRepository,
)
from services.platform_api.src.schemas.approval import (
    ApprovalDecisionCreate,
    ApprovalRequestCreate,
    PromotionCreate,
)
from services.platform_api.src.services.storage_service import StorageService


class ApprovalService:
    """Service governing formal model version approvals, evaluations gates, and promotions."""

    def __init__(
        self,
        session: AsyncSession,
        storage_service: StorageService | None = None,
        approval_repo: ApprovalRepository | None = None,
        promotion_repo: PromotionRepository | None = None,
        eval_repo: EvaluationRepository | None = None,
        version_repo: ModelVersionRepository | None = None,
        model_repo: ModelRepository | None = None,
    ) -> None:
        self.session = session
        self.storage_service = storage_service
        self.approval_repo = approval_repo or ApprovalRepository(session)
        self.promotion_repo = promotion_repo or PromotionRepository(session)
        self.eval_repo = eval_repo or EvaluationRepository(session)
        self.version_repo = version_repo or ModelVersionRepository(session)
        self.model_repo = model_repo or ModelRepository(session)

    async def request_approval(
        self,
        data: ApprovalRequestCreate,
        current_user: User,
    ) -> Approval:
        """Submit a model version for formal governance review.

        Preconditions:
        1. ModelVersion must exist.
        2. ModelVersion must have at least one evaluation record.
        3. All evaluations must have passed (no FAILED evaluations).
        """
        enforce_role_permission(current_user, Action.REQUEST_APPROVAL)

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

        # Invariant: Must not skip evaluation
        evaluations = await self.eval_repo.get_all_for_model_version(data.model_version_id)
        if not evaluations:
            raise StateTransitionError(
                f"Cannot request approval for ModelVersion {model_version.id}: "
                "No evaluations found. Evaluation must be performed prior to approval."
            )

        if any(ev.status != EvaluationStatus.PASSED for ev in evaluations):
            raise StateTransitionError(
                f"Cannot request approval for ModelVersion {model_version.id}: "
                "One or more evaluations have failed or are not passed."
            )

        # Check existing approval record
        approval = await self.approval_repo.get_by_model_version_id(data.model_version_id)
        if approval:
            if approval.decision == ApprovalDecision.PENDING:
                # Idempotent: return existing open request without overwriting requester, notes, or history
                return approval
            raise StateTransitionError(
                f"Cannot request approval for ModelVersion {model_version.id}: "
                f"An approval decision has already been finalized as '{approval.decision.value}'."
            )

        # Transition model version to PENDING_APPROVAL if in EVALUATED state
        if model_version.lifecycle_state == ModelLifecycleState.EVALUATED:
            model_version.transition_to(
                ModelLifecycleState.PENDING_APPROVAL,
                reason=data.notes or "Submitted for formal approval review.",
            )
        elif model_version.lifecycle_state != ModelLifecycleState.PENDING_APPROVAL:
            # Cannot request approval from DRAFT, TRAINED, REJECTED, etc.
            raise StateTransitionError(
                f"Cannot request approval for ModelVersion in state '{model_version.lifecycle_state.value}'. "
                "Model must be in EVALUATED state."
            )

        # Create new approval record with concurrency protection
        try:
            async with self.session.begin_nested():
                approval = Approval(
                    model_version_id=data.model_version_id,
                    requested_by=current_user.id,
                    decision=ApprovalDecision.PENDING,
                    decision_notes=data.notes,
                )
                self.session.add(approval)
                await self.session.flush()
        except IntegrityError:
            # Race condition: concurrent submission for the same version won
            approval = await self.approval_repo.get_by_model_version_id(data.model_version_id)
            if not approval:
                raise
            return approval

        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Approval",
                resource_id=str(approval.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "model_version_id": str(model_version.id),
                    "model_id": str(model_version.model_id),
                    "notes": data.notes,
                },
            )
        )
        await self.session.flush()
        return approval

    async def decide_approval(
        self,
        approval_id: uuid.UUID,
        data: ApprovalDecisionCreate,
        current_user: User,
    ) -> Approval:
        """Record formal approval or rejection decision by authorized approver.

        Guards:
        1. Only APPROVER or ADMIN roles may decide approvals.
        2. Approving requires all evaluations to be PASSED.
        3. ModelVersion transitions to APPROVED (and freezes) or REJECTED.
        """
        if not check_role_permission(current_user.role, Action.DECIDE_APPROVAL):
            raise AuthorizationError(
                f"User '{current_user.username}' with role '{current_user.role.value}' is unauthorized "
                "to approve or reject models. Role APPROVER or ADMIN is required."
            )

        approval = await self.approval_repo.get_by_id(approval_id)
        if not approval:
            raise EntityNotFoundError(f"Approval with ID {approval_id} does not exist.")

        model_version = await self.version_repo.get_by_id(approval.model_version_id)
        if not model_version:
            raise EntityNotFoundError(
                f"ModelVersion with ID {approval.model_version_id} does not exist."
            )

        if data.decision == ApprovalDecision.APPROVED:
            # Re-verify that all evaluations passed
            evaluations = await self.eval_repo.get_all_for_model_version(model_version.id)
            if not evaluations or any(ev.status != EvaluationStatus.PASSED for ev in evaluations):
                raise StateTransitionError(
                    f"ModelVersion {model_version.id} cannot enter APPROVED state because "
                    "evaluations are missing or failed."
                )

            approval.decide(
                approver_id=current_user.id,
                decision=ApprovalDecision.APPROVED,
                notes=data.notes,
            )
            model_version.transition_to(
                ModelLifecycleState.APPROVED,
                reason=f"Approved by {current_user.username}: {data.notes}",
            )
            self.session.add(
                AuditEvent(
                    action=AuditAction.APPROVE,
                    resource_type="ModelVersion",
                    resource_id=str(approval.model_version_id),
                    user_id=current_user.id,
                    user_name=current_user.username,
                    details={"approval_id": str(approval.id), "notes": data.notes},
                )
            )
        elif data.decision == ApprovalDecision.REJECTED:
            approval.decide(
                approver_id=current_user.id,
                decision=ApprovalDecision.REJECTED,
                notes=data.notes,
            )
            model_version.transition_to(
                ModelLifecycleState.REJECTED,
                reason=f"Rejected by {current_user.username}: {data.notes}",
            )
            self.session.add(
                AuditEvent(
                    action=AuditAction.REJECT,
                    resource_type="ModelVersion",
                    resource_id=str(approval.model_version_id),
                    user_id=current_user.id,
                    user_name=current_user.username,
                    details={"approval_id": str(approval.id), "notes": data.notes},
                )
            )

        await self.session.flush()
        return approval

    async def get_approval(self, approval_id: uuid.UUID) -> Approval:
        """Fetch approval record by primary key."""
        approval = await self.approval_repo.get_by_id(approval_id)
        if not approval:
            raise EntityNotFoundError(f"Approval with ID {approval_id} does not exist.")
        return approval

    async def get_approval_by_model_version(self, model_version_id: uuid.UUID) -> Approval:
        """Fetch approval record by model version ID."""
        approval = await self.approval_repo.get_by_model_version_id(model_version_id)
        if not approval:
            raise EntityNotFoundError(
                f"No approval record found for ModelVersion {model_version_id}."
            )
        return approval

    async def promote_model(
        self,
        model_version_id: uuid.UUID,
        data: PromotionCreate,
        current_user: User,
    ) -> Promotion:
        """Promote an approved model version to a higher lifecycle environment.

        Guards:
        1. Rejected models cannot be promoted.
        2. Model must be in APPROVED state before promotion to RELEASED or DEPLOYED.
        """
        enforce_role_permission(current_user, Action.PROMOTE_MODEL)

        model_version = await self.version_repo.get_by_id(model_version_id)
        if not model_version:
            raise EntityNotFoundError(f"ModelVersion with ID {model_version_id} does not exist.")

        model = await self.model_repo.get_by_id(model_version.model_id)
        if current_user.role != UserRole.ADMIN:
            if model:
                is_member = await self.model_repo.is_user_team_member(
                    model.project_id, current_user.id
                )
                if not is_member:
                    raise AuthorizationError(
                        f"User {current_user.id} is not a member of the team owning project {model.project_id}."
                    )

        # Guard: rejected models cannot be promoted
        if model_version.lifecycle_state == ModelLifecycleState.REJECTED:
            raise StateTransitionError(
                f"ModelVersion {model_version.id} is in REJECTED state and cannot be promoted."
            )

        # Guard: must be APPROVED before promotion to RELEASED, or APPROVED/RELEASED before promotion to DEPLOYED
        if (
            data.to_stage == ModelLifecycleState.RELEASED
            and model_version.lifecycle_state != ModelLifecycleState.APPROVED
        ):
            raise StateTransitionError(
                f"ModelVersion {model_version.id} must be in APPROVED state before promotion to "
                f"'{data.to_stage.value}'. Current state is '{model_version.lifecycle_state.value}'."
            )
        if data.to_stage == ModelLifecycleState.DEPLOYED and model_version.lifecycle_state not in (
            ModelLifecycleState.APPROVED,
            ModelLifecycleState.RELEASED,
        ):
            raise StateTransitionError(
                f"ModelVersion {model_version.id} must be in APPROVED or RELEASED state before promotion to "
                f"'{data.to_stage.value}'. Current state is '{model_version.lifecycle_state.value}'."
            )

        # If promoting to RELEASED, promote artifacts from staging to official-models with If-None-Match
        if data.to_stage == ModelLifecycleState.RELEASED:
            settings = get_settings()
            official_bucket = getattr(settings, "S3_BUCKET_OFFICIAL_MODELS", "official-models")
            model_prefix = (model.name.lower().replace(" ", "-")) if model else "model"
            version_tag = model_version.version_tag

            if model_version.bucket != official_bucket:
                if self.storage_service is None:
                    raise StateTransitionError(
                        f"Cannot promote ModelVersion {model_version.id} to RELEASED: "
                        f"StorageService is required to transfer artifacts from '{model_version.bucket}' to '{official_bucket}'."
                    )

                staging_bucket = model_version.bucket or getattr(
                    settings, "S3_BUCKET_PLATFORM_ARTIFACTS", "platform-artifacts"
                )
                manifest = (model_version.metadata_ or {}).get("files", [])
                files_to_promote: list[dict[str, Any]] = []

                if manifest and isinstance(manifest, list):
                    for f_info in manifest:
                        rel_path = f_info.get("path")
                        if rel_path:
                            staging_key_prefix = f"models/staging/{model_prefix}/{version_tag}"
                            files_to_promote.append({
                                "source_key": f"{staging_key_prefix}/{rel_path}",
                                "target_key": f"{model_prefix}/{version_tag}/{rel_path}",
                                "sha256": f_info.get("sha256"),
                                "size_bytes": f_info.get("size_bytes"),
                            })
                elif model_version.object_key:
                    clean_rel = model_version.object_key.split("/")[-1]
                    files_to_promote.append({
                        "source_key": model_version.object_key,
                        "target_key": f"{model_prefix}/{version_tag}/{clean_rel}",
                        "sha256": model_version.weights_checksum_sha256,
                        "size_bytes": model_version.size_bytes,
                    })

                promoted_keys: list[str] = []
                for item in files_to_promote:
                    src_key = item["source_key"]
                    tgt_key = item["target_key"]
                    self.storage_service.promote_object(
                        source_bucket=staging_bucket,
                        source_key=src_key,
                        target_bucket=official_bucket,
                        target_key=tgt_key,
                        expected_sha256=item.get("sha256"),
                        if_none_match="*",
                    )
                    promoted_keys.append(tgt_key)


                if promoted_keys:
                    old_uri = model_version.storage_uri
                    is_dir = (model_version.metadata_ or {}).get("is_directory", False) or len(promoted_keys) > 1
                    if is_dir:
                        new_key = f"{model_prefix}/{version_tag}/"
                    else:
                        new_key = promoted_keys[0]
                    model_version.bucket = official_bucket
                    model_version.object_key = new_key
                    model_version.storage_uri = f"s3://{official_bucket}/{new_key}"
                    meta = dict(model_version.metadata_ or {})
                    meta["staging_storage_uri"] = old_uri
                    meta["promoted_to_official_at"] = datetime.now(UTC).isoformat()
                    meta["promotion_actor"] = current_user.username
                    meta["promoted_files"] = [
                        {
                            "source_key": item["source_key"],
                            "target_key": item["target_key"],
                            "sha256": item.get("sha256"),
                            "size_bytes": item.get("size_bytes"),
                        }
                        for item in files_to_promote
                    ]
                    model_version.metadata_ = meta

        promotion = Promotion(
            model_version_id=model_version_id,
            from_stage=model_version.lifecycle_state,
            to_stage=data.to_stage,
            promoted_by=current_user.id,
            notes=data.notes,
        )
        self.session.add(promotion)
        record_model_promotion(target_stage=data.to_stage.value, approved=True)

        model_version.transition_to(
            data.to_stage,
            reason=data.notes or f"Promoted to {data.to_stage.value}.",
        )

        action = (
            AuditAction.DEPLOY
            if data.to_stage == ModelLifecycleState.DEPLOYED
            else AuditAction.PROMOTE
        )
        self.session.add(
            AuditEvent(
                action=action,
                resource_type="ModelVersion",
                resource_id=str(model_version.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "from_stage": promotion.from_stage.value,
                    "to_stage": data.to_stage.value,
                    "notes": data.notes,
                },
            )
        )

        if data.to_stage == ModelLifecycleState.RELEASED:
            self.session.add(
                AuditEvent(
                    action=AuditAction.PUBLISH,
                    resource_type="ModelVersion",
                    resource_id=str(model_version.id),
                    user_id=current_user.id,
                    user_name=current_user.username,
                    details={
                        "target_stage": "RELEASED",
                        "storage_uri": model_version.storage_uri,
                        "version_tag": model_version.version_tag,
                        "notes": data.notes,
                        "via_promotion": True,
                    },
                )
            )

        await self.session.flush()
        return promotion

    async def list_promotions(
        self,
        model_version_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Promotion], int]:
        """Fetch paginated promotion history for a model version."""
        model_version = await self.version_repo.get_by_id(model_version_id)
        if not model_version:
            raise EntityNotFoundError(f"ModelVersion with ID {model_version_id} does not exist.")

        return await self.promotion_repo.list_by_model_version(
            model_version_id,
            offset=offset,
            limit=limit,
        )

    async def list_approvals(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Approval], int]:
        """Fetch all paginated approval requests."""
        return await self.approval_repo.list_all(offset=offset, limit=limit)

