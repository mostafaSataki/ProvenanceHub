# ProvenanceHub

[![CI](https://github.com/mostafaSataki/ProvenanceHub/actions/workflows/ci.yml/badge.svg)](https://github.com/mostafaSataki/ProvenanceHub/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](services/platform_api/src/main.py)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg)](services/web_ui/package.json)
[![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP_%2B_stdio-black.svg)](services/platform_api/src/mcp/server.py)

**ProvenanceHub** is a self-hosted, air-gapped enterprise AI governance platform for managing models, training runs, versioned datasets, quality-gate evaluations, formal approval workflows, and deterministic end-to-end lineage — without relying on external SaaS registries or public cloud APIs.

---

## Key Capabilities

- **Official Model Registry & Model Cards:** Versioned model catalog (`official-models`) with SHA-256 verification, lifecycle state transitions, Markdown Model Cards, media gallery storage, and optimistic concurrency (`updated_at` / HTTP 409).
- **Versioned Datasets (`lakeFS` + `RustFS`):** Git-like dataset branching, immutable commits, bounded multipart uploads, and presigned S3 URLs (zero in-memory binary streaming through the API).
- **Experiment & Evaluation Tracking (`MLflow`):** Integrated training run telemetry, automated quality-gate threshold checks, and reproducible run linkage.
- **Deterministic Lineage DAG & Portable Exports:** Backward and forward provenance tracing across Git commits, `lakeFS` dataset commits, `MLflow` training runs, model versions, evaluations, and approvals — with deterministic export to **CycloneDX 1.5 ML-BOM**, **Mermaid DAG**, and SHA-256 **Provenance Bundles**.
- **Model Version Comparison & CI Governance CLI:** Side-by-side metric deltas and provenance diffs (`GET /api/v1/models/{id}/compare`), plus the `provenance-hub` CLI for local SHA-256 artifact verification and CI/CD approval gate checks.
- **RBAC, Multi-Team Isolation & Verifiable Audit Trail:** Project-level permissions, `JWT` and scoped `sov_` personal API tokens, an immutable `audit_events` log, and `JSONL`/`CSV` audit exports with `X-Audit-Export-SHA256` integrity headers.
- **Model Context Protocol (MCP):** Built-in Streamable HTTP MCP server (`/api/v1/mcp`) and local `stdio` SDK bridge (`provenance-hub-mcp`) with strict Bearer auth, token scopes (`mcp:read`, `mcp:write`, `mcp:governance`), Origin checks, and audit logging.

---

## Architecture & Separation of Concerns

| Component | Responsibility | Default Port |
| :--- | :--- | :--- |
| **Web Console** (`services/web_ui`) | React 19 + TypeScript + Vite dashboard; proxies `/api/v1` and `/api/v1/mcp` | `3336` |
| **Platform API** (`services/platform_api`) | FastAPI backend, RBAC, governance workflows, Prometheus `/metrics`, and MCP server | `8336` |
| **PostgreSQL** | Governance metadata, users, teams, approvals, lineage links, and audit trail | `5432` |
| **RustFS (S3)** | Air-gapped S3-compatible object storage for model weights, datasets, and media | `9000` / `9001` |
| **lakeFS** | Dataset versioning, branches, and immutable commits backed by RustFS | `8005` |
| **MLflow** | Training run parameter and metric tracking backed by PostgreSQL + RustFS | `5000` |

See [`docs/SYSTEM_ARCHITECTURE_OVERVIEW.md`](docs/SYSTEM_ARCHITECTURE_OVERVIEW.md) for topology diagrams and detailed design notes.

---

## Repository Layout

```text
.
├── .github/workflows/       # GitHub Actions CI (ruff, mypy, pytest)
├── docs/                    # Architecture overview and technical specifications (docs/specs/)
├── infrastructure/          # Docker Compose, Helm chart, Kubernetes, and systemd configs
├── scripts/
│   ├── platform/            # Cross-platform start/stop scripts (Linux/macOS & Windows)
│   └── dev/                 # Local database reset and sample lineage seeding scripts
├── sdk/python/              # Python SDK (ProvenanceHubClient), stdio MCP bridge, examples, tests
├── services/
│   ├── platform_api/        # FastAPI service, Alembic migrations, domain services, MCP server
│   └── web_ui/              # React + Vite frontend and Nginx reverse-proxy configuration
├── tests/                   # Cross-platform sanity, Helm/Docker, air-gap, and DR tests
├── Makefile                 # Common dev, infra, lint, and test targets
├── pyproject.toml           # Python project metadata, dependencies, ruff/pytest/mypy config
└── LICENSE                  # Apache License 2.0
```

---

## Quickstart (Local Development)

### Prerequisites

- **Python 3.12+** (with [`uv`](https://docs.astral.sh/uv/) recommended, or `pip`)
- **Node.js 18+ & npm**
- **Docker & Docker Compose** (optional for full stack: PostgreSQL, RustFS, MLflow, lakeFS; falls back to local SQLite when PostgreSQL is not running)

### 1. Configure Environment & Dependencies

```bash
cp .env.example .env

# Create and activate virtual environment
uv venv --python 3.12 .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .venv\Scripts\Activate.ps1

uv pip install -e ".[dev]"
cd services/web_ui && npm install && cd ../..
```

> Review `.env` and populate required S3/storage credentials before starting Docker infrastructure.

### 2. Start Companion Infrastructure (Docker)

```bash
make infra-up
# Equivalent: docker compose -f infrastructure/docker/docker-compose.dev.yml up -d
```

To stop infrastructure containers:

```bash
make infra-down
```

### 3. Start Platform Services (API, MCP & Web Console)

```bash
# Linux / macOS
make run
# Or directly: ./scripts/platform/start.sh

# Windows
scripts\platform\start.bat
# Headless background mode on Windows:
scripts\platform\start.bat -b
```

To stop platform services:

```bash
# Linux / macOS
make kill
# Or directly: ./scripts/platform/stop.sh

# Windows
scripts\platform\stop.bat
```

### 4. Local Endpoints

- **Web Console:** `http://localhost:3336`
- **Platform API:** `http://localhost:8336` (Swagger UI when `DEBUG=true`: `http://localhost:8336/docs`)
- **MCP Endpoint:** `http://localhost:8336/api/v1/mcp` (or `http://localhost:3336/api/v1/mcp` via Web Console proxy)
- **Prometheus Metrics:** `http://localhost:8336/metrics`

---

## MCP Integration (AI Agents & IDEs)

ProvenanceHub supports both **Streamable HTTP** (`/api/v1/mcp`) and a local **`stdio` bridge** (`provenance-hub-mcp`) backed by `ProvenanceHubClient`:

```json
{
  "mcpServers": {
    "provenance-hub": {
      "command": "provenance-hub-mcp",
      "env": {
        "PROVENANCE_HUB_API_URL": "http://localhost:3336",
        "PROVENANCE_HUB_AUTH_TOKEN": "sov_your_scoped_api_token"
      }
    }
  }
}
```

- All MCP calls require a valid `Bearer` JWT or scoped `sov_` personal API token (`mcp:read`, `mcp:write`, `mcp:governance`).
- Governance approval/promotion mutations via MCP are disabled by default (`MCP_ALLOW_GOVERNANCE_MUTATIONS=false`).

---

## CLI & Governance Exports

The Python SDK installs the `provenance-hub` CLI for developer workflows and CI/CD pipelines:

```bash
# Export backward lineage as CycloneDX 1.5 ML-BOM or Mermaid DAG
provenance-hub lineage export <model_version_id> --format cyclonedx --output model.cdx.json
provenance-hub lineage export <model_version_id> --format mermaid --output lineage.mmd

# Compare two versions of a model (metric deltas, hyperparameters, Git/dataset provenance)
provenance-hub compare <model_id> --base <base_version_id> --target <target_version_id>

# Verify local model weights SHA-256 against the registry
provenance-hub verify-artifact ./weights.safetensors --model-version <model_version_id>

# Enforce approval, evaluation, and reproducibility gates in CI/CD (exits non-zero on failure)
provenance-hub gate-check <model_version_id> --require-reproducible
```

---

## Security & Network Hardening

For LAN or enterprise deployments, expose only the Web Console reverse-proxy port (`3336/tcp`, restricted to your internal subnet) and keep backend ports (`8336`, `5432`, `9000`, `9001`, `8005`, `5000`) isolated behind the host firewall or Kubernetes `NetworkPolicy`.

---

## Kubernetes & Helm Deployment

Production air-gapped Kubernetes manifests and Helm charts are located in [`infrastructure/helm/provenance-hub/`](infrastructure/helm/provenance-hub/README.md) and [`infrastructure/kubernetes/`](infrastructure/kubernetes/kustomization.yaml).

---

## Testing & Code Quality

```bash
# Run test suite
pytest

# Run linter and formatter checks
ruff check .
ruff format --check .

# Run static type checking
mypy --explicit-package-bases services/platform_api/src sdk/python/src
```

---

## Documentation

| Document | Description |
| :--- | :--- |
| [`docs/SYSTEM_ARCHITECTURE_OVERVIEW.md`](docs/SYSTEM_ARCHITECTURE_OVERVIEW.md) | System topology, storage boundaries, and MCP architecture |
| [`docs/specs/REQUIREMENTS.md`](docs/specs/REQUIREMENTS.md) | Functional and non-functional requirements |
| [`docs/specs/DESIGN.md`](docs/specs/DESIGN.md) | System design and component responsibilities |
| [`docs/specs/SCHEMA.md`](docs/specs/SCHEMA.md) | Database schema and relational constraints |
| [`docs/specs/API_CONTRACTS.md`](docs/specs/API_CONTRACTS.md) | REST API contracts |
| [`docs/specs/DOCKER_COMPOSE.md`](docs/specs/DOCKER_COMPOSE.md) | Local containerized infrastructure guide |
| [`docs/specs/REPO_STRUCTURE.md`](docs/specs/REPO_STRUCTURE.md) | Repository structure specification |
| [`docs/specs/RUSTFS_RUNBOOK.md`](docs/specs/RUSTFS_RUNBOOK.md) | RustFS storage operations and backup runbook |
| [`docs/specs/TESTS.md`](docs/specs/TESTS.md) | Test strategy and acceptance criteria |
| [`docs/specs/AGENT_RULES.md`](docs/specs/AGENT_RULES.md) | Guardrails for automated engineering agents |

---

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
