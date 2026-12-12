"""Command-line interface for ProvenanceHub SDK & CI/CD governance checks."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from provenance_hub.client import ProvenanceHubClient
from provenance_hub.environment import calculate_file_sha256
from provenance_hub.exceptions import ProvenanceHubError


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level provenance-hub argument parser."""
    parser = argparse.ArgumentParser(
        prog="provenance-hub",
        description="ProvenanceHub CLI for model lineage, artifact verification, and CI gate checks.",
    )
    parser.add_argument("--api-url", default=None, help="Platform API base URL")
    parser.add_argument("--token", default=None, help="Bearer JWT or sov_ API token")

    sub = parser.add_subparsers(dest="command", required=True)

    # models
    models_parser = sub.add_parser("models", help="Inspect catalog models")
    models_sub = models_parser.add_subparsers(dest="models_cmd", required=True)

    models_list = models_sub.add_parser("list", help="List catalog models")
    models_list.add_argument("--project-id", default=None, help="Filter by project UUID")
    models_list.add_argument("--limit", type=int, default=50, help="Page limit")

    models_get = models_sub.add_parser("get", help="Get model details by ID")
    models_get.add_argument("model_id", help="Model UUID")

    # lineage
    lineage_parser = sub.add_parser("lineage", help="Trace or export model lineage")
    lineage_sub = lineage_parser.add_subparsers(dest="lineage_cmd", required=True)

    lineage_trace = lineage_sub.add_parser("trace", help="Trace backward lineage")
    lineage_trace.add_argument("model_version_id", help="ModelVersion UUID")

    lineage_export = lineage_sub.add_parser(
        "export", help="Export lineage as bundle, cyclonedx, or mermaid"
    )
    lineage_export.add_argument("model_version_id", help="ModelVersion UUID")
    lineage_export.add_argument(
        "--format",
        choices=["bundle", "cyclonedx", "mermaid"],
        default="bundle",
        help="Export format",
    )
    lineage_export.add_argument("--output", default=None, help="Optional output file path")

    # compare
    compare_parser = sub.add_parser("compare", help="Compare two versions of a model")
    compare_parser.add_argument("model_id", help="Model UUID")
    compare_parser.add_argument("--base", required=True, help="Baseline ModelVersion UUID")
    compare_parser.add_argument("--target", required=True, help="Target ModelVersion UUID")

    # verify-artifact
    verify_parser = sub.add_parser(
        "verify-artifact", help="Verify local model file SHA-256 against registry"
    )
    verify_parser.add_argument("file_path", help="Path to local model weights file")
    verify_parser.add_argument("--model-version", required=True, help="ModelVersion UUID")

    # gate-check
    gate_parser = sub.add_parser(
        "gate-check", help="Check approval and reproducibility gates for CI/CD"
    )
    gate_parser.add_argument("model_version_id", help="ModelVersion UUID")
    gate_parser.add_argument(
        "--require-reproducible",
        action="store_true",
        help="Fail if any reproducibility element is missing",
    )

    # audit
    audit_parser = sub.add_parser("audit", help="Audit trail verification commands")
    audit_sub = audit_parser.add_subparsers(dest="audit_cmd", required=True)
    audit_sub.add_parser("verify", help="Verify cryptographic audit hash chain integrity")

    # policy-check
    policy_parser = sub.add_parser(
        "policy-check", help="Evaluate declarative governance policy rules on a model version"
    )
    policy_parser.add_argument("model_version_id", help="ModelVersion UUID")
    policy_parser.add_argument(
        "--require-reproducible",
        action="store_true",
        help="Require complete reproducibility lineage package",
    )
    policy_parser.add_argument(
        "--min-evals",
        type=int,
        default=1,
        help="Minimum number of PASSED evaluations required",
    )
    policy_parser.add_argument(
        "--require-eval-type",
        action="append",
        default=[],
        help="Required evaluation type (can be passed multiple times)",
    )
    policy_parser.add_argument(
        "--require-card-section",
        action="append",
        default=[],
        help="Required Markdown heading in Model Card (can be passed multiple times)",
    )

    # impact
    impact_parser = sub.add_parser(
        "impact", help="Analyze downstream blast radius of a dataset or model version"
    )
    impact_parser.add_argument(
        "target_type",
        choices=["dataset_version", "model_version"],
        help="Source asset type",
    )
    impact_parser.add_argument("target_id", help="DatasetVersion or ModelVersion UUID")

    return parser


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2))


