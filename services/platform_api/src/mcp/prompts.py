"""MCP Prompt templates for governance auditing, version comparison, and model cards."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer


def register_prompts(mcp: MCPServer) -> None:
    """Register reusable governance and engineering prompt templates."""

    @mcp.prompt(
        name="audit_model_readiness",
        description="Verify whether a model version meets all ProvenanceHub production readiness gates.",
    )
    def audit_model_readiness(model_id: str, version_id: str) -> str:
        return (
            f"Perform a production readiness audit for ProvenanceHub model '{model_id}' "
            f"(version '{version_id}'):\n"
            "1. Call `get_model_detail` and `get_model_card` to verify metadata, SHA-256 checksum, "
            "lifecycle state, and documentation completeness.\n"
            "2. Call `trace_lineage_backward` to verify deterministic provenance (Git commit hash, "
            "training run, and lakeFS dataset commit ID).\n"
            "3. Call `list_model_evaluations` to confirm all quality gates have status PASSED.\n"
            "4. Call `get_model_version_approval` to inspect approval status.\n"
            "Summarize any missing provenance links, failed thresholds, or blockers."
        )

    @mcp.prompt(
        name="compare_model_versions",
        description="Compare two versions of a ProvenanceHub model across metrics, datasets, and lineage.",
    )
    def compare_model_versions(model_id: str, version_a_id: str, version_b_id: str) -> str:
        return (
            f"Compare versions '{version_a_id}' and '{version_b_id}' of model '{model_id}':\n"
            "1. Call `get_model_detail` for version metadata and lifecycle states.\n"
            "2. Call `list_model_evaluations` for both versions to compare benchmark metrics.\n"
            "3. Call `trace_lineage_backward` for both versions to compare training datasets "
            "(lakeFS commits), hyperparameters, and Git commits.\n"
            "Present a concise side-by-side comparison table and highlight regressions or gains."
        )

    @mcp.prompt(
        name="draft_model_card",
        description="Draft a grounded Markdown model card from real ProvenanceHub lineage and evaluation records.",
    )
    def draft_model_card(model_id: str, version_id: str) -> str:
        return (
            f"Draft an accurate Markdown Model Card for model '{model_id}' (version '{version_id}'):\n"
            "1. Call `get_model_detail`, `get_model_card`, `trace_lineage_backward`, and "
            "`list_model_evaluations`.\n"
            "2. Draft sections for Overview, Architecture, Training Data (lakeFS commit), "
            "Evaluation Results, Intended Use, and Limitations using ONLY verified tool outputs.\n"
            "3. Only call `update_model_card` if explicitly requested, passing `expected_updated_at` "
            "from `get_model_card`."
        )
