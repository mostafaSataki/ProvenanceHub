"""API integration tests for the mounted ProvenanceHub MCP Streamable HTTP server."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.main import create_app
from services.platform_api.src.mcp import audit as mcp_audit
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.model import Model
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import ApiToken, User


@pytest.fixture
async def mcp_test_env(monkeypatch: pytest.MonkeyPatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    raw_write_token = "sov_integration_write_123456"
    raw_read_token = "sov_integration_read_123456"

    async with factory() as session:
        user = User(
            id=uuid.uuid4(),
            username="eng_mcp",
            email="eng_mcp@provenancehub.local",
            full_name="MCP Engineer",
            role=UserRole.ML_ENGINEER,
            is_active=True,
        )
        session.add(user)
        await session.flush()

        team = Team(id=uuid.uuid4(), name="Core AI", description="Core team")
        session.add(team)
        await session.flush()

        session.add(TeamMember(team_id=team.id, user_id=user.id, role="OWNER"))
        project = Project(
            id=uuid.uuid4(),
            team_id=team.id,
            name="LLM-Eval",
            description="Eval project",
            created_by=user.id,
        )
        session.add(project)
        await session.flush()

        model = Model(
            id=uuid.uuid4(),
            project_id=project.id,
            name="sovereign-7b",
            framework="PyTorch",
            architecture="Llama",
            model_card="# Sovereign 7B\nInitial card.",
            owner_id=user.id,
        )
        session.add(model)

        session.add_all(
            [
                ApiToken(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    name="mcp-write",
                    token_hash=hashlib.sha256(raw_write_token.encode()).hexdigest(),
                    token_prefix="sov_intw",
                    scopes=["mcp:read", "mcp:write", "mcp:governance"],
                    expires_at=datetime.now(UTC) + timedelta(days=7),
                    is_revoked=False,
                ),
                ApiToken(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    name="mcp-read",
                    token_hash=hashlib.sha256(raw_read_token.encode()).hexdigest(),
                    token_prefix="sov_intr",
                    scopes=["mcp:read"],
                    expires_at=datetime.now(UTC) + timedelta(days=7),
                    is_revoked=False,
                ),
            ]
        )
        await session.commit()
        model_id = str(model.id)
        project_id = str(project.id)

    monkeypatch.setattr(mcp_audit, "get_sessionmaker", lambda: factory)
    app = create_app()
    yield app, raw_write_token, raw_read_token, project_id, model_id

    await engine.dispose()


def _rpc(method: str, params: dict | None = None, req_id: int = 1) -> dict:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        payload["params"] = params
    return payload


@pytest.mark.asyncio
async def test_mcp_http_lifecycle_tools_resources_and_guards(mcp_test_env) -> None:
    app, write_token, read_token, project_id, model_id = mcp_test_env
    settings = get_settings()
    mcp_url = f"{settings.MCP_PATH}/"
    headers = {
        "Authorization": f"Bearer {write_token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        # 1. Origin guard blocks disallowed origin
        bad_origin = await client.post(
            mcp_url,
            json=_rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1.0"}}),
            headers={**headers, "Origin": "https://evil.example.com"},
        )
        assert bad_origin.status_code == 403

        # 2. Initialize succeeds
        init_resp = await client.post(
            mcp_url,
            json=_rpc(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            ),
            headers=headers,
        )
        assert init_resp.status_code == 200
        init_body = init_resp.json()
        assert init_body["result"]["serverInfo"]["name"] == "ProvenanceHub"

        # 3. List tools, resources, and prompts
        tools_resp = await client.post(mcp_url, json=_rpc("tools/list", req_id=2), headers=headers)
        assert tools_resp.status_code == 200
        tool_names = {t["name"] for t in tools_resp.json()["result"]["tools"]}
        assert {"list_projects", "search_models", "get_model_card", "update_model_card", "trace_lineage_backward"}.issubset(tool_names)

        prompts_resp = await client.post(mcp_url, json=_rpc("prompts/list", req_id=3), headers=headers)
        assert prompts_resp.status_code == 200
        prompt_names = {p["name"] for p in prompts_resp.json()["result"]["prompts"]}
        assert "audit_model_readiness" in prompt_names

        # 4. Call list_projects & search_models
        proj_resp = await client.post(
            mcp_url,
            json=_rpc("tools/call", {"name": "list_projects", "arguments": {}}, req_id=4),
            headers=headers,
        )
        assert proj_resp.status_code == 200
        assert "LLM-Eval" in proj_resp.text

        # 5. Read model card and update with optimistic concurrency
        card_resp = await client.post(
            mcp_url,
            json=_rpc("tools/call", {"name": "get_model_card", "arguments": {"model_id": model_id}}, req_id=5),
            headers=headers,
        )
        assert card_resp.status_code == 200
        card_data = card_resp.json()["result"]["structuredContent"]
        expected_ts = card_data["updated_at"]

        upd_resp = await client.post(
            mcp_url,
            json=_rpc(
                "tools/call",
                {
                    "name": "update_model_card",
                    "arguments": {
                        "model_id": model_id,
                        "markdown_content": "# Sovereign 7B\nUpdated via MCP.",
                        "expected_updated_at": expected_ts,
                    },
                },
                req_id=6,
            ),
            headers=headers,
        )
        assert upd_resp.status_code == 200
        assert "Updated via MCP." in upd_resp.text

        # 6. Stale updated_at triggers 409 conflict error
        stale_resp = await client.post(
            mcp_url,
            json=_rpc(
                "tools/call",
                {
                    "name": "update_model_card",
                    "arguments": {
                        "model_id": model_id,
                        "markdown_content": "# Stale",
                        "expected_updated_at": expected_ts,
                    },
                },
                req_id=7,
            ),
            headers=headers,
        )
        assert stale_resp.status_code == 200
        assert stale_resp.json()["result"]["isError"] is True
        assert "409" in stale_resp.text

        # 7. Read-only token cannot call update_model_card
        ro_resp = await client.post(
            mcp_url,
            json=_rpc(
                "tools/call",
                {
                    "name": "update_model_card",
                    "arguments": {
                        "model_id": model_id,
                        "markdown_content": "# Blocked",
                        "expected_updated_at": expected_ts,
                    },
                },
                req_id=8,
            ),
            headers={**headers, "Authorization": f"Bearer {read_token}"},
        )
        assert ro_resp.status_code == 200
        assert ro_resp.json()["result"]["isError"] is True
        assert "403" in ro_resp.text

        # 8. Governance mutation blocked by default MCP_ALLOW_GOVERNANCE_MUTATIONS=False
        gov_resp = await client.post(
            mcp_url,
            json=_rpc(
                "tools/call",
                {
                    "name": "decide_model_approval",
                    "arguments": {
                        "approval_id": str(uuid.uuid4()),
                        "decision": "APPROVED",
                        "notes": "Auto",
                    },
                },
                req_id=9,
            ),
            headers=headers,
        )
        assert gov_resp.status_code == 200
        assert gov_resp.json()["result"]["isError"] is True
        assert "MCP_ALLOW_GOVERNANCE_MUTATIONS=false" in gov_resp.text
