# Changelog

All notable changes to **ProvenanceHub** are documented in this file.

## [Unreleased]

## [0.2.0] - 2026-12-08

### Added
- **Lineage Export (`GET /api/v1/lineage/export/{model_version_id}` & `export_lineage_bundle` MCP tool):** Export backward provenance as CycloneDX 1.5 ML-BOM (`cyclonedx`), Mermaid `flowchart LR` diagrams (`mermaid`), or deterministic JSON bundles (`bundle`) with SHA-256 digests.
- **Model Version Comparison (`GET /api/v1/models/{id}/compare` & `compare_model_versions` MCP tool):** Side-by-side comparison of evaluation metric deltas, hyperparameters, Git commits, dataset versions, and approval status.
- **Verifiable Audit Export (`GET /api/v1/audit/export`):** Filtered `jsonl` and `csv` audit trail exports with `X-Audit-Export-SHA256` integrity headers.
- **`provenance-hub` CLI:** Added Python SDK CLI entrypoint for `models`, `lineage trace/export`, `compare`, `verify-artifact`, and `gate-check`.
- **Web Console Integration:** Wired CycloneDX/Mermaid lineage export and JSONL/CSV audit export directly into `ModelDetailPage` and `AuditTrailPage`, and resolved all `oxlint` warnings.
- **Open-Source Community & CI:** Added `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, GitHub Issue/PR templates, `.github/dependabot.yml`, and expanded CI test coverage.

### Fixed
- **Audit Statistics (`GET /api/v1/audit/stats`):** Compute `totalEvents`, `securityMutations`, and `approvalsRecorded` via exact database `COUNT(*)` queries across full history instead of slicing the first 200 events.

## [0.1.0] - 2026-12-08

### Added
- Initial public release of ProvenanceHub under Apache-2.0.
- Model Registry, Model Cards with media gallery, lakeFS + RustFS versioned datasets, MLflow run tracking, deterministic lineage DAG, RBAC, immutable audit trail, Streamable HTTP + stdio MCP server, Python SDK, and Docker/Helm deployment manifests.
