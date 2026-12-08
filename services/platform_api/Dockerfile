# ==============================================================================
# ProvenanceHub Platform API - Production Multi-Stage Dockerfile
# Air-Gapped Compliant, Minimal, Hardened Non-Root Container
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Build Dependencies
# ------------------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /install

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment for clean copy
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install python dependencies
COPY requirements.txt .
RUN sed -i '/-e file:/d' requirements.txt && \
    pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt

# ------------------------------------------------------------------------------
# Stage 2: Final Minimal Runtime
# ------------------------------------------------------------------------------
FROM python:3.12-slim AS runner

LABEL maintainer="ProvenanceHub Infrastructure Team" \
      org.opencontainers.image.title="ProvenanceHub Platform API" \
      org.opencontainers.image.description="Air-Gapped ProvenanceHub Model Catalog & Governance API" \
      org.opencontainers.image.version="1.0.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app" \
    PORT=8000

# Install runtime library dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy pre-built virtual environment from builder stage
COPY --from=builder /opt/venv /opt/venv

# Create unprivileged non-root user and group
RUN groupadd -g 10001 sovereign && \
    useradd -u 10001 -g sovereign -m -s /sbin/nologin sovereign

WORKDIR /app

# Copy application source code, sdk, and configuration
COPY --chown=sovereign:sovereign services/platform_api /app/services/platform_api
COPY --chown=sovereign:sovereign sdk /app/sdk
COPY --chown=sovereign:sovereign pyproject.toml /app/pyproject.toml

# Switch to unprivileged non-root user
USER sovereign:sovereign

EXPOSE 8000

# Native health check against /healthz
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/healthz || exit 1

# Start FastAPI application via Uvicorn
CMD ["uvicorn", "services.platform_api.src.main:app", "--host", "0.0.0.0", "--port", "8000"]
