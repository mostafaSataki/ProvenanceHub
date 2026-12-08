"""Unit tests for MCP strict authentication, token scopes, Origin guard, and audit logging."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.config import Settings
from services.platform_api.src.core.exceptions import AuthenticationError, ForbiddenError
from services.platform_api.src.core.metrics import get_metrics_registry
from services.platform_api.src.core.security.jwt import encode_jwt
from services.platform_api.src.mcp import audit as mcp_audit
from services.platform_api.src.mcp.auth import (
    MCP_SCOPE_GOVERNANCE,
    MCP_SCOPE_READ,
    MCP_SCOPE_WRITE,
    McpAuthContext,
    McpTransportMeta,
    authenticate_mcp_caller,
    enforce_mcp_scope,
    is_origin_allowed,
    reset_mcp_transport_meta,
    set_mcp_transport_meta,
)
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.user import ApiToken, User


@pytest.fixture
async def async_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


def test_origin_guard_allows_configured_and_blocks_unknown() -> None:
    cfg = Settings(MCP_ALLOWED_ORIGINS=["http://localhost:3336", "http://sataki.local:3336"])
    assert is_origin_allowed(None, cfg) is True
    assert is_origin_allowed("http://localhost:3336", cfg) is True
    assert is_origin_allowed("http://sataki.local:3336/", cfg) is True
    assert is_origin_allowed("https://evil.example.com", cfg) is False


def test_scope_hierarchy() -> None:
    dummy_user = User(
        id=uuid.uuid4(),
        username="alice",
        email="alice@provenancehub.local",
        full_name="Alice",
        role=UserRole.ML_ENGINEER,
        is_active=True,
    )
    read_ctx = McpAuthContext(user=dummy_user, scopes=frozenset({MCP_SCOPE_READ}), token_prefix="sov_1")
    assert read_ctx.has_scope(MCP_SCOPE_READ) is True
    assert read_ctx.has_scope(MCP_SCOPE_WRITE) is False
    assert read_ctx.has_scope(MCP_SCOPE_GOVERNANCE) is False

    write_ctx = McpAuthContext(user=dummy_user, scopes=frozenset({MCP_SCOPE_WRITE}), token_prefix="sov_2")
    assert write_ctx.has_scope(MCP_SCOPE_READ) is True
    assert write_ctx.has_scope(MCP_SCOPE_WRITE) is True
    assert write_ctx.has_scope(MCP_SCOPE_GOVERNANCE) is False

    with pytest.raises(ForbiddenError):
        enforce_mcp_scope(read_ctx, MCP_SCOPE_WRITE)


@pytest.mark.asyncio
async def test_authenticate_mcp_caller_sov_token_and_jwt(async_session_factory) -> None:
    raw_token = "sov_test_valid_token_123456"
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    async with async_session_factory() as session:
        user = User(
            id=uuid.uuid4(),
            username="ml_eng",
            email="ml@provenancehub.local",
            full_name="ML Engineer",
            role=UserRole.ML_ENGINEER,
            is_active=True,
        )
        session.add(user)
        await session.flush()

        valid_token = ApiToken(
            id=uuid.uuid4(),
            user_id=user.id,
            name="mcp-read",
            token_hash=token_hash,
            token_prefix="sov_test",
            scopes=[MCP_SCOPE_READ],
            expires_at=datetime.now(UTC) + timedelta(days=7),
            is_revoked=False,
        )
        expired_raw = "sov_test_expired_123456"
        expired_token = ApiToken(
            id=uuid.uuid4(),
            user_id=user.id,
            name="mcp-expired",
            token_hash=hashlib.sha256(expired_raw.encode()).hexdigest(),
            token_prefix="sov_exp",
            scopes=[MCP_SCOPE_READ],
            expires_at=datetime.now(UTC) - timedelta(days=1),
            is_revoked=False,
        )
        revoked_raw = "sov_test_revoked_123456"
        revoked_token = ApiToken(
            id=uuid.uuid4(),
            user_id=user.id,
            name="mcp-revoked",
            token_hash=hashlib.sha256(revoked_raw.encode()).hexdigest(),
            token_prefix="sov_rev",
            scopes=[MCP_SCOPE_READ],
            expires_at=datetime.now(UTC) + timedelta(days=7),
            is_revoked=True,
        )
        session.add_all([valid_token, expired_token, revoked_token])
        await session.commit()

        # Missing credentials must fail (no test-mode anonymous fallback in MCP)
        with pytest.raises(AuthenticationError):
            await authenticate_mcp_caller(session, authorization=None)

        # Revoked & expired tokens must fail
        with pytest.raises(AuthenticationError):
            await authenticate_mcp_caller(session, authorization=f"Bearer {expired_raw}")
        with pytest.raises(AuthenticationError):
            await authenticate_mcp_caller(session, authorization=f"Bearer {revoked_raw}")

        # Valid sov_ token succeeds with exact scopes
        ctx = await authenticate_mcp_caller(session, authorization=f"Bearer {raw_token}")
        assert ctx.user.username == "ml_eng"
        assert MCP_SCOPE_READ in ctx.scopes
        assert MCP_SCOPE_WRITE not in ctx.scopes

        # Valid JWT succeeds
        cfg = Settings()
        jwt_token = encode_jwt(
            {"sub": str(user.id), "username": user.username, "role": user.role.value},
            secret_key=cfg.JWT_SECRET_KEY,
        )
        jwt_ctx = await authenticate_mcp_caller(
            session, authorization=f"Bearer {jwt_token}", settings=cfg
        )
        assert jwt_ctx.user.id == user.id
        assert jwt_ctx.has_scope(MCP_SCOPE_WRITE)


@pytest.mark.asyncio
async def test_run_mcp_operation_records_audit_and_metrics(
    async_session_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw_token = "sov_audit_token_999"
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    async with async_session_factory() as session:
        user = User(
            id=uuid.uuid4(),
            username="auditee",
            email="auditee@provenancehub.local",
            full_name="Auditee",
            role=UserRole.ML_ENGINEER,
            is_active=True,
        )
        session.add(user)
        await session.flush()
        session.add(
            ApiToken(
                id=uuid.uuid4(),
                user_id=user.id,
                name="audit-test",
                token_hash=token_hash,
                token_prefix="sov_aud",
                scopes=[MCP_SCOPE_READ],
                expires_at=datetime.now(UTC) + timedelta(days=1),
                is_revoked=False,
            )
        )
        await session.commit()

    monkeypatch.setattr(mcp_audit, "get_sessionmaker", lambda: async_session_factory)
    token_ctx = set_mcp_transport_meta(
        McpTransportMeta(authorization=f"Bearer {raw_token}", client_ip="10.10.1.5")
    )
    try:
        async def _ok_handler(session: AsyncSession, ctx: McpAuthContext) -> dict[str, str]:
            return {"user": ctx.user.username}

        res = await mcp_audit.run_mcp_operation(
            tool_name="unit_test_read",
            required_scope=MCP_SCOPE_READ,
            audit_action=AuditAction.LOGIN,
            resource_type="Project",
            handler=_ok_handler,
        )
        assert res == {"user": "auditee"}

        # Scope violation should raise McpToolError and log denied AuditEvent
        with pytest.raises(mcp_audit.McpToolError, match="403"):
            await mcp_audit.run_mcp_operation(
                tool_name="unit_test_write",
                required_scope=MCP_SCOPE_WRITE,
                audit_action=AuditAction.UPDATE,
                resource_type="Model",
                handler=_ok_handler,
                is_write=True,
            )
    finally:
        reset_mcp_transport_meta(token_ctx)

    async with async_session_factory() as verify_session:
        events = (await verify_session.execute(select(AuditEvent))).scalars().all()
        assert len(events) == 2
        assert events[0].details["channel"] == "mcp"
        assert events[0].details["status"] == "ok"
        assert events[1].details["status"] == "denied"

    reg = get_metrics_registry()
    assert reg.mcp_requests.get({"tool": "unit_test_read", "status": "ok"}) >= 1.0
    assert reg.mcp_requests.get({"tool": "unit_test_write", "status": "denied"}) >= 1.0
