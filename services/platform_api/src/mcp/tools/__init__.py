"""MCP tool registration helpers for ProvenanceHub."""

from mcp.server.mcpserver import MCPServer

from services.platform_api.src.mcp.tools.read_tools import register_read_tools
from services.platform_api.src.mcp.tools.write_tools import register_write_tools


def register_all_tools(mcp: MCPServer) -> None:
    """Register all read, write, and governance MCP tools on the server."""
    register_read_tools(mcp)
    register_write_tools(mcp)


__all__ = ["register_all_tools", "register_read_tools", "register_write_tools"]
