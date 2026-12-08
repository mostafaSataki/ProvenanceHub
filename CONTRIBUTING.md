# Contributing to ProvenanceHub

Thank you for your interest in contributing to **ProvenanceHub**! This guide outlines how to set up your local development environment, run checks, and submit pull requests.

## Development Setup

1. **Prerequisites**
   - Python `3.12+` (with `uv` or `pip`)
   - Node.js `18+` and `npm` (for `services/web_ui`)
   - Docker & Docker Compose (optional, for PostgreSQL, RustFS, MLflow, and lakeFS)

2. **Install Backend & SDK Dependencies**
   ```bash
   cp .env.example .env
   uv venv --python 3.12 .venv
   # Activate .venv, then:
   pip install -e ".[dev]"
   ```

3. **Run Checks Locally**
   ```bash
   ruff check services/platform_api/src/mcp sdk/python/src
   mypy --explicit-package-bases services/platform_api/src/mcp sdk/python/src/provenance_hub/cli.py sdk/python/src/provenance_hub/mcp_bridge.py
   pytest tests/test_sanity.py services/platform_api/tests/unit sdk/tests/test_cli.py sdk/tests/test_sdk_unit.py sdk/tests/test_mcp_bridge.py -v
   ```

4. **Frontend Checks (`services/web_ui`)**
   ```bash
   cd services/web_ui
   npm ci
   npm run lint
   npm run build
   ```

## Pull Request Guidelines

- Keep pull requests focused on a single feature, bugfix, or documentation improvement.
- Reference the related issue in your commit or PR description (e.g. `Closes #12`).
- Add or update unit/integration tests for any behavioral change.
- Ensure CI checks pass before requesting review.
- Preserve existing immutability, RBAC, and air-gapped design invariants.
