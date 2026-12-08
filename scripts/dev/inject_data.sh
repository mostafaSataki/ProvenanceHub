#!/usr/bin/env bash
# =============================================================================
# ProvenanceHub - Synthetic Persian OCR Demo Seed
# Creates an explicitly non-production walkthrough:
#   • 3 Platform Users:
#       - admin (existing Platform Administrator; unchanged)
#       - demo_ocr_researcher (synthetic OCR walkthrough)
#       - demo_speech_researcher (isolated RBAC walkthrough)
#   • Dedicated Teams & Boundaries:
#       - Demo-Persian-OCR-Vision-Team -> Demo-Persian-OCR-Core
#       - Demo-Speech-Audio-AI-Team -> Demo-Persian-Voice-Boundary
#   • Synthetic train/evaluation metadata (no document images)
#       - Downloadable via S3 presigned URL
#       - Multi-Tenant Isolation verified: demo OCR user downloads, demo speech user is blocked (403)
#   • Placeholder model artifact and synthetic telemetry/quality metrics
#   • Governance lifecycle records marked DEMO ONLY — never deployable
#
# This script never deletes existing catalog records. Use ./reset_db.sh only
# when you explicitly intend to clear a local development environment.
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$SCRIPT_DIR"

export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"

# Prefer project virtual environment python if available
if [ -f "./.venv/bin/python" ]; then
    PYTHON_CMD="./.venv/bin/python"
elif command -v uv >/dev/null 2>&1; then
    PYTHON_CMD="uv run python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
else
    echo "Error: Python 3 not found in virtual environment, uv, or system."
    exit 1
fi

"$PYTHON_CMD" scripts/inject_ocr_data.py "$@"
