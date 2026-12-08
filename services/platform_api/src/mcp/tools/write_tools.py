"""Write and governance MCP tools (scopes: mcp:write, mcp:governance)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import ForbiddenError
from services.platform_api.src.mcp.audit import run_mcp_operation
from services.platform_api.src.mcp.auth import (
    MCP_SCOPE_GOVERNANCE,
    MCP_SCOPE_WRITE,
    McpAuthContext,
)
from services.platform_api.src.models.enums import (
    ApprovalDecision,
    AuditAction,
    ModelLifecycleState,
    RunStatus,
)
from services.platform_api.src.schemas.approval import (
    ApprovalDecisionCreate,
    ApprovalRead,
    ApprovalRequestCreate,
    PromotionCreate,
    PromotionRead,
)
from services.platform_api.src.schemas.evaluation import EvaluationCreate, EvaluationRead
from services.platform_api.src.schemas.model import ModelRead, ModelUpdate
from services.platform_api.src.schemas.run import (
    RunMetricLog,
    RunStatusUpdate,
    TrainingRunCreate,
    TrainingRunRead,
)
from services.platform_api.src.services.approval_service import ApprovalService
from services.platform_api.src.services.dataset_service import DatasetService
from services.platform_api.src.services.evaluation_service import EvaluationService
from services.platform_api.src.services.mlflow_service import MLflowService
from services.platform_api.src.services.model_service import ModelService
from services.platform_api.src.services.storage_service import StorageService
from services.platform_api.src.services.training_run_service import TrainingRunService


def register_write_tools(mcp: MCPServer) -> None:
    """Register write and governance MCP tools on the given MCPServer instance."""

    @mcp.tool(
        name="update_model_card",
        description=(
            "Update a model's Markdown model card with mandatory optimistic concurrency "
            "using expected_updated_at (ISO-8601 timestamp from get_model_card)."
        ),
    )
    async def update_model_card(
        model_id: str,
        markdown_content: str,
        expected_updated_at: str,
    ) -> dict[str, Any]:
        parsed_model_id = uuid.UUID(model_id)
        parsed_updated_at = datetime.fromisoformat(expected_updated_at)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ModelService(session)
            payload = ModelUpdate.model_validate(
                {"model_card": markdown_content, "updated_at": parsed_updated_at}
            )
            model = await service.update_model(parsed_model_id, payload, ctx.user)
            return ModelRead.model_validate(model).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="update_model_card",
            required_scope=MCP_SCOPE_WRITE,
            audit_action=AuditAction.UPDATE,
            resource_type="Model",
            resource_id=model_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="create_training_run",
        description="Register a new training run linked to an experiment, dataset version, and Git commit.",
    )
    async def create_training_run(
        experiment_id: str,
        run_name: str,
        git_repo_url: str,
        git_commit_hash: str,
        dataset_version_id: str | None = None,
        hyperparameters: dict[str, Any] | None = None,
        git_branch: str | None = "main",
        base_model_version_id: str | None = None,
    ) -> dict[str, Any]:
        payload = TrainingRunCreate(
            experiment_id=uuid.UUID(experiment_id),
            run_name=run_name,
            mlflow_run_id=None,
            dataset_version_id=uuid.UUID(dataset_version_id) if dataset_version_id else None,
            git_commit_hash=git_commit_hash,
            hyperparameters=hyperparameters or {},
            git_repo_url=git_repo_url,
            git_branch=git_branch,
            base_model_version_id=uuid.UUID(base_model_version_id) if base_model_version_id else None,
        )

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = TrainingRunService(session=session, mlflow_service=MLflowService())
            run = await service.create_run(payload, ctx.user)
            return TrainingRunRead.model_validate(run).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="create_training_run",
            required_scope=MCP_SCOPE_WRITE,
            audit_action=AuditAction.CREATE,
            resource_type="TrainingRun",
            resource_id=experiment_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="log_run_metrics",
        description="Log numeric metrics to an existing training run and synchronize with MLflow.",
    )
    async def log_run_metrics(
        run_id: str,
        metrics: dict[str, float],
        step: int | None = None,
    ) -> dict[str, Any]:
        parsed_run_id = uuid.UUID(run_id)
        payload = RunMetricLog.model_validate({"metrics": metrics, "step": step})

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = TrainingRunService(session=session, mlflow_service=MLflowService())
            run = await service.log_metrics(parsed_run_id, payload, ctx.user)
            return TrainingRunRead.model_validate(run).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="log_run_metrics",
            required_scope=MCP_SCOPE_WRITE,
            audit_action=AuditAction.UPDATE,
            resource_type="TrainingRun",
            resource_id=run_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="update_run_status",
        description="Transition a training run lifecycle status (PENDING, RUNNING, COMPLETED, FAILED, KILLED).",
    )
    async def update_run_status(
        run_id: str,
        status: str,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        parsed_run_id = uuid.UUID(run_id)
        payload = RunStatusUpdate(status=RunStatus(status), error_message=error_message)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = TrainingRunService(session=session, mlflow_service=MLflowService())
            run = await service.update_run_status(parsed_run_id, payload, ctx.user)
            return TrainingRunRead.model_validate(run).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="update_run_status",
            required_scope=MCP_SCOPE_WRITE,
            audit_action=AuditAction.UPDATE,
            resource_type="TrainingRun",
            resource_id=run_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="register_evaluation",
        description="Register a model quality gate evaluation with computed metrics and acceptance thresholds.",
    )
    async def register_evaluation(
        model_version_id: str,
        eval_dataset_version_id: str,
        eval_type: str,
        metrics: dict[str, Any],
        thresholds: dict[str, Any] | None = None,
        report_artifact_uri: str | None = None,
    ) -> dict[str, Any]:
        payload = EvaluationCreate(
            model_version_id=uuid.UUID(model_version_id),
            eval_dataset_version_id=uuid.UUID(eval_dataset_version_id),
            eval_type=eval_type,
            metrics=metrics,
            thresholds=thresholds or {},
            report_artifact_uri=report_artifact_uri,
        )

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = EvaluationService(session)
            evaluation = await service.create_evaluation(payload, ctx.user)
            return EvaluationRead.model_validate(evaluation).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="register_evaluation",
            required_scope=MCP_SCOPE_WRITE,
            audit_action=AuditAction.CREATE,
            resource_type="Evaluation",
            resource_id=model_version_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="get_artifact_download_url",
        description=(
            "Generate a short-lived RustFS S3 presigned GET URL for a model_version or dataset_version "
            "(never streams raw binary weights through MCP)."
        ),
    )
    async def get_artifact_download_url(
        resource_type: str,
        resource_id: str,
    ) -> dict[str, Any]:
        parsed_id = uuid.UUID(resource_id)
        normalized_type = resource_type.strip().lower()

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            storage = StorageService()
            if normalized_type == "model_version":
                service = ModelService(session, storage_service=storage)
                model_dl = await service.generate_presigned_download(parsed_id, ctx.user)
                return model_dl.model_dump(mode="json")
            if normalized_type == "dataset_version":
                ds_service = DatasetService(session, storage_service=storage)
                ds_dl = await ds_service.generate_presigned_download(parsed_id, ctx.user)
                return ds_dl.model_dump(mode="json")
            raise ValueError("resource_type must be 'model_version' or 'dataset_version'.")

        return await run_mcp_operation(
            tool_name="get_artifact_download_url",
            required_scope=MCP_SCOPE_WRITE,
            audit_action=AuditAction.LOGIN,
            resource_type=normalized_type or "Artifact",
            resource_id=resource_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="request_model_approval",
        description="Submit an evaluated model version for formal governance approval (scope: mcp:governance).",
    )
    async def request_model_approval(
        model_version_id: str,
        notes: str | None = None,
    ) -> dict[str, Any]:
        payload = ApprovalRequestCreate(
            model_version_id=uuid.UUID(model_version_id),
            notes=notes,
        )

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ApprovalService(session)
            approval = await service.request_approval(payload, ctx.user)
            return ApprovalRead.model_validate(approval).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="request_model_approval",
            required_scope=MCP_SCOPE_GOVERNANCE,
            audit_action=AuditAction.CREATE,
            resource_type="Approval",
            resource_id=model_version_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="decide_model_approval",
        description=(
            "Approve or reject a pending model approval (scope: mcp:governance; requires "
            "MCP_ALLOW_GOVERNANCE_MUTATIONS=true and APPROVER/ADMIN role)."
        ),
    )
    async def decide_model_approval(
        approval_id: str,
        decision: str,
        notes: str = "",
    ) -> dict[str, Any]:
        parsed_id = uuid.UUID(approval_id)
        payload = ApprovalDecisionCreate(decision=ApprovalDecision(decision), notes=notes)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            if not get_settings().MCP_ALLOW_GOVERNANCE_MUTATIONS:
                raise ForbiddenError(
                    "Governance mutations via MCP are disabled (MCP_ALLOW_GOVERNANCE_MUTATIONS=false)."
                )
            service = ApprovalService(session)
            approval = await service.decide_approval(parsed_id, payload, ctx.user)
            return ApprovalRead.model_validate(approval).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="decide_model_approval",
            required_scope=MCP_SCOPE_GOVERNANCE,
            audit_action=AuditAction.APPROVE
            if decision == ApprovalDecision.APPROVED.value
            else AuditAction.REJECT,
            resource_type="Approval",
            resource_id=approval_id,
            handler=_op,
            is_write=True,
        )

    @mcp.tool(
        name="promote_model_version",
        description=(
            "Promote an approved model version to RELEASED or DEPLOYED stage (scope: mcp:governance; "
            "requires MCP_ALLOW_GOVERNANCE_MUTATIONS=true)."
        ),
    )
    async def promote_model_version(
        model_version_id: str,
        to_stage: str,
        notes: str = "",
    ) -> dict[str, Any]:
        parsed_id = uuid.UUID(model_version_id)
        payload = PromotionCreate(to_stage=ModelLifecycleState(to_stage), notes=notes)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            if not get_settings().MCP_ALLOW_GOVERNANCE_MUTATIONS:
                raise ForbiddenError(
                    "Governance mutations via MCP are disabled (MCP_ALLOW_GOVERNANCE_MUTATIONS=false)."
                )
            service = ApprovalService(session, storage_service=StorageService())
            promotion = await service.promote_model(parsed_id, payload, ctx.user)
            return PromotionRead.model_validate(promotion).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="promote_model_version",
            required_scope=MCP_SCOPE_GOVERNANCE,
            audit_action=AuditAction.PROMOTE,
            resource_type="ModelVersion",
            resource_id=model_version_id,
            handler=_op,
            is_write=True,
        )
