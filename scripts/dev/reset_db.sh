#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - Full Platform & Storage Reset to Point Zero
# Cleans:
#   1. Platform Database (PostgreSQL / SQLite: models, datasets, evaluations, approvals)
#   2. RustFS Object Storage (empties all buckets: datasets, official-models, artifacts)
#   3. lakeFS Version Control (removes all repositories and branches)
#   4. MLflow Tracking Database (clears all training runs and metrics)
# Restores:
#   Pristine baseline schema with default administrative user, team, and project.
# ==============================================================================

set -eo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

# Styling tokens
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m' # No Color

echo -e "${CYAN}${BOLD}"
echo "============================================================"
echo "    🔄 ProvenanceHub - System & Storage Reset to Point Zero  "
echo "============================================================"
echo -e "${NC}"

# Python environment check
if [ -d "${REPO_ROOT}/.venv" ]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
else
    echo -e "${RED}[ERROR] Python 3 not found.${NC}"
    exit 1
fi

# Detect active database
if command -v nc >/dev/null 2>&1 && nc -z localhost 5432 2>/dev/null; then
    export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres_dev_secret@localhost:5432/platform_db}"
    echo -e "${GREEN}✓ PostgreSQL detected on localhost:5432${NC}"
else
    export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///${REPO_ROOT}/platform.db}"
    echo -e "${YELLOW}ℹ PostgreSQL not active on port 5432. Using local SQLite: platform.db${NC}"
fi

# Check services status
if command -v nc >/dev/null 2>&1 && nc -z localhost 9000 2>/dev/null; then
    echo -e "${GREEN}✓ RustFS object storage detected on localhost:9000${NC}"
fi
if command -v nc >/dev/null 2>&1 && nc -z localhost 8005 2>/dev/null; then
    echo -e "${GREEN}✓ lakeFS version control detected on localhost:8005${NC}"
fi

echo -e "${CYAN}→ Executing Point Zero reset (DB + RustFS + lakeFS + MLflow)...${NC}"
DATABASE_URL="${DATABASE_URL}" "${PYTHON_BIN}" "${REPO_ROOT}/scripts/reset_db.py" "$@"

echo ""
echo -e "${GREEN}${BOLD}============================================================${NC}"
echo -e "${GREEN}${BOLD}   ✓ Platform, RustFS & lakeFS Reset to Point Zero!         ${NC}"
echo -e "${GREEN}${BOLD}============================================================${NC}"
echo -e "  🔐 Default Admin:   ${YELLOW}admin${NC} / ${YELLOW}admin@provenancehub.local${NC} (Pass: Password123!)"
echo -e "  🏢 Default Team:    ${YELLOW}Platform Engineering${NC}"
echo -e "  📁 Default Project: ${YELLOW}ProvenanceHub-Core${NC}"
echo -e "  🧪 Default Exp:     ${YELLOW}Default-Foundation-Experiment${NC}"
echo -e "  📦 RustFS Storage:  ${GREEN}All buckets emptied & sanitized${NC}"
echo -e "  🌊 lakeFS Repos:    ${GREEN}All repositories wiped clean (0 repos)${NC}"
echo -e "  📊 MLflow Runs:     ${GREEN}Runs and metrics cleared${NC}"
echo -e "  📈 Catalogs:        ${GREEN}Models, Datasets, Evaluations, Approvals = 0 rows${NC}"
echo -e "============================================================"
