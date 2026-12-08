"""Main entry point for ProvenanceHub Platform API service."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from fastapi.responses import PlainTextResponse

from services.platform_api.src.api.error_handlers import register_exception_handlers
from services.platform_api.src.api.middleware import RequestIdMiddleware
from services.platform_api.src.api.v1.router import api_v1_router
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.metrics import generate_prometheus_metrics
from services.platform_api.src.mcp.server import create_mcp_asgi_app, create_mcp_server


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Lifespan context manager for startup and shutdown events."""
    mcp_server = getattr(app.state, "mcp_server", None)
    if mcp_server is not None:
        async with mcp_server.session_manager.run():
            yield
    else:
        yield


def create_app() -> FastAPI:
    """Application factory for FastAPI service."""
    settings = get_settings()

    app = FastAPI(
        title="ProvenanceHub Platform API",
        description="Air-Gapped Enterprise AI Model & Dataset Lifecycle Platform",
        version="1.0.0",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # Register middleware
    app.add_middleware(RequestIdMiddleware)

    # Register RFC 7807 exception handlers
    register_exception_handlers(app)

    # Health check probe
    @app.get("/healthz", status_code=status.HTTP_200_OK, tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "environment": settings.PLATFORM_ENV}

    # Prometheus Metrics probe (NFR-005, DESIGN.md Section 13)
    @app.get(
        "/metrics",
        response_class=PlainTextResponse,
        status_code=status.HTTP_200_OK,
        tags=["Observability"],
        summary="Prometheus metrics endpoint",
    )
    async def metrics() -> Response:
        content = generate_prometheus_metrics()
        return Response(content=content, media_type="text/plain; version=0.0.4; charset=utf-8")

    # Include API routers
    app.include_router(api_v1_router)

    # Mount MCP Streamable HTTP server if enabled
    if settings.MCP_ENABLED:
        mcp_server = create_mcp_server()
        app.state.mcp_server = mcp_server
        app.mount(settings.MCP_PATH, create_mcp_asgi_app(mcp_server))
    else:
        app.state.mcp_server = None

    return app


app = create_app()
