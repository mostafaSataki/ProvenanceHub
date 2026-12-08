"""Unit tests for the ProvenanceHub SDK local stdio MCP bridge."""

from __future__ import annotations

import pytest
from provenance_hub.mcp_bridge import create_bridge_server


class _FakeClient:
    def __enter__(self) -> _FakeClient:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def list_projects(self, team_id=None, limit=50, offset=0):
        return {"items": [{"id": "p1", "name": "Vision"}], "total": 1}

    def list_models(self, project_id=None, limit=50, offset=0):
        return {
            "items": [
                {"id": "m1", "name": "resnet-sovereign", "framework": "PyTorch"},
                {"id": "m2", "name": "bert-fa", "framework": "PyTorch"},
            ],
            "total": 2,
        }

    def get_model_download_url(self, version_id):
        return {"download_url": f"http://rustfs.local/official-models/{version_id}"}

    def get_dataset_download_url(self, version_id):
        return {"download_url": f"http://rustfs.local/datasets/{version_id}"}


@pytest.mark.asyncio
async def test_sdk_bridge_tools_and_filtering() -> None:
    server = create_bridge_server(client_factory=_FakeClient)
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert {"list_projects", "search_models", "get_artifact_download_url"}.issubset(tool_names)

    res = await server.call_tool("search_models", {"query": "bert"})
    # call_tool returns a sequence of content blocks or tuple depending on mcp version
    text = str(res)
    assert "bert-fa" in text
    assert "resnet-sovereign" not in text

    dl = await server.call_tool(
        "get_artifact_download_url",
        {"resource_type": "model_version", "resource_id": "v1"},
    )
    assert "rustfs.local/official-models/v1" in str(dl)
