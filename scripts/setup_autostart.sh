#!/usr/bin/env bash
# ==============================================================================
# ProvenanceHub Platform - Autostart & Background Daemon Manager
# ==============================================================================

set -eo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m'

cmd_enable() {
    echo -e "${CYAN}${BOLD}=== Configuring ProvenanceHub Platform Autostart ===${NC}"

    # 1. Ensure systemd user directory exists
    mkdir -p "${SYSTEMD_USER_DIR}"

    # 2. Copy unit files
    echo -e "${CYAN}→ Installing systemd unit files...${NC}"
    cp "${REPO_ROOT}/infrastructure/systemd/provenance-hub-api.service" "${SYSTEMD_USER_DIR}/"
    cp "${REPO_ROOT}/infrastructure/systemd/provenance-hub-web.service" "${SYSTEMD_USER_DIR}/"
    cp "${REPO_ROOT}/infrastructure/systemd/provenance-hub.target" "${SYSTEMD_USER_DIR}/"

    # 3. Enable lingering so user services start at boot without manual login
    echo -e "${CYAN}→ Enabling systemd lingering for user '${USER}'...${NC}"
    if sudo -n true 2>/dev/null; then
        sudo loginctl enable-linger "${USER}"
    else
        loginctl enable-linger "${USER}" 2>/dev/null || echo -e "${YELLOW}Notice: Run 'sudo loginctl enable-linger ${USER}' if prompt appears.${NC}"
    fi

    # 4. Stop any existing manual processes to prevent port conflicts
    if [ -f "${REPO_ROOT}/scripts/platform/stop.sh" ]; then
        echo -e "${CYAN}→ Stopping existing manual instances...${NC}"
        bash "${REPO_ROOT}/scripts/platform/stop.sh" >/dev/null 2>&1 || true
    fi

    # 5. Reload daemon and enable units
    echo -e "${CYAN}→ Reloading systemd user daemon...${NC}"
    systemctl --user daemon-reload
    systemctl --user enable provenance-hub-api.service provenance-hub-web.service provenance-hub.target

    # 6. Start services
    echo -e "${CYAN}→ Starting ProvenanceHub services...${NC}"
    systemctl --user start provenance-hub.target

    echo -e "\n${GREEN}${BOLD}✓ ProvenanceHub Autostart is successfully ENABLED!${NC}"
    echo -e "Platform will now start automatically whenever Ubuntu boots, and auto-restart on any crash."
    echo -e "\nManagement commands:"
    echo -e "  Status:  ${CYAN}systemctl --user status provenance-hub-api provenance-hub-web${NC}"
    echo -e "  Restart: ${CYAN}systemctl --user restart provenance-hub.target${NC}"
    echo -e "  Stop:    ${CYAN}systemctl --user stop provenance-hub.target${NC}"
    echo -e "  Logs:    ${CYAN}journalctl --user -u provenance-hub-api -u provenance-hub-web -f${NC}\n"
}

cmd_disable() {
    echo -e "${YELLOW}${BOLD}=== Disabling ProvenanceHub Autostart ===${NC}"
    systemctl --user stop provenance-hub.target provenance-hub-web.service provenance-hub-api.service 2>/dev/null || true
    systemctl --user disable provenance-hub-api.service provenance-hub-web.service provenance-hub.target 2>/dev/null || true

    rm -f "${SYSTEMD_USER_DIR}/provenance-hub-api.service"
    rm -f "${SYSTEMD_USER_DIR}/provenance-hub-web.service"
    rm -f "${SYSTEMD_USER_DIR}/provenance-hub.target"

    systemctl --user daemon-reload
    echo -e "${GREEN}✓ Autostart units removed and disabled.${NC}\n"
}

cmd_status() {
    echo -e "${CYAN}${BOLD}=== ProvenanceHub Autostart Status ===${NC}"
    echo -n "Linger status: "
    loginctl show-user "${USER}" -p Linger || true
    echo ""
    systemctl --user status provenance-hub-api.service provenance-hub-web.service --no-pager || true
}

cmd_restart() {
    echo -e "${CYAN}→ Restarting ProvenanceHub services...${NC}"
    systemctl --user restart provenance-hub.target
    cmd_status
}

cmd_logs() {
    journalctl --user -u provenance-hub-api -u provenance-hub-web -f
}

case "${1:-status}" in
    enable|install)
        cmd_enable
        ;;
    disable|uninstall)
        cmd_disable
        ;;
    status)
        cmd_status
        ;;
    restart)
        cmd_restart
        ;;
    logs)
        cmd_logs
        ;;
    *)
        echo "Usage: $0 {enable|disable|status|restart|logs}"
        exit 1
        ;;
esac
