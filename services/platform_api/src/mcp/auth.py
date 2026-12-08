"""Strict authentication, token-scope enforcement, and DNS-rebinding guard for MCP."""

from __future__ import annotations

import hashlib
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import Settings, get_settings
from services.platform_api.src.core.exceptions import AuthenticationError, ForbiddenError
from services.platform_api.src.models.user import ApiToken, User
from services.platform_api.src.services.auth_service import AuthService

MCP_SCOPE_READ = "mcp:read"
MCP_SCOPE_WRITE = "mcp:write"
MCP_SCOPE_GOVERNANCE = "mcp:governance"
VALID_MCP_SCOPES = frozenset({MCP_SCOPE_READ, MCP_SCOPE_WRITE, MCP_SCOPE_GOVERNANCE, "*", "mcp:*"})


@dataclass(frozen=True, slots=True)
class McpTransportMeta:
    """HTTP transport metadata extracted by the MCP ASGI wrapper."""

    authorization: str | None = None
    origin: str | None = None
    host: str | None = None
    client_ip: str | None = None
    user_agent: str | None = None


@dataclass(frozen=True, slots=True)
class McpAuthContext:
    """Authenticated caller context for an MCP invocation."""

    user: User
    scopes: frozenset[str] = field(default_factory=frozenset)
    token_prefix: str = "jwt"
    client_ip: str | None = None
    user_agent: str | None = None

    def has_scope(self, required_scope: str) -> bool:
        """Check whether the caller's token grants the required MCP scope."""
        if "*" in self.scopes or "mcp:*" in self.scopes:
            return True
        if required_scope == MCP_SCOPE_READ and (
            MCP_SCOPE_WRITE in self.scopes or MCP_SCOPE_GOVERNANCE in self.scopes
        ):
            return True
        return required_scope in self.scopes


_mcp_transport_meta: ContextVar[McpTransportMeta | None] = ContextVar(
    "mcp_transport_meta", default=None
)


def set_mcp_transport_meta(meta: McpTransportMeta) -> object:
    """Bind transport metadata for the current async task."""
    return _mcp_transport_meta.set(meta)


def reset_mcp_transport_meta(token: object) -> None:
    """Reset transport metadata ContextVar using its token."""
    _mcp_transport_meta.reset(token)  # type: ignore[arg-type]


def get_mcp_transport_meta() -> McpTransportMeta:
    """Return transport metadata for the current async task."""
    return _mcp_transport_meta.get() or McpTransportMeta()


def is_origin_allowed(origin: str | None, settings: Settings | None = None) -> bool:
    """Validate Origin header against configured MCP_ALLOWED_ORIGINS (DNS rebinding guard)."""
    if not origin:
        # Non-browser CLI / SDK clients typically omit Origin
        return True
    cfg = settings or get_settings()
    if "*" in cfg.MCP_ALLOWED_ORIGINS:
        return True
    normalized_origin = origin.rstrip("/").lower()
    allowed = {o.rstrip("/").lower() for o in cfg.MCP_ALLOWED_ORIGINS}
    if normalized_origin in allowed:
        return True
    parsed = urlparse(normalized_origin)
    origin_host = parsed.netloc.lower()
    allowed_hosts = {urlparse(o).netloc.lower() for o in allowed if urlparse(o).netloc}
    return origin_host in allowed_hosts


async def authenticate_mcp_caller(
    session: AsyncSession,
    authorization: str | None = None,
    settings: Settings | None = None,
) -> McpAuthContext:
    """Strictly authenticate an MCP caller using Bearer sov_ API token or JWT.

    Rejects X-User-ID, query tokens, and anonymous test-mode fallbacks.
    """
    cfg = settings or get_settings()
    meta = get_mcp_transport_meta()
    auth_header = authorization if authorization is not None else meta.authorization

    if not auth_header or not auth_header.lower().startswith("bearer "):
        raise AuthenticationError("Valid Bearer token (sov_ API token or JWT) is required for MCP.")

    raw_token = auth_header[7:].strip()
    if not raw_token:
        raise AuthenticationError("Bearer token cannot be empty.")

    # 1. Personal API Token (prefix 'sov_')
    if raw_token.startswith("sov_"):
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        stmt = select(ApiToken).where(ApiToken.token_hash == token_hash)
        res = await session.execute(stmt)
        api_token = res.scalar_one_or_none()
        if api_token is None:
            raise AuthenticationError("Invalid or unknown API token.")
        if api_token.is_revoked:
            raise AuthenticationError("API token has been revoked.")

        now_utc = datetime.now(UTC)
        token_exp = api_token.expires_at
        if token_exp.tzinfo is None:
            token_exp = token_exp.replace(tzinfo=UTC)
        if token_exp < now_utc:
            raise AuthenticationError("API token has expired.")

        api_token.last_used_at = now_utc
        session.add(api_token)
        await session.flush()

        user = await session.get(User, api_token.user_id)
        if not user or not user.is_active:
            raise AuthenticationError("User associated with API token is inactive or disabled.")

        raw_scopes = [str(s).strip().lower() for s in (api_token.scopes or []) if str(s).strip()]
        if not raw_scopes and not cfg.MCP_REQUIRE_EXPLICIT_SCOPE:
            raw_scopes = [MCP_SCOPE_READ]

        return McpAuthContext(
            user=user,
            scopes=frozenset(raw_scopes),
            token_prefix=api_token.token_prefix,
            client_ip=meta.client_ip,
            user_agent=meta.user_agent,
        )

    # 2. JSON Web Token (3 dot-separated segments)
    if raw_token.count(".") == 2:
        auth_service = AuthService(session=session)
        claims = auth_service.verify_token(raw_token)
        user = await auth_service.get_or_create_user_from_claims(claims)
        if not user.is_active:
            raise AuthenticationError("User account is inactive or disabled.")
        return McpAuthContext(
            user=user,
            scopes=frozenset({MCP_SCOPE_READ, MCP_SCOPE_WRITE, MCP_SCOPE_GOVERNANCE}),
            token_prefix="jwt",
            client_ip=meta.client_ip,
            user_agent=meta.user_agent,
        )

    raise AuthenticationError(
        "Invalid MCP credentials format. Must be a valid Bearer JWT or sov_ API token."
    )


def enforce_mcp_scope(ctx: McpAuthContext, required_scope: str) -> None:
    """Enforce that the caller's token includes the required MCP scope."""
    if not ctx.has_scope(required_scope):
        raise ForbiddenError(
            f"API token '{ctx.token_prefix}' lacks required MCP scope '{required_scope}'."
        )
