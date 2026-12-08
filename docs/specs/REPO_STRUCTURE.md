# Repository Structure Specification
## ProvenanceHub / Internal AI Platform

---

# 1. Directory Tree

```text
.
├── .github/
├── Makefile
├── README.md
├── pyproject.toml
├── requirements.txt
├── .env.example
├── .gitignore
│
├── docs/
│   ├── SYSTEM_ARCHITECTURE_OVERVIEW.md
│   └── specs/
│       ├── AGENT_RULES.md
│       ├── API_CONTRACTS.md
│       ├── DESIGN.md
│       ├── DOCKER_COMPOSE.md
│       ├── REPO_STRUCTURE.md
│       ├── REQUIREMENTS.md
│       ├── RUSTFS_RUNBOOK.md
│       ├── SCHEMA.md
│       └── TESTS.md
│
├── infrastructure/
│   ├── docker/
│   │   ├── docker-compose.dev.yml
│   │   ├── init-db.sh
│   │   └── init-s3.py
│   └── k8s/
│
├── services/
│   └── platform_api/
│       ├── Dockerfile
│       ├── alembic.ini
│       ├── alembic/
│       │   ├── env.py
│       │   ├── script.py.mako
│       │   └── versions/
│       └── src/
│           ├── __init__.py
│           ├── main.py
│           ├── core/
│           │   ├── __init__.py
│           │   ├── config.py
│           │   ├── db.py
│           │   ├── exceptions.py
│           │   ├── logging.py
│           │   └── security.py
│           ├── models/
│           │   ├── __init__.py
│           │   ├── base.py
│           │   ├── user.py
│           │   ├── team.py
│           │   ├── project.py
│           │   ├── dataset.py
│           │   ├── experiment.py
│           │   ├── model.py
│           │   ├── evaluation.py
│           │   ├── approval.py
│           │   └── audit.py
│           ├── schemas/
│           │   ├── __init__.py
│           │   ├── common.py
│           │   ├── model.py
│           │   ├── dataset.py
│           │   ├── run.py
│           │   ├── evaluation.py
│           │   ├── approval.py
│           │   └── lineage.py
│           ├── repositories/
│           │   ├── __init__.py
│           │   ├── base.py
│           │   ├── model_repo.py
│           │   ├── dataset_repo.py
│           │   └── run_repo.py
│           ├── services/
│           │   ├── __init__.py
│           │   ├── model_service.py
│           │   ├── dataset_service.py
│           │   ├── storage_service.py
│           │   ├── mlflow_service.py
│           │   ├── lakefs_service.py
│           │   └── lineage_service.py
│           └── api/
│               ├── __init__.py
│               ├── router.py
│               ├── v1/
│               │   ├── __init__.py
│               │   ├── models.py
│               │   ├── datasets.py
│               │   ├── runs.py
│               │   ├── evaluations.py
│               │   ├── approvals.py
│               │   └── lineage.py
│
├── sdk/
│   └── python/
│       ├── pyproject.toml
│       ├── src/
│       │   └── provenance_hub/
│       │       ├── __init__.py
│       │       ├── client.py
│       │       ├── tracker.py
│       │       ├── lineage.py
│       │       └── exceptions.py
│       └── tests/
│
└── tests/
    ├── __init__.py
    ├── conftest.py
    ├── test_sanity.py
    ├── unit/
    ├── api/
    └── integration/
```

---

# 2. Package Management & Tooling

- **Python Version:** 3.12+
- **Build System:** `hatchling` via `pyproject.toml`
- **Linter & Formatter:** `ruff` (replaces flake8, black, isort)
- **Type Checker:** `mypy` (strict mode for core domain logic)
- **Test Runner:** `pytest` + `pytest-asyncio` + `pytest-cov`
- **HTTP Client for Tests:** `httpx` (AsyncClient for FastAPI `ASGITransport`)
