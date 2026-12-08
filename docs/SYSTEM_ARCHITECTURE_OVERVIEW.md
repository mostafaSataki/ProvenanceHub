# ProvenanceHub — System Architecture & Technical Overview

**ProvenanceHub** is a self-hosted, air-gapped enterprise platform for governing AI models, training runs, versioned datasets, evaluations, formal approvals, and deterministic end-to-end lineage without external SaaS or public registry dependencies.

---

## 1. Core Architectural Principles

1. **Air-Gapped & Self-Hosted:** Zero runtime internet dependency; all registries, storage, tracking, and MCP interfaces operate inside the local infrastructure boundary.
2. **Separation of Concerns:**
   - **PostgreSQL (`:5432`):** Governance metadata, users, teams, projects, approvals, immutable `audit_events`, and lineage edges.
   - **RustFS S3 (`:9000` / `:9001`):** Physical S3-compatible object storage for model weights, checkpoints, dataset files, and model card media (`StorageService` with SigV4, bounded multipart uploads, and presigned URLs).
   - **lakeFS (`:8005`):** Git-like dataset branching and immutable commit snapshots.
   - **MLflow (`:5000`):** Experiment tracking, hyperparameters, and training run metrics.
   - **Official Model Registry:** Immutable model release catalog (`official-models` bucket) with SHA-256 checksum verification.
3. **Deterministic Lineage:** Every released model traces deterministically to its Git commit, lakeFS dataset commit, MLflow training run, and evaluation results.
4. **No In-Memory Binary Streaming:** Large model weights and dataset payloads never pass byte-by-byte through `platform_api` or MCP responses; short-lived presigned URLs are issued instead.

---

## 2. System Topology & Ports

```mermaid
flowchart TD
    subgraph CLIENTS["Clients & AI Agents"]
        BROWSER["Web Console (React / Vite) :3336"]
        SDK["Python SDK & CLI (provenance-hub-mcp)"]
        AGENT["Air-Gapped MCP Clients"]
    end

    subgraph CORE["Platform Core"]
        API["Platform API (FastAPI + MCP) :8336"]
        MLFLOW["MLflow Tracking :5000"]
        LAKEFS["lakeFS Data Versioning :8005"]
    end

    subgraph STORAGE["Persistence & Object Storage"]
        PG["PostgreSQL :5432"]
        RUSTFS["RustFS S3 :9000 / :9001"]
    end

    BROWSER -->|HTTP :3336 -> /api/v1| API
    SDK -->|REST / Bearer sov_...| API
    AGENT -->|Streamable HTTP /api/v1/mcp| API
    API -->|Async SQLAlchemy| PG
    API -->|REST v1| LAKEFS
    API -->|Tracking API| MLFLOW
    API -->|Boto3 / Presigned URLs| RUSTFS
    LAKEFS -.->|S3 Blockstore| RUSTFS
    MLFLOW -.->|Artifact Backend| RUSTFS
```

| Service | Port | Notes |
| :--- | :--- | :--- |
| **Web Console** | `3336` | React + Vite frontend; proxies `/api/v1` and `/api/v1/mcp` to Platform API |
| **Platform API** | `8336` | FastAPI backend with RBAC, `sov_` API tokens, JWT, and Prometheus `/metrics` |
| **MCP Server** | `8336` (`/api/v1/mcp`) | Streamable HTTP MCP server with scoped Bearer auth and audit logging |
| **MLflow** | `5000` | Experiment and training run tracking |
| **lakeFS** | `8005` | Dataset versioning and commits |
| **RustFS S3 / Console** | `9000` / `9001` | S3-compatible object storage and admin console |
| **PostgreSQL** | `5432` | Relational governance metadata and audit trail |

---

## 3. Model Context Protocol (MCP) Integration

ProvenanceHub exposes a two-layer MCP architecture designed for air-gapped environments:

- **Streamable HTTP Server (`services/platform_api/src/mcp/`):** Mounted at `MCP_PATH` (`/api/v1/mcp`) inside FastAPI (`main.py`), enforcing strict Bearer `sov_` / JWT authentication, token scopes (`mcp:read`, `mcp:write`, `mcp:governance`), Origin validation (`MCP_ALLOWED_ORIGINS`), optimistic concurrency on model cards (`updated_at`), governance mutation guard (`MCP_ALLOW_GOVERNANCE_MUTATIONS`), and `AuditEvent` logging.
- **Local `stdio` Bridge (`sdk/python/src/provenance_hub/mcp_bridge.py`):** Exposed as the `provenance-hub-mcp` CLI command for desktop/IDE agents; communicates exclusively with Platform API via `ProvenanceHubClient` without direct database or S3 access.

---

## 4. Repository Layout

- `services/platform_api/`: FastAPI backend, Alembic migrations, domain services, repositories, MCP server, and backend tests.
- `services/web_ui/`: React + TypeScript + Vite frontend and Nginx configuration.
- `sdk/python/`: ProvenanceHub Python SDK (`ProvenanceHubClient`), `stdio` MCP bridge, examples, and SDK tests.
- `infrastructure/`: Docker Compose (`docker/`), Helm chart (`helm/`), Kubernetes manifests (`kubernetes/`), and systemd units (`systemd/`).
- `scripts/`: Platform launchers (`platform/start.*`, `platform/stop.*`), dev seeding/reset scripts (`dev/`), air-gap verification, and backup/restore utilities.
- `docs/`: Technical architecture overview and specifications (`docs/specs/`).
- `tests/`: Cross-platform sanity, Helm/Docker packaging, observability, and qualification tests.
