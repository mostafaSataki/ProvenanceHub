#!/usr/bin/env bash
# =============================================================================
# ProvenanceHub - Mock Quality Gate & Governance Approvals Injector
# Injects realistic benchmark evaluations (CER, WER, Accuracy, Latency),
# governance approval requests, authority decisions, and model promotions.
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$SCRIPT_DIR"

export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"

# Detect Python environment (uv, virtualenv, or system python)
if command -v uv >/dev/null 2>&1; then
    PYTHON_CMD="uv run python"
elif [ -f "./.venv/bin/python" ]; then
    PYTHON_CMD="./.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
else
    echo "Error: Neither 'uv' nor 'python3' was found on your system."
    exit 1
fi

$PYTHON_CMD "$SCRIPT_DIR/scripts/inject_mock_gate_data.py" "$@"
