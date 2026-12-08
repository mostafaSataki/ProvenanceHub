#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - Linux/macOS Startup Script
# Starts Platform API (FastAPI + MCP) and Web Console (Vite React)
# ==============================================================================

set -eo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${CYAN}${BOLD}"
echo "============================================================"
echo "          Starting ProvenanceHub Platform"
echo "============================================================"
echo -e "${NC}"

# 1. Python environment check
if [ -x "${REPO_ROOT}/.venv/bin/python3" ]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
elif [ -x "${REPO_ROOT}/venv/bin/python3" ]; then
    PYTHON_BIN="${REPO_ROOT}/venv/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
else
    echo -e "${RED}[ERROR] Python 3 not found. Setup virtualenv: python3 -m venv .venv${NC}"
    exit 1
fi

# 2. Node.js & npm check
if ! command -v npm >/dev/null 2>&1; then
    echo -e "${RED}[ERROR] npm not found. Please install Node.js and npm.${NC}"
    exit 1
fi

# 3. Install Web Console dependencies if missing
if [ ! -d "${REPO_ROOT}/services/web_ui/node_modules" ]; then
    echo -e "${CYAN}-> Installing Web Console dependencies (npm install)...${NC}"
    (cd "${REPO_ROOT}/services/web_ui" && npm install)
fi

# 4. Ensure runtime directories exist
mkdir -p "${REPO_ROOT}/logs" "${REPO_ROOT}/.pids"

# 5. Load .env if present, else copy from .env.example
if [ ! -f "${REPO_ROOT}/.env" ] && [ -f "${REPO_ROOT}/.env.example" ]; then
    cp "${REPO_ROOT}/.env.example" "${REPO_ROOT}/.env"
    echo -e "${CYAN}-> Created .env from .env.example.${NC}"
fi

# 6. Check & configure database connectivity
check_port() {
    "${PYTHON_BIN}" -c "import socket, sys; s = socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1', int(sys.argv[1]))) == 0 else 1)" "$1" >/dev/null 2>&1
}

if check_port 5432; then
    echo -e "${GREEN}[OK] PostgreSQL detected on port 5432.${NC}"
    export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres_dev_secret@localhost:5432/platform_db}"
else
    export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///${REPO_ROOT}/platform.db}"
    echo -e "${YELLOW}[INFO] PostgreSQL not active on port 5432. Using local SQLite: platform.db${NC}"
fi

# 7. Synchronize database schema and default records
echo -e "${CYAN}-> Initializing database schema and default records...${NC}"
DATABASE_URL="${DATABASE_URL}" "${PYTHON_BIN}" "${REPO_ROOT}/scripts/init_local_db.py"

FOREGROUND=false
for arg in "$@"; do
    case "$arg" in
        -f|--foreground) FOREGROUND=true ;;
    esac
done

USE_SYSTEMD=false
if [ "$FOREGROUND" != true ] && command -v systemctl >/dev/null 2>&1 && systemctl --user is-enabled --quiet provenance-hub-api.service 2>/dev/null; then
    USE_SYSTEMD=true
fi

if [ "$USE_SYSTEMD" = true ]; then
    echo -e "${CYAN}-> Starting ProvenanceHub via systemd services...${NC}"
    systemctl --user start provenance-hub.target
