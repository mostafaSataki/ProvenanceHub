#!/usr/bin/env bash
# =============================================================================
# ProvenanceHub - Mock Training Data Injector Executable
# Injects realistic multi-epoch training telemetry, loss & accuracy curves,
# hardware telemetry, and experiment tracking into the platform.
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$SCRIPT_DIR"

echo "=================================================================="
echo " Starting ProvenanceHub Mock Training Data Injector..."
echo "=================================================================="

# Prefer project virtual environment python if available
if [ -f "./.venv/bin/python" ]; then
    PYTHON_CMD="./.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
else
    echo "Error: Python 3 not found in system or virtual environment."
    exit 1
fi

"$PYTHON_CMD" scripts/inject_mock_training_data.py "$@"
