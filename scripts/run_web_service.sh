#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - Web UI Service Runner (systemd)
# ==============================================================================

set -eo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}/services/web_ui"

# Ensure environment directories exist
mkdir -p "${REPO_ROOT}/logs"
mkdir -p "${REPO_ROOT}/.pids"

# 1. Wait up to 15 seconds for Platform API to become ready
COUNT=0
while ! curl -s -f "http://127.0.0.1:8336/healthz" >/dev/null 2>&1 && [ $COUNT -lt 15 ]; do
    sleep 1
    COUNT=$((COUNT + 1))
done

# 2. Locate node and vite
NODE_BIN="$(command -v node || echo "/usr/bin/node")"
VITE_BIN="${REPO_ROOT}/services/web_ui/node_modules/.bin/vite"

if [ ! -f "${VITE_BIN}" ]; then
    echo "[ERROR] Vite not found in ${REPO_ROOT}/services/web_ui/node_modules/.bin/vite"
    exit 1
fi

# 3. Execute vite directly (replaces this shell process for clean systemd management)
exec "${NODE_BIN}" "${VITE_BIN}" --host 0.0.0.0 --port 3336
