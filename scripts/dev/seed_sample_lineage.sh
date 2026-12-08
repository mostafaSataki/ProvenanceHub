#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - Seed Sample Model Lineage & Governance Flow
# Executes scripts/seed_sample_lineage.py with health checks and environment setup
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

API_PORT="${PLATFORM_API_PORT:-8336}"
API_HOST="${PLATFORM_API_HOST:-127.0.0.1}"
API_URL="${PLATFORM_API_URL:-http://${API_HOST}:${API_PORT}/api/v1}"
HEALTH_URL="http://${API_HOST}:${API_PORT}/healthz"

print_help() {
    echo -e "${BOLD}Usage:${NC} $0 [OPTIONS]"
    echo ""
    echo "Seeds a complete sample model with full end-to-end lineage & governance graph."
    echo ""
    echo -e "${BOLD}Options:${NC}"
    echo "  -r, --reset       Reset the database to Point Zero before seeding (cleans previous data)"
    echo "  -s, --start       Automatically start platform services via ./scripts/platform/start.sh if not running"
    echo "  -h, --help        Show this help message and exit"
    echo ""
    echo -e "${BOLD}Examples:${NC}"
    echo "  $0                # Run seeding against running platform"
    echo "  $0 --reset        # Reset database first, then seed clean lineage"
    echo "  $0 --start        # Start platform if offline, then seed lineage"
    echo "  $0 -s -r          # Start platform (if needed), reset DB, and seed lineage"
}

AUTO_START=false
RESET_DB=false
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        -r|--reset)
            RESET_DB=true
            shift
            ;;
        -s|--start)
            AUTO_START=true
            shift
            ;;
        -h|--help)
            print_help
            exit 0
            ;;
        *)
            EXTRA_ARGS+=("$1")
            shift
            ;;
    esac
done

echo -e "${CYAN}${BOLD}"
echo "============================================================"
echo "    🧬 ProvenanceHub Platform - Lineage Seed Runner         "
echo "============================================================"
echo -e "${NC}"

# 1. Environment & Python check
if [ -d "${REPO_ROOT}/.venv" ]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
else
    echo -e "${RED}[ERROR] Python 3 not found. Please setup virtualenv: python3 -m venv .venv${NC}"
    exit 1
fi

# 2. Check if Platform API is online
check_api() {
    curl -s -f "${HEALTH_URL}" >/dev/null 2>&1
}

if ! check_api; then
    echo -e "${YELLOW}ℹ Platform API is not reachable on ${HEALTH_URL}${NC}"
    
    if [ "$AUTO_START" = true ]; then
        echo -e "${CYAN}→ Starting ProvenanceHub Platform via ./scripts/platform/start.sh...${NC}"
        bash "${REPO_ROOT}/scripts/platform/start.sh"
    elif [ -t 0 ]; then
        read -r -p "Platform API is offline. Would you like to start it now with ./scripts/platform/start.sh? [Y/n] " response
        response="${response:-y}"
        if [[ "$response" =~ ^[Yy]$ ]]; then
            echo -e "${CYAN}→ Starting ProvenanceHub Platform via ./scripts/platform/start.sh...${NC}"
            bash "${REPO_ROOT}/scripts/platform/start.sh"
        else
            echo -e "${RED}[ERROR] Platform API must be running to seed lineage.${NC}"
            echo -e "Please start it using: ${BOLD}./scripts/platform/start.sh${NC} (or run with ${BOLD}--start${NC})"
            exit 1
        fi
    else
        echo -e "${RED}[ERROR] Platform API is not running on ${HEALTH_URL}.${NC}"
        echo -e "Please start it using: ${BOLD}./scripts/platform/start.sh${NC} or run this script with ${BOLD}--start${NC}"
        exit 1
    fi

    # Wait for API to become ready
    echo -e "${CYAN}→ Waiting for Platform API to become ready...${NC}"
    RETRIES=20
    READY=false
    while [ $RETRIES -gt 0 ]; do
        if check_api; then
            READY=true
            break
        fi
        sleep 1
        RETRIES=$((RETRIES - 1))
    done

    if [ "$READY" != true ]; then
        echo -e "${RED}[ERROR] Platform API failed to respond on ${HEALTH_URL}. Check logs/platform_api.log${NC}"
        exit 1
    fi
fi

echo -e "${GREEN}✓ Platform API is active on port ${API_PORT}.${NC}"

# 3. Reset Database if requested
if [ "$RESET_DB" = true ]; then
    echo -e "${CYAN}→ Resetting database to Point Zero before seeding...${NC}"
    bash "${REPO_ROOT}/scripts/dev/reset_db.sh"
    echo ""
fi

# 4. Execute lineage seeding script
echo -e "${CYAN}→ Executing seed_sample_lineage.py...${NC}"
export PLATFORM_API_URL="${API_URL}"

set +e
"${PYTHON_BIN}" "${REPO_ROOT}/scripts/seed_sample_lineage.py" "${EXTRA_ARGS[@]}"
EXIT_CODE=$?
set -e

if [ $EXIT_CODE -ne 0 ]; then
    echo ""
    echo -e "${YELLOW}💡 Tip: If you encountered a 409 Conflict (e.g., dataset/model already exists),${NC}"
    echo -e "   run with ${BOLD}--reset${NC} to reset the database first:"
    echo -e "   ${BOLD}$0 --reset${NC}  or  ${BOLD}./scripts/dev/reset_db.sh${NC}"
    exit $EXIT_CODE
fi

exit 0
