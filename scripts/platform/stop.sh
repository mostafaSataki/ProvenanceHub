#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - Linux/macOS Stop Script
# Gracefully terminates Platform API and Web Console processes
# ==============================================================================

set -eo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${YELLOW}${BOLD}"
echo "============================================================"
echo "          Stopping ProvenanceHub Platform"
echo "============================================================"
echo -e "${NC}"

terminate_process() {
    local pid="$1"
    local name="$2"

    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        echo -e "${CYAN}-> Stopping ${name} (PID: ${pid})...${NC}"
        kill -TERM "$pid" 2>/dev/null || true

        local count=0
        while kill -0 "$pid" 2>/dev/null && [ $count -lt 5 ]; do
            sleep 1
            count=$((count + 1))
        done

        if kill -0 "$pid" 2>/dev/null; then
            echo -e "${YELLOW}   Forcing termination of ${name} (kill -9)...${NC}"
            kill -KILL "$pid" 2>/dev/null || true
        fi
        echo -e "${GREEN}[OK] ${name} stopped.${NC}"
    fi
}

# 0. Stop systemd user units if active
if command -v systemctl >/dev/null 2>&1; then
    if systemctl --user is-active --quiet provenance-hub-api.service 2>/dev/null || systemctl --user is-active --quiet provenance-hub-web.service 2>/dev/null; then
        echo -e "${CYAN}-> Stopping active systemd services...${NC}"
        systemctl --user stop provenance-hub.target provenance-hub-web.service provenance-hub-api.service 2>/dev/null || true
    fi
    systemctl --user reset-failed provenance-hub-api.service provenance-hub-web.service 2>/dev/null || true
fi

# 1. Stop PIDs recorded by start.sh
if [ -f "${REPO_ROOT}/.pids/api.pid" ]; then
    terminate_process "$(cat "${REPO_ROOT}/.pids/api.pid" 2>/dev/null || true)" "Platform API"
    rm -f "${REPO_ROOT}/.pids/api.pid"
fi

if [ -f "${REPO_ROOT}/.pids/web.pid" ]; then
    terminate_process "$(cat "${REPO_ROOT}/.pids/web.pid" 2>/dev/null || true)" "Web Console"
    rm -f "${REPO_ROOT}/.pids/web.pid"
fi

# 2. Sweep lingering ProvenanceHub processes on dev ports
pkill -f "uvicorn services.platform_api.src.main:app" 2>/dev/null || true
pkill -f "vite.*--port 3336" 2>/dev/null || true
pkill -f "node.*services/web_ui" 2>/dev/null || true
rm -f "${REPO_ROOT}/.pids"/*.pid 2>/dev/null || true

echo -e "\n${GREEN}${BOLD}"
echo "============================================================"
echo "      [OK] ProvenanceHub Platform has been shut down."
echo "============================================================"
echo -e "${NC}"