else
    # Stop any existing managed session cleanly
    if [ -f "${REPO_ROOT}/.pids/api.pid" ] || [ -f "${REPO_ROOT}/.pids/web.pid" ]; then
        echo -e "${YELLOW}-> Cleaning up previous session...${NC}"
        bash "${REPO_ROOT}/scripts/platform/stop.sh" >/dev/null 2>&1 || true
    fi

    mkdir -p "${REPO_ROOT}/logs" "${REPO_ROOT}/.pids"

    # Launch Platform API (Port 8336)
    echo -e "${CYAN}-> Launching Platform API (port 8336)...${NC}"
    DATABASE_URL="${DATABASE_URL}" nohup "${PYTHON_BIN}" -m uvicorn services.platform_api.src.main:app \
        --host 0.0.0.0 \
        --port 8336 \
        --log-level info \
        > "${REPO_ROOT}/logs/platform_api.log" 2>&1 &
    API_PID=$!
    echo "${API_PID}" > "${REPO_ROOT}/.pids/api.pid"

    # Launch Web Console (Port 3336)
    echo -e "${CYAN}-> Launching Web Console (port 3336)...${NC}"
    (
        cd "${REPO_ROOT}/services/web_ui"
        nohup npm run dev -- --host 0.0.0.0 --port 3336 > "${REPO_ROOT}/logs/web_ui.log" 2>&1 &
        echo "$!" > "${REPO_ROOT}/.pids/web.pid"
    )
    WEB_PID="$(cat "${REPO_ROOT}/.pids/web.pid")"
fi

# 8. Health check wait loop
echo -e "${CYAN}-> Waiting for Platform API to become ready...${NC}"
API_READY=false
for _ in $(seq 1 20); do
    if curl -s -f "http://127.0.0.1:8336/healthz" >/dev/null 2>&1; then
        API_READY=true
        break
    fi
    sleep 1
done

if [ "$API_READY" = true ]; then
    echo -e "${GREEN}[OK] Platform API is healthy!${NC}"
else
    echo -e "${YELLOW}[WARN] Platform API is taking longer than expected. Check logs/platform_api.log${NC}"
fi

# 9. Companion infrastructure check
service_status() {
    local port="$1"
    local label="$2"
    local hint="$3"
    if check_port "${port}"; then
        echo -e "${CYAN}${label}${NC} ${GREEN}(Online)${NC}"
    else
        echo -e "${YELLOW}Offline (Start via: ${hint})${NC}"
    fi
}

RUSTFS_STATUS="$(service_status 9000 'http://localhost:9000' 'make infra-up')"
MLFLOW_STATUS="$(service_status 5000 'http://localhost:5000' 'make infra-up')"
LAKEFS_STATUS="$(service_status 8005 'http://localhost:8005' 'make infra-up')"
GITLAB_STATUS="$(service_status 8929 'http://localhost:8929' 'make gitlab-up')"

echo -e "\n${GREEN}${BOLD}"
echo "============================================================"
echo "          ProvenanceHub Platform is Ready!"
echo "============================================================"
echo -e "${NC}"
echo -e "  ${BOLD}Web Console:${NC}    ${CYAN}http://localhost:3336${NC}"
echo -e "  ${BOLD}Platform API:${NC}   ${CYAN}http://localhost:8336${NC}"
echo -e "  ${BOLD}MCP Endpoint:${NC}   ${CYAN}http://localhost:8336/api/v1/mcp${NC}"
echo -e "  ${BOLD}Swagger Docs:${NC}   ${CYAN}http://localhost:8336/docs${NC}"
echo -e "------------------------------------------------------------"
echo -e "  ${BOLD}Companion Engines:${NC}"
echo -e "  Storage (RustFS): ${RUSTFS_STATUS}"
echo -e "  Data (lakeFS):    ${LAKEFS_STATUS}"
echo -e "  MLflow:           ${MLFLOW_STATUS}"
echo -e "  GitLab:           ${GITLAB_STATUS}"
echo -e "------------------------------------------------------------"
echo -e "  ${BOLD}API Logs:${NC}       ${CYAN}tail -f logs/platform_api.log${NC}"
echo -e "  ${BOLD}Web Logs:${NC}       ${CYAN}tail -f logs/web_ui.log${NC}"
echo -e "  ${BOLD}Stop Command:${NC}   ${RED}./scripts/platform/stop.sh${NC} (or: make kill)"
echo -e "============================================================\n"

if [ "$FOREGROUND" = true ]; then
    echo -e "${YELLOW}Running in foreground mode. Press Ctrl+C to terminate both services.${NC}"
    trap 'echo ""; bash "${REPO_ROOT}/scripts/platform/stop.sh"; exit 0' INT TERM
    wait "${API_PID}" "${WEB_PID}" 2>/dev/null || true
fi
