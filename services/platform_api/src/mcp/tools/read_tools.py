"""Read-only MCP tools (scope: mcp:read) for ProvenanceHub discovery and lineage."""

from __future__ import annotations

import uuid
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.mcp.audit import run_mcp_operation
from services.platform_api.src.mcp.auth import MCP_SCOPE_READ, McpAuthContext
from services.platform_api.src.models.enums import AuditAction, ModelLifecycleState, RunStatus
from services.platform_api.src.schemas.approval import ApprovalRead
from services.platform_api.src.schemas.audit import AuditEventRead
from services.platform_api.src.schemas.dataset import DatasetRead, DatasetVersionRead
from services.platform_api.src.schemas.evaluation import EvaluationListItem
from services.platform_api.src.schemas.lineage import LineageExportFormat
from services.platform_api.src.schemas.model import ModelListItem, ModelRead, ModelVersionRead
from services.platform_api.src.schemas.policy import GovernancePolicySpec
from services.platform_api.src.schemas.run import TrainingRunRead
from services.platform_api.src.schemas.team import ProjectRead
from services.platform_api.src.services.approval_service import ApprovalService
from services.platform_api.src.services.audit_service import AuditService
from services.platform_api.src.services.dataset_service import DatasetService
from services.platform_api.src.services.evaluation_service import EvaluationService
from services.platform_api.src.services.lineage_service import LineageService
from services.platform_api.src.services.mlflow_service import MLflowService
from services.platform_api.src.services.model_service import ModelService
from services.platform_api.src.services.policy_service import PolicyService
from services.platform_api.src.services.team_service import TeamService
from services.platform_api.src.services.training_run_service import TrainingRunService


