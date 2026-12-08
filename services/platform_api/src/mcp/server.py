"""ProvenanceHub MCPServer factory and ASGI Streamable HTTP wrapper."""

from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from services.platform_api.src.core.config import Settings, get_settings
from services.platform_api.src.mcp.auth import (
    McpTransportMeta,
    is_origin_allowed,
    reset_mcp_transport_meta,
    set_mcp_transport_meta,
)
from services.platform_api.src.mcp.prompts import register_prompts
from services.platform_api.src.mcp.resources import register_resources
from services.platform_api.src.mcp.tools import register_all_tools


def create_mcp_server() -> MCPServer:
    """Create and configure the ProvenanceHub MCPServer with all tools, resources, and prompts."""
    mcp = MCPServer(
        name="ProvenanceHub",
        title="ProvenanceHub Governance & Model Registry MCP Server",
        description=(
            "Air-gapped enterprise AI governance MCP server for models, datasets (lakeFS), "
            "training runs (MLflow), lineage, evaluations, approvals, and audit trails."
        ),
        instructions=(
            "Always authenticate with a scoped Bearer sov_ API token or JWT. "
            "Use get_model_card before update_model_card to obtain expected_updated_at."
        ),
        version="1.0.0",
    )
    register_all_tools(mcp)
    register_resources(mcp)
    register_prompts(mcp)
    return mcp


class McpSecurityAndContextMiddleware:
    """ASGI middleware enforcing Origin guard and binding HTTP auth headers to ContextVar."""

    def __init__(self, app: Any, settings: Settings | None = None) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        origin = headers.get("origin")
        cfg = self.settings or get_settings()

        if not is_origin_allowed(origin, cfg):
            body = json.dumps(
                {
                    "type": "about:blank",
                    "title": "Forbidden Origin",
                    "status": 403,
                    "detail": f"Origin '{origin}' is not permitted by MCP_ALLOWED_ORIGINS.",
                }
            ).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": 403,
                    "headers": [
                        (b"content-type", b"application/problem+json"),
                        (b"content-length", str(len(body)).encode("ascii")),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        client = scope.get("client")
        client_ip = client[0] if isinstance(client, (tuple, list)) and client else None
        forwarded_for = headers.get("x-forwarded-for")
        if forwarded_for:
            client_ip = forwarded_for.split(",")[0].strip()

        meta = McpTransportMeta(
            authorization=headers.get("authorization"),
            origin=origin,
            host=headers.get("host"),
            client_ip=client_ip,
            user_agent=headers.get("user-agent"),
        )
        token = set_mcp_transport_meta(meta)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_mcp_transport_meta(token)


def create_mcp_asgi_app(mcp_server: MCPServer | None = None) -> Any:
    """Build the Streamable HTTP ASGI application wrapped with Origin and ContextVar security."""
    server = mcp_server or create_mcp_server()
    starlette_app = server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return McpSecurityAndContextMiddleware(starlette_app)
