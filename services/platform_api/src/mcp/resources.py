"""MCP Resource templates (provenancehub://...) for ProvenanceHub."""

from __future__ import annotations

import json
import uuid

from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.mcp.audit import run_mcp_operation
from services.platform_api.src.mcp.auth import MCP_SCOPE_READ, McpAuthContext
from services.platform_api.src.models.enums import AuditAction
from services.platform_api.src.schemas.dataset import DatasetVersionRead
from services.platform_api.src.schemas.run import TrainingRunRead
from services.platform_api.src.schemas.team import ProjectRead
from services.platform_api.src.services.dataset_service import DatasetService
from services.platform_api.src.services.lineage_service import LineageService
from services.platform_api.src.services.mlflow_service import MLflowService
from services.platform_api.src.services.model_service import ModelService
from services.platform_api.src.services.team_service import TeamService
from services.platform_api.src.services.training_run_service import TrainingRunService


def register_resources(mcp: MCPServer) -> None:
    """Register provenancehub:// MCP resource endpoints."""

    @mcp.resource(
        "provenancehub://projects",
        name="sovereign_projects",
        description="JSON list of ProvenanceHub projects accessible to the caller.",
        mime_type="application/json",
    )
    async def projects_resource() -> str:
        async def _op(session: AsyncSession, ctx: McpAuthContext) -> str:
            service = TeamService(session)
            items, total = await service.list_projects(current_user=ctx.user, offset=0, limit=100)
            return json.dumps(
                {
                    "items": [ProjectRead.model_validate(p).model_dump(mode="json") for p in items],
                    "total": total,
                },
                indent=2,
            )

        return await run_mcp_operation(
            tool_name="resource:projects",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Project",
            handler=_op,
        )

    @mcp.resource(
        "provenancehub://models/{model_id}/card",
        name="provenancehub_model_card",
        description="Markdown Model Card content for a registered ProvenanceHub model.",
        mime_type="text/markdown",
    )
    async def model_card_resource(model_id: str) -> str:
        parsed_id = uuid.UUID(model_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> str:
            service = ModelService(session)
            model = await service.get_model(parsed_id, current_user=ctx.user)
            return model.model_card or f"# {model.name}\n\n_No model card content recorded._\n"

        return await run_mcp_operation(
            tool_name="resource:model_card",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Model",
            resource_id=model_id,
            handler=_op,
        )

    @mcp.resource(
        "provenancehub://models/{model_id}/versions/{version_id}/lineage",
        name="provenancehub_model_version_lineage",
        description="Deterministic backward lineage graph JSON for a model version.",
        mime_type="application/json",
    )
    async def model_lineage_resource(model_id: str, version_id: str) -> str:
        parsed_model_id = uuid.UUID(model_id)
        parsed_version_id = uuid.UUID(version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> str:
            model_service = ModelService(session)
            await model_service.get_model(parsed_model_id, current_user=ctx.user)
            lineage_service = LineageService(session)
            graph = await lineage_service.get_model_version_lineage(
                model_id=parsed_model_id,
                version_id=parsed_version_id,
            )
            return json.dumps(graph.model_dump(mode="json"), indent=2)

        return await run_mcp_operation(
            tool_name="resource:model_lineage",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Lineage",
            resource_id=version_id,
            handler=_op,
        )

    @mcp.resource(
        "provenancehub://datasets/{dataset_id}/versions/{version_id}",
        name="sovereign_dataset_version",
        description="Dataset version metadata including lakeFS commit and SHA-256 checksum.",
        mime_type="application/json",
    )
    async def dataset_version_resource(dataset_id: str, version_id: str) -> str:
        parsed_dataset_id = uuid.UUID(dataset_id)
        parsed_version_id = uuid.UUID(version_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> str:
            service = DatasetService(session)
            await service.get_dataset(parsed_dataset_id, current_user=ctx.user)
            dv = await service.get_dataset_version(parsed_version_id)
            return json.dumps(DatasetVersionRead.model_validate(dv).model_dump(mode="json"), indent=2)

        return await run_mcp_operation(
            tool_name="resource:dataset_version",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="DatasetVersion",
            resource_id=version_id,
            handler=_op,
        )

    @mcp.resource(
        "provenancehub://runs/{run_id}",
        name="provenancehub_training_run",
        description="Training run parameters, metrics, and MLflow linkage JSON.",
        mime_type="application/json",
    )
    async def training_run_resource(run_id: str) -> str:
        parsed_run_id = uuid.UUID(run_id)

        async def _op(session: AsyncSession, ctx: McpAuthContext) -> str:
            service = TrainingRunService(session=session, mlflow_service=MLflowService())
            run = await service.get_run(parsed_run_id, current_user=ctx.user)
            return json.dumps(TrainingRunRead.model_validate(run).model_dump(mode="json"), indent=2)

        return await run_mcp_operation(
            tool_name="resource:training_run",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="TrainingRun",
            resource_id=run_id,
            handler=_op,
        )
