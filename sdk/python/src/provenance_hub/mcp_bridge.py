"""Local stdio MCP bridge wrapping ProvenanceHubClient for IDE and desktop agents.

This bridge never connects directly to PostgreSQL, RustFS, or lakeFS. It forwards all
authenticated calls to ProvenanceHub Platform API over HTTP/HTTPS using PROVENANCE_HUB_AUTH_TOKEN.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer

from provenance_hub.client import ProvenanceHubClient


def _get_client() -> ProvenanceHubClient:
    """Create a ProvenanceHubClient configured from environment variables."""
    api_url = os.getenv("PROVENANCE_HUB_API_URL", "http://localhost:3336")
    auth_token = os.getenv("PROVENANCE_HUB_AUTH_TOKEN")
    if not auth_token:
        raise RuntimeError(
            "PROVENANCE_HUB_AUTH_TOKEN environment variable (sov_ API token or JWT) is required."
        )
    return ProvenanceHubClient(api_url=api_url, auth_token=auth_token)


def create_bridge_server(client_factory: Callable[[], ProvenanceHubClient] = _get_client) -> MCPServer:
    """Create a local stdio MCPServer backed by ProvenanceHubClient."""
    mcp = MCPServer(
        name="ProvenanceHub-Bridge",
        title="ProvenanceHub Local stdio MCP Bridge",
        description="Local stdio MCP bridge communicating with ProvenanceHub Platform API.",
        version="1.0.0",
    )

    @mcp.tool(name="list_projects", description="List accessible ProvenanceHub projects.")
    def list_projects(team_id: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        with client_factory() as client:
            return client.list_projects(team_id=team_id, limit=limit, offset=offset)

    @mcp.tool(name="search_models", description="List or search ProvenanceHub catalog models.")
    def search_models(
        project_id: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        with client_factory() as client:
            res = client.list_models(project_id=project_id, limit=limit, offset=offset)
            if query:
                q = query.strip().lower()
                items = [
                    m
                    for m in res.get("items", [])
                    if q in str(m.get("name", "")).lower()
                    or q in str(m.get("description", "")).lower()
                    or q in str(m.get("framework", "")).lower()
                ]
                return {"items": items, "total": len(items), "limit": limit, "offset": offset}
            return res

    @mcp.tool(name="get_model_detail", description="Get model metadata and versions by model_id.")
    def get_model_detail(model_id: str, state: str | None = None, versions_limit: int = 20) -> dict[str, Any]:
        with client_factory() as client:
            model = client.get_model(model_id)
            versions = client.list_model_versions(model_id, state=state, limit=versions_limit)
            return {
                "model": model,
                "versions": versions.get("items", []),
                "total_versions": versions.get("total", len(versions.get("items", []))),
            }

    @mcp.tool(name="get_model_card", description="Get Markdown model card and updated_at token.")
    def get_model_card(model_id: str) -> dict[str, Any]:
        with client_factory() as client:
            model = client.get_model(model_id)
            return {
                "model_id": model.get("id"),
                "name": model.get("name"),
                "model_card": model.get("model_card") or "",
                "updated_at": model.get("updated_at"),
            }

    @mcp.tool(name="update_model_card", description="Update Markdown model card with optimistic lock.")
    def update_model_card(
        model_id: str,
        markdown_content: str,
        expected_updated_at: str,
    ) -> dict[str, Any]:
        with client_factory() as client:
            return client.update_model_card(
                model_id=model_id,
                model_card=markdown_content,
                updated_at=expected_updated_at,
            )

    @mcp.tool(name="list_datasets", description="List datasets in the ProvenanceHub catalog.")
    def list_datasets(project_id: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        with client_factory() as client:
            return client.list_datasets(project_id=project_id, limit=limit, offset=offset)

    @mcp.tool(name="get_dataset_version", description="Get dataset version metadata and lakeFS commit.")
    def get_dataset_version(version_id: str) -> dict[str, Any]:
        with client_factory() as client:
            return client.get_dataset_version(version_id)

    @mcp.tool(name="preview_dataset_rows", description="Preview up to 20 sample rows of a dataset version.")
    def preview_dataset_rows(version_id: str, limit: int = 10) -> dict[str, Any]:
        with client_factory() as client:
            return client.get_dataset_preview(version_id, limit=max(1, min(limit, 20)))

    @mcp.tool(name="list_training_runs", description="List training runs.")
    def list_training_runs(
        experiment_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        with client_factory() as client:
            return client.list_runs(
                experiment_id=experiment_id, status=status, limit=limit, offset=offset
            )

    @mcp.tool(name="get_training_run", description="Get training run details by run_id.")
    def get_training_run(run_id: str) -> dict[str, Any]:
        with client_factory() as client:
            return client.get_run(run_id)

    @mcp.tool(name="trace_lineage_backward", description="Trace backward lineage for a model_version_id.")
    def trace_lineage_backward(model_version_id: str) -> dict[str, Any]:
        with client_factory() as client:
            return client.get_lineage_trace_backward(model_version_id)

    @mcp.tool(name="trace_lineage_forward", description="Trace forward lineage from a dataset_version_id.")
    def trace_lineage_forward(dataset_version_id: str) -> dict[str, Any]:
        with client_factory() as client:
            return client.get_lineage_trace_forward(dataset_version_id)

    @mcp.tool(name="list_approvals", description="List governance approval requests.")
    def list_approvals(limit: int = 50, offset: int = 0) -> dict[str, Any]:
        with client_factory() as client:
            return client.list_approvals(limit=limit, offset=offset)

    @mcp.tool(name="get_artifact_download_url", description="Get presigned download URL for model or dataset version.")
    def get_artifact_download_url(resource_type: str, resource_id: str) -> dict[str, Any]:
        normalized = resource_type.strip().lower()
        with client_factory() as client:
            if normalized == "model_version":
                return client.get_model_download_url(resource_id)
            if normalized == "dataset_version":
                return client.get_dataset_download_url(resource_id)
            raise ValueError("resource_type must be 'model_version' or 'dataset_version'.")

    @mcp.resource("provenancehub://projects", mime_type="application/json")
    def projects_resource() -> str:
        with client_factory() as client:
            return json.dumps(client.list_projects(limit=100), indent=2)

    return mcp


def main() -> None:
    """Entrypoint for `provenance-hub-mcp` stdio server."""
    server = create_bridge_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
