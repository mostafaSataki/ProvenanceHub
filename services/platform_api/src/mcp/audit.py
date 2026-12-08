"""Centralized MCP execution, audit logging, Prometheus metrics, and safe error mapping."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.db import get_sessionmaker
from services.platform_api.src.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    ForbiddenError,
    ImmutabilityViolationError,
    PlatformError,
    PreconditionRequiredError,
    StateTransitionError,
)
from services.platform_api.src.core.metrics import record_mcp_request
from services.platform_api.src.mcp.auth import (
    MCP_SCOPE_READ,
    McpAuthContext,
    authenticate_mcp_caller,
    enforce_mcp_scope,
)
from services.platform_api.src.models.enums import AuditAction
from services.platform_api.src.services.audit_service import AuditService

logger = logging.getLogger(__name__)


class McpToolError(ToolError):
    """Sanitized error surfaced to MCP clients without leaking internal tracebacks."""


def _status_code_for_error(exc: PlatformError) -> int:
    """Map ProvenanceHub domain exceptions to HTTP-equivalent status codes."""
    explicit = getattr(exc, "status_code", None)
    if isinstance(explicit, int):
        return explicit
    if isinstance(exc, AuthenticationError):
        return 401
    if isinstance(exc, (AuthorizationError, ForbiddenError)):
        return 403
    if isinstance(exc, EntityNotFoundError):
        return 404
    if isinstance(
        exc,
        (EntityAlreadyExistsError, StateTransitionError, ImmutabilityViolationError),
    ):
        return 409
    if isinstance(exc, PreconditionRequiredError):
        return 428
    if isinstance(exc, BadRequestError):
        return 400
    return 400


def _error_message(exc: PlatformError) -> str:
    """Extract sanitized message from a PlatformError."""
    detail = getattr(exc, "detail", None)
    return str(detail) if detail else exc.message


async def run_mcp_operation[T](
    *,
    tool_name: str,
    required_scope: str,
    audit_action: AuditAction,
    resource_type: str,
    resource_id: str = "catalog",
    handler: Callable[[AsyncSession, McpAuthContext], Awaitable[T]],
    is_write: bool = False,
) -> T:
    """Execute an MCP operation inside a managed DB session with auth, RBAC, audit, and metrics."""
    settings = get_settings()
    session_factory = get_sessionmaker()
    start = time.perf_counter()

    async with session_factory() as session:
        ctx: McpAuthContext | None = None
        audit_user_id = None
        audit_user_name: str | None = None
        audit_token_prefix: str | None = None
        audit_client_ip: str | None = None
        audit_user_agent: str | None = None
        status_label = "ok"
        try:
            ctx = await authenticate_mcp_caller(session, settings=settings)
            audit_user_id = ctx.user.id
            audit_user_name = ctx.user.username
            audit_token_prefix = ctx.token_prefix
            audit_client_ip = ctx.client_ip
            audit_user_agent = ctx.user_agent
            enforce_mcp_scope(ctx, required_scope)
            result = await handler(session, ctx)

            if is_write or settings.MCP_AUDIT_READS:
                audit_service = AuditService(session)
                await audit_service.record_event(
                    action=audit_action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    user_id=audit_user_id,
                    user_name=audit_user_name,
                    request_ip=audit_client_ip,
                    user_agent=audit_user_agent or "sovereign-mcp",
                    details={
                        "channel": "mcp",
                        "tool_name": tool_name,
                        "required_scope": required_scope,
                        "token_prefix": audit_token_prefix,
                        "status": "ok",
                    },
                )

            await session.commit()
            return result

        except (AuthenticationError, AuthorizationError, ForbiddenError) as exc:
            status_label = "denied"
            err_msg = _error_message(exc)
            err_code = _status_code_for_error(exc)
            await session.rollback()
            if audit_user_id is not None:
                try:
                    audit_service = AuditService(session)
                    await audit_service.record_event(
                        action=audit_action,
                        resource_type=resource_type,
                        resource_id=resource_id,
                        user_id=audit_user_id,
                        user_name=audit_user_name,
                        request_ip=audit_client_ip,
                        user_agent=audit_user_agent or "sovereign-mcp",
                        details={
                            "channel": "mcp",
                            "tool_name": tool_name,
                            "required_scope": required_scope,
                            "token_prefix": audit_token_prefix,
                            "status": "denied",
                            "reason": err_msg,
                        },
                    )
                    await session.commit()
                except Exception:
                    await session.rollback()
            raise McpToolError(f"[{err_code}] {err_msg}") from exc

        except PlatformError as exc:
            status_label = "error"
            await session.rollback()
            raise McpToolError(f"[{_status_code_for_error(exc)}] {_error_message(exc)}") from exc

        except Exception as exc:
            status_label = "error"
            await session.rollback()
            logger.exception("Unhandled error in MCP operation '%s'", tool_name)
            raise McpToolError(f"Internal error executing MCP operation '{tool_name}'.") from exc

        finally:
            elapsed = time.perf_counter() - start
            record_mcp_request(tool_name, status_label, elapsed)


def default_read_scope() -> str:
    """Return standard read scope constant."""
    return MCP_SCOPE_READ
