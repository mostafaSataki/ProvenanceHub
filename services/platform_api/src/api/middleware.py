"""Observability, request tracing, and correlation middleware.

Satisfies:
- REQUIREMENTS.md (NFR-005)
- DESIGN.md (Section 13: Observability)
Captures request_id, user_id, team_id, and asset_id on every request,
implements W3C TraceContext propagation, and records latency/metrics.
"""

import json
import logging
import re
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from services.platform_api.src.core.metrics import record_api_error, record_api_request

logger = logging.getLogger("sovereign.access")

# UUID regex pattern for asset ID discovery in path
UUID_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)

# W3C Traceparent regex pattern: 00-{32 hex trace_id}-{16 hex parent_id}-{2 hex flags}
TRACEPARENT_PATTERN = re.compile(
    r"^([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$",
    re.IGNORECASE,
)


def _generate_w3c_traceparent() -> tuple[str, str, str]:
    """Generate W3C TraceContext traceparent and individual trace/span IDs."""
    trace_id = secrets.token_hex(16)  # 32 hex chars
    span_id = secrets.token_hex(8)  # 16 hex chars
    traceparent = f"00-{trace_id}-{span_id}-01"
    return traceparent, trace_id, span_id


def _parse_or_generate_trace(traceparent_header: str | None) -> tuple[str, str, str]:
    """Parse existing incoming traceparent or create new W3C TraceContext."""
    if traceparent_header:
        match = TRACEPARENT_PATTERN.match(traceparent_header.strip())
        if match:
            _version, trace_id, _parent_id, _flags = match.groups()
            # Generate new span ID for this service hop
            new_span_id = secrets.token_hex(8)
            return f"00-{trace_id}-{new_span_id}-01", trace_id, new_span_id

    return _generate_w3c_traceparent()


def _normalize_path(path: str) -> str:
    """Normalize parameterized URL paths replacing UUIDs with {id} for metric cardinality."""
    return UUID_PATTERN.sub("{id}", path)


def _extract_asset_id(request: Request) -> str | None:
    """Extract primary asset identifier from headers, query params, or URL path."""
    # 1. Header explicit override
    asset_id = request.headers.get("X-Asset-ID")
    if asset_id:
        return asset_id

    # 2. Query param
    asset_id = request.query_params.get("asset_id") or request.query_params.get("model_id")
    if asset_id:
        return asset_id

    # 3. Path inspection for UUIDs (takes the last UUID in path as the most specific asset)
    uuids_in_path = UUID_PATTERN.findall(request.url.path)
    if uuids_in_path:
        return uuids_in_path[-1]

    return None


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Observability middleware enforcing request correlation and telemetry metrics."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start_time = time.perf_counter()

        # 1. Correlation: Request ID
        request_id = request.headers.get("X-Request-ID")
        if not request_id:
            request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        # 2. W3C OpenTelemetry TraceContext
        traceparent_raw = request.headers.get("traceparent")
        traceparent, trace_id, span_id = _parse_or_generate_trace(traceparent_raw)
        request.state.traceparent = traceparent
        request.state.trace_id = trace_id
        request.state.span_id = span_id

        # 3. User ID & Team ID
        user_id = request.headers.get("X-User-ID") or "anonymous"
        team_id = request.headers.get("X-Team-ID") or "none"
        request.state.user_id = user_id
        request.state.team_id = team_id

        # 4. Asset ID
        asset_id = _extract_asset_id(request) or "none"
        request.state.asset_id = asset_id

        normalized_endpoint = _normalize_path(request.url.path)
        method = request.method.upper()

        status_code = 500
        error_type: str | None = None

        try:
            response = await call_next(request)
            status_code = response.status_code

            # Dynamic resolution of authenticated user / team if set downstream
            if hasattr(request.state, "current_user") and request.state.current_user:
                user_id = str(getattr(request.state.current_user, "id", user_id))
            if hasattr(request.state, "user_id") and request.state.user_id != "anonymous":
                user_id = str(request.state.user_id)
            if hasattr(request.state, "team_id") and request.state.team_id != "none":
                team_id = str(request.state.team_id)
            if hasattr(request.state, "asset_id") and request.state.asset_id != "none":
                asset_id = str(request.state.asset_id)

            # Attach tracing & correlation headers to response
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Trace-ID"] = trace_id
            response.headers["traceparent"] = traceparent

            if status_code >= 400:
                error_type = f"HTTP_{status_code}"
                record_api_error(method, normalized_endpoint, error_type)

            return response

        except Exception as exc:
            error_type = type(exc).__name__
            record_api_error(method, normalized_endpoint, error_type)
            raise

        finally:
            duration_seconds = time.perf_counter() - start_time
            duration_ms = round(duration_seconds * 1000.0, 2)

            # Record Prometheus metrics
            record_api_request(method, normalized_endpoint, status_code, duration_seconds)

            # Structured JSON Access Log (DESIGN.md Section 13)
            log_record = {
                "timestamp": time.time(),
                "level": "INFO"
                if status_code < 400
                else ("WARNING" if status_code < 500 else "ERROR"),
                "request_id": request_id,
                "trace_id": trace_id,
                "user_id": user_id,
                "team_id": team_id,
                "asset_id": asset_id,
                "method": method,
                "path": request.url.path,
                "endpoint": normalized_endpoint,
                "status_code": status_code,
                "duration_ms": duration_ms,
            }
            if error_type:
                log_record["error_type"] = error_type

            if logger.isEnabledFor(logging.INFO):
                logger.info(json.dumps(log_record))


# Backward compatibility alias
RequestIdMiddleware = ObservabilityMiddleware
