"""Model Context Protocol (MCP) server package for ProvenanceHub."""

from services.platform_api.src.mcp.server import create_mcp_asgi_app, create_mcp_server

__all__ = ["create_mcp_asgi_app", "create_mcp_server"]
