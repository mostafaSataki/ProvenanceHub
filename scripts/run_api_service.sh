#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - API Service Runner (systemd)
# ==============================================================================

set -eo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

# Ensure environment directories exist
mkdir -p "${REPO_ROOT}/logs"
mkdir -p "${REPO_ROOT}/.pids"

# 1. Virtualenv Python selection
if [ -d "${REPO_ROOT}/.venv" ]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
else
    PYTHON_BIN="$(command -v python3)"
fi

# 2. Check if Docker container for PostgreSQL is running, start if needed
if command -v docker >/dev/null 2>&1; then
    if ! docker ps --format '{{.Names}}' | grep -q "^provenancehub_postgres$"; then
        docker compose -f "${REPO_ROOT}/infrastructure/docker/docker-compose.dev.yml" up -d postgres lakefs mlflow gitlab 2>/dev/null || true
    fi
fi

# 3. Wait up to 15 seconds for PostgreSQL (port 5432)
if command -v nc >/dev/null 2>&1; then
    COUNT=0
    while ! nc -z localhost 5432 2>/dev/null && [ $COUNT -lt 15 ]; do
        sleep 1
        COUNT=$((COUNT + 1))
    done
fi

# 4. Check & configure database connectivity
if command -v nc >/dev/null 2>&1 && nc -z localhost 5432 2>/dev/null; then
    export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres_dev_secret@localhost:5432/platform_db}"
else
    export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///${REPO_ROOT}/platform.db}"
fi

# 5. Initialize database schema and default records
DATABASE_URL="${DATABASE_URL}" "${PYTHON_BIN}" "${REPO_ROOT}/scripts/init_local_db.py" || true

# 6. Execute uvicorn as the main process (replaces this shell process for clean systemd management)
exec "${PYTHON_BIN}" -m uvicorn services.platform_api.src.main:app \
    --host 0.0.0.0 \
    --port 8336 \
    --log-level info