def run_cli(
    argv: Sequence[str] | None = None,
    client: ProvenanceHubClient | None = None,
) -> int:
    """Execute CLI command and return process exit code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    owns_client = client is None
    cli = client or ProvenanceHubClient(api_url=args.api_url, auth_token=args.token)

    try:
        if args.command == "models":
            if args.models_cmd == "list":
                _print_json(cli.list_models(project_id=args.project_id, limit=args.limit))
                return 0
            if args.models_cmd == "get":
                _print_json(cli.get_model(args.model_id))
                return 0

        if args.command == "lineage":
            if args.lineage_cmd == "trace":
                _print_json(cli.get_lineage_trace_backward(args.model_version_id))
                return 0
            if args.lineage_cmd == "export":
                res = cli.export_lineage(args.model_version_id, export_format=args.format)
                content = res.get("content")
                rendered = (
                    content
                    if isinstance(content, str)
                    else json.dumps(content, indent=2)
                )
                if args.output:
                    Path(args.output).write_text(rendered, encoding="utf-8")
                    print(
                        f"Exported {args.format} lineage to {args.output} "
                        f"(sha256={res.get('digest_sha256')})"
                    )
                else:
                    print(rendered)
                return 0

        if args.command == "compare":
            _print_json(cli.compare_model_versions(args.model_id, args.base, args.target))
            return 0

        if args.command == "verify-artifact":
            local_sha256, size_bytes = calculate_file_sha256(args.file_path)
            mv = cli.get_model_version(args.model_version)
            expected = (mv.get("weights_checksum_sha256") or "").strip().lower()
            if not expected:
                print(
                    f"FAIL: ModelVersion {args.model_version} has no registered SHA-256 checksum.",
                    file=sys.stderr,
                )
                return 1
            if local_sha256.lower() != expected:
                print(
                    f"FAIL: Checksum mismatch (local={local_sha256}, registered={expected}).",
                    file=sys.stderr,
                )
                return 1
            print(
                f"OK: {args.file_path} ({size_bytes} bytes) matches registered SHA-256 {expected}"
            )
            return 0

        if args.command == "gate-check":
            graph = cli.get_lineage_trace_backward(args.model_version_id)
            repro = graph.get("reproducibility") or {}
            approval = repro.get("approval") or {}
            evaluations = repro.get("evaluation") or []

            approved = approval.get("decision") == "APPROVED"
            passed_eval = any(ev.get("status") == "PASSED" for ev in evaluations)
            is_reproducible = bool(repro.get("is_reproducible"))

            failures: list[str] = []
            if not approved:
                failures.append(f"approval decision is {approval.get('decision') or 'MISSING'}")
            if not passed_eval:
                failures.append("no PASSED evaluation recorded")
            if args.require_reproducible and not is_reproducible:
                missing = ", ".join(repro.get("missing_elements") or [])
                failures.append(f"reproducibility incomplete ({missing})")

            if failures:
                print(f"GATE FAILED: {'; '.join(failures)}", file=sys.stderr)
                return 2

            print(
                f"GATE PASSED: model_version={args.model_version_id} "
                f"approved=True reproducible={is_reproducible}"
            )
            return 0

        if args.command == "audit":
            if args.audit_cmd == "verify":
                res = cli.verify_audit_chain()
                if not res.get("is_valid"):
                    print(
                        f"AUDIT CHAIN INVALID at id={res.get('broken_at_id')}: "
                        f"{res.get('failure_reason')}",
                        file=sys.stderr,
                    )
                    return 2
                print(
                    f"AUDIT CHAIN VALID: verified={res.get('verified_events')}/"
                    f"{res.get('total_events')} head={res.get('head_hash')}"
                )
                return 0

        if args.command == "policy-check":
            spec = {
                "require_reproducibility": args.require_reproducible,
                "min_passed_evaluations": args.min_evals,
                "required_eval_types": args.require_eval_type,
                "required_model_card_sections": args.require_card_section,
            }
            report = cli.evaluate_policy(args.model_version_id, policy=spec)
            if not report.get("passed"):
                failed = [
                    r.get("rule_id")
                    for r in (report.get("results") or [])
                    if not r.get("passed")
                ]
                print(
                    f"POLICY FAILED (score={report.get('score')}): "
                    f"failed_rules={', '.join(failed)}",
                    file=sys.stderr,
                )
                return 2
            print(
                f"POLICY PASSED: model_version={args.model_version_id} "
                f"score={report.get('score')} ({report.get('passed_rules')}/{report.get('total_rules')})"
            )
            return 0

        if args.command == "impact":
            _print_json(cli.get_blast_radius(args.target_type, args.target_id))
            return 0

    except ProvenanceHubError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        if owns_client:
            cli.close()

    return 1


def main() -> None:
    """Console script entrypoint for provenance-hub."""
    raise SystemExit(run_cli())