def register_read_tools(mcp: MCPServer) -> None:
    """Register all read-only MCP tools on the given MCPServer instance."""

    @mcp.tool(
        name="list_projects",
        description="List ProvenanceHub projects accessible to the authenticated caller.",
    )
    async def list_projects(
        team_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        parsed_team = uuid.UUID(team_id) if team_id else None
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = TeamService(session)
            items, total = await service.list_projects(
                current_user=ctx.user,
                team_id=parsed_team,
                offset=max(0, offset),
                limit=bounded_limit,
            )
            return {
                "items": [ProjectRead.model_validate(p).model_dump(mode="json") for p in items],
                "total": total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="list_projects",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Project",
            handler=_op,
        )

    @mcp.tool(
        name="search_models",
        description="List or search catalog models by project_id or text query.",
    )
    async def search_models(
        project_id: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        parsed_project = uuid.UUID(project_id) if project_id else None
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ModelService(session)
            items, total = await service.list_models(
                project_id=parsed_project,
                offset=max(0, offset),
                limit=bounded_limit,
            )
            filtered = items
            if query:
                q = query.strip().lower()
                filtered = [
                    m
                    for m in items
                    if q in (m.name or "").lower()
                    or q in (m.description or "").lower()
                    or q in (m.framework or "").lower()
                    or q in (m.architecture or "").lower()
                ]
            return {
                "items": [ModelListItem.model_validate(m).model_dump(mode="json") for m in filtered],
                "total": len(filtered) if query else total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="search_models",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Model",
            resource_id=project_id or "catalog",
            handler=_op,
        )

    @mcp.tool(
        name="get_model_detail",
        description="Get full model metadata and its versions by model_id.",
    )
    async def get_model_detail(
        model_id: str,
        state: str | None = None,
        versions_limit: int = 20,
    ) -> dict[str, Any]:
        parsed_model_id = uuid.UUID(model_id)
        parsed_state = ModelLifecycleState(state) if state else None
        bounded_limit = max(1, min(versions_limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ModelService(session)
            model = await service.get_model(parsed_model_id, current_user=ctx.user)
            versions, total_versions = await service.list_model_versions(
                parsed_model_id,
                offset=0,
                limit=bounded_limit,
                lifecycle_state=parsed_state,
            )
            return {
                "model": ModelRead.model_validate(model).model_dump(mode="json"),
                "versions": [
                    ModelVersionRead.model_validate(v).model_dump(mode="json") for v in versions
                ],
                "total_versions": total_versions,
            }

        return await run_mcp_operation(
            tool_name="get_model_detail",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Model",
            resource_id=model_id,
            handler=_op,
        )

    @mcp.tool(
        name="compare_model_versions",
        description=(
            "Compare two versions of a model side by side across evaluation metrics, "
            "hyperparameters, Git commit, dataset version, and approval state."
        ),
    )
    async def compare_model_versions(
        model_id: str,
        base_version_id: str,
        target_version_id: str,
    ) -> dict[str, Any]:
        parsed_model_id = uuid.UUID(model_id)
        parsed_base = uuid.UUID(base_version_id)
        parsed_target = uuid.UUID(target_version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ModelService(session)
            comparison = await service.compare_model_versions(
                model_id=parsed_model_id,
                base_version_id=parsed_base,
                target_version_id=parsed_target,
                current_user=ctx.user,
            )
            return comparison.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="compare_model_versions",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Model",
            resource_id=model_id,
            handler=_op,
        )

    @mcp.tool(
        name="get_model_card",
        description="Retrieve the Markdown model card and updated_at precondition token for optimistic locking.",
    )
    async def get_model_card(model_id: str) -> dict[str, Any]:
        parsed_model_id = uuid.UUID(model_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ModelService(session)
            model = await service.get_model(parsed_model_id, current_user=ctx.user)
            return {
                "model_id": str(model.id),
                "name": model.name,
                "model_card": model.model_card or "",
                "updated_at": model.updated_at.isoformat() if model.updated_at else None,
            }

        return await run_mcp_operation(
            tool_name="get_model_card",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Model",
            resource_id=model_id,
            handler=_op,
        )

    @mcp.tool(
        name="list_datasets",
        description="List datasets in the ProvenanceHub catalog (optionally filtered by project_id).",
    )
    async def list_datasets(
        project_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        parsed_project = uuid.UUID(project_id) if project_id else None
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = DatasetService(session)
            items, total = await service.list_datasets(
                project_id=parsed_project,
                offset=max(0, offset),
                limit=bounded_limit,
            )
            return {
                "items": [DatasetRead.model_validate(d).model_dump(mode="json") for d in items],
                "total": total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="list_datasets",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Dataset",
            resource_id=project_id or "catalog",
            handler=_op,
        )

    @mcp.tool(
        name="get_dataset_version",
        description="Get dataset version metadata including lakeFS repository, branch, and commit ID.",
    )
    async def get_dataset_version(version_id: str) -> dict[str, Any]:
        parsed_version_id = uuid.UUID(version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = DatasetService(session)
            version = await service.get_dataset_version(parsed_version_id)
            await service.get_dataset(version.dataset_id, current_user=ctx.user)
            return DatasetVersionRead.model_validate(version).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="get_dataset_version",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="DatasetVersion",
            resource_id=version_id,
            handler=_op,
        )

    @mcp.tool(
        name="preview_dataset_rows",
        description="Preview up to 20 sample rows of a dataset version without downloading the full file.",
    )
    async def preview_dataset_rows(version_id: str, limit: int = 10) -> dict[str, Any]:
        parsed_version_id = uuid.UUID(version_id)
        bounded_limit = max(1, min(limit, 20))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = DatasetService(session)
            preview = await service.preview_dataset_records(
                version_id=parsed_version_id,
                current_user=ctx.user,
                limit=bounded_limit,
            )
            return preview.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="preview_dataset_rows",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="DatasetVersion",
            resource_id=version_id,
            handler=_op,
        )

    @mcp.tool(
        name="list_training_runs",
        description="List training runs across experiments or for a specific experiment_id.",
    )
    async def list_training_runs(
        experiment_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        parsed_exp = uuid.UUID(experiment_id) if experiment_id else None
        parsed_status = RunStatus(status) if status else None
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = TrainingRunService(session=session, mlflow_service=MLflowService())
            if parsed_exp:
                items, total = await service.list_runs(
                    experiment_id=parsed_exp,
                    offset=max(0, offset),
                    limit=bounded_limit,
                    status=parsed_status,
                )
            else:
                items, total = await service.list_all_runs(
                    offset=max(0, offset),
                    limit=bounded_limit,
                    status=parsed_status,
                )
            return {
                "items": [TrainingRunRead.model_validate(r).model_dump(mode="json") for r in items],
                "total": total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="list_training_runs",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="TrainingRun",
            resource_id=experiment_id or "catalog",
            handler=_op,
        )

    @mcp.tool(
        name="get_training_run",
        description="Get detailed parameters, metrics, and MLflow linkage for a training run.",
    )
    async def get_training_run(run_id: str) -> dict[str, Any]:
        parsed_run_id = uuid.UUID(run_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = TrainingRunService(session=session, mlflow_service=MLflowService())
            run = await service.get_run(parsed_run_id, current_user=ctx.user)
            return TrainingRunRead.model_validate(run).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="get_training_run",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="TrainingRun",
            resource_id=run_id,
            handler=_op,
        )

    @mcp.tool(
        name="list_model_evaluations",
        description="List quality gate evaluations for a specific model_version_id.",
    )
    async def list_model_evaluations(
        model_version_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        parsed_version_id = uuid.UUID(model_version_id)
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            model_service = ModelService(session)
            mv = await model_service.get_model_version(parsed_version_id)
            await model_service.get_model(mv.model_id, current_user=ctx.user)

            eval_service = EvaluationService(session)
            items, total = await eval_service.list_evaluations(
                parsed_version_id,
                offset=max(0, offset),
                limit=bounded_limit,
            )
            return {
                "items": [
                    EvaluationListItem.model_validate(e).model_dump(mode="json") for e in items
                ],
                "total": total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="list_model_evaluations",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Evaluation",
            resource_id=model_version_id,
            handler=_op,
        )

    @mcp.tool(
        name="trace_lineage_backward",
        description="Trace deterministic backward lineage and reproducibility package for a model_version_id.",
    )
    async def trace_lineage_backward(model_version_id: str) -> dict[str, Any]:
        parsed_mv_id = uuid.UUID(model_version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            model_service = ModelService(session)
            mv = await model_service.get_model_version(parsed_mv_id)
            await model_service.get_model(mv.model_id, current_user=ctx.user)

            lineage_service = LineageService(session)
            graph = await lineage_service.trace_model_version_backward(parsed_mv_id)
            return graph.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="trace_lineage_backward",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Lineage",
            resource_id=model_version_id,
            handler=_op,
        )

    @mcp.tool(
        name="export_lineage_bundle",
        description=(
            "Export backward lineage for a model_version_id as CycloneDX 1.5 ML-BOM ('cyclonedx'), "
            "Mermaid DAG ('mermaid'), or deterministic provenance bundle ('bundle')."
        ),
    )
    async def export_lineage_bundle(
        model_version_id: str,
        format: str = "bundle",
    ) -> dict[str, Any]:
        parsed_mv_id = uuid.UUID(model_version_id)
        parsed_format = LineageExportFormat(format.lower())

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            model_service = ModelService(session)
            mv = await model_service.get_model_version(parsed_mv_id)
            await model_service.get_model(mv.model_id, current_user=ctx.user)

            lineage_service = LineageService(session)
            exported = await lineage_service.export_model_version_lineage(
                model_version_id=parsed_mv_id,
                export_format=parsed_format,
            )
            return exported.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="export_lineage_bundle",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Lineage",
            resource_id=model_version_id,
            handler=_op,
        )

    @mcp.tool(
        name="trace_lineage_forward",
        description="Trace forward impact lineage from a dataset_version_id to downstream runs, models, and evaluations.",
    )
    async def trace_lineage_forward(dataset_version_id: str) -> dict[str, Any]:
        parsed_dv_id = uuid.UUID(dataset_version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            dataset_service = DatasetService(session)
            dv = await dataset_service.get_dataset_version(parsed_dv_id)
            await dataset_service.get_dataset(dv.dataset_id, current_user=ctx.user)

            lineage_service = LineageService(session)
            graph = await lineage_service.trace_dataset_version_forward(parsed_dv_id)
            return graph.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="trace_lineage_forward",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Lineage",
            resource_id=dataset_version_id,
            handler=_op,
        )

    @mcp.tool(
        name="list_approvals",
        description="List model governance approval requests.",
    )
    async def list_approvals(limit: int = 50, offset: int = 0) -> dict[str, Any]:
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = ApprovalService(session)
            items, total = await service.list_approvals(offset=max(0, offset), limit=bounded_limit)
            return {
                "items": [ApprovalRead.model_validate(a).model_dump(mode="json") for a in items],
                "total": total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="list_approvals",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Approval",
            handler=_op,
        )

    @mcp.tool(
        name="get_model_version_approval",
        description="Retrieve the governance approval record for a specific model_version_id.",
    )
    async def get_model_version_approval(model_version_id: str) -> dict[str, Any]:
        parsed_mv_id = uuid.UUID(model_version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            model_service = ModelService(session)
            mv = await model_service.get_model_version(parsed_mv_id)
            await model_service.get_model(mv.model_id, current_user=ctx.user)

            approval_service = ApprovalService(session)
            approval = await approval_service.get_approval_by_model_version(parsed_mv_id)
            return ApprovalRead.model_validate(approval).model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="get_model_version_approval",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Approval",
            resource_id=model_version_id,
            handler=_op,
        )

    @mcp.tool(
        name="query_audit_events",
        description="Query immutable platform audit trail events (restricted to ADMIN and AUDITOR roles).",
    )
    async def query_audit_events(
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        parsed_action = AuditAction(action) if action else None
        bounded_limit = max(1, min(limit, 100))

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = AuditService(session)
            items, total = await service.list_events(
                current_user=ctx.user,
                action=parsed_action,
                resource_type=resource_type,
                resource_id=resource_id,
                offset=max(0, offset),
                limit=bounded_limit,
            )
            return {
                "items": [AuditEventRead.model_validate(e).model_dump(mode="json") for e in items],
                "total": total,
                "limit": bounded_limit,
                "offset": max(0, offset),
            }

        return await run_mcp_operation(
            tool_name="query_audit_events",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="AuditEvent",
            resource_id=resource_id or "audit_trail",
            handler=_op,
        )

    @mcp.tool(
        name="verify_audit_chain",
        description="Verify the tamper-evident SHA-256 hash chain across all audit trail events (ADMIN/AUDITOR only).",
    )
    async def verify_audit_chain() -> dict[str, Any]:
        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = AuditService(session)
            result = await service.verify_chain(ctx.user)
            return result.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="verify_audit_chain",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="AuditEvent",
            resource_id="hash_chain",
            handler=_op,
        )

    @mcp.tool(
        name="evaluate_governance_policy",
        description=(
            "Evaluate a model_version_id against declarative AI governance rules "
            "(checksum, approval, reproducibility, evaluation types, and Model Card sections)."
        ),
    )
    async def evaluate_governance_policy(
        model_version_id: str,
        require_reproducibility: bool = False,
        min_passed_evaluations: int = 1,
        required_eval_types: list[str] | None = None,
        required_model_card_sections: list[str] | None = None,
    ) -> dict[str, Any]:
        parsed_mv_id = uuid.UUID(model_version_id)
        spec = GovernancePolicySpec(
            require_reproducibility=require_reproducibility,
            min_passed_evaluations=max(0, min_passed_evaluations),
            required_eval_types=required_eval_types or [],
            required_model_card_sections=required_model_card_sections or [],
        )

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            service = PolicyService(session)
            report = await service.evaluate_model_version(
                model_version_id=parsed_mv_id,
                policy=spec,
                current_user=ctx.user,
            )
            return report.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="evaluate_governance_policy",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="PolicyEvaluation",
            resource_id=model_version_id,
            handler=_op,
        )

    @mcp.tool(
        name="analyze_blast_radius",
        description=(
            "Analyze downstream blast radius (affected models, production-critical count, "
            "teams, and risk level) for a dataset_version or model_version."
        ),
    )
    async def analyze_blast_radius(
        target_type: str,
        target_id: str,
    ) -> dict[str, Any]:
        normalized_type = target_type.strip().lower()
        if normalized_type not in ("dataset_version", "model_version"):
            raise ValueError("target_type must be 'dataset_version' or 'model_version'.")
        parsed_id = uuid.UUID(target_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> dict[str, Any]:
            lineage_service = LineageService(session)
            if normalized_type == "dataset_version":
                dataset_service = DatasetService(session)
                dv = await dataset_service.get_dataset_version(parsed_id)
                await dataset_service.get_dataset(dv.dataset_id, current_user=ctx.user)
                report = await lineage_service.analyze_dataset_blast_radius(parsed_id)
            else:
                model_service = ModelService(session)
                mv = await model_service.get_model_version(parsed_id)
                await model_service.get_model(mv.model_id, current_user=ctx.user)
                report = await lineage_service.analyze_model_blast_radius(parsed_id)
            return report.model_dump(mode="json")

        return await run_mcp_operation(
            tool_name="analyze_blast_radius",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="LineageImpact",
            resource_id=target_id,
            handler=_op,
        )
