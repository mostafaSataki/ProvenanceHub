#!/usr/bin/env python3
"""ProvenanceHub - Submit Model Version for Governance Review Example.

Demonstrates requesting formal governance review for a registered, evaluated
model version using the official ProvenanceHub Python SDK.

Usage:
    python examples/submit_review_request.py --api-url http://127.0.0.1:8000
    python examples/submit_review_request.py --version-id <REAL_MODEL_VERSION_UUID>
"""

import argparse
import sys
import uuid
from pathlib import Path
from typing import Any

# Ensure sdk/python/src is in sys.path when running directly
sdk_src = str(Path(__file__).resolve().parent.parent / "src")
if sdk_src not in sys.path:
    sys.path.insert(0, sdk_src)

from provenance_hub.client import ProvenanceHubClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Submit a registered model version for governance quality gate review via the SDK."
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="http://127.0.0.1:8336",
        help="Base URL of ProvenanceHub Platform API (default: http://127.0.0.1:8336)",
    )
    parser.add_argument(
        "--username",
        type=str,
        default="admin",
        help="Username for authentication (default: admin)",
    )
    parser.add_argument(
        "--password",
        type=str,
        default="Password123!",
        help="Password for authentication (default: Password123!)",
    )
    parser.add_argument(
        "--version-id",
        type=str,
        default=None,
        help="Real UUID of the registered ModelVersion to submit (if omitted, catalog will be searched)",
    )
    parser.add_argument(
        "--notes",
        type=str,
        default="Passed enterprise OCR quality benchmarks with zero threshold violations. Ready for governance sign-off.",
        help="Governance request justification notes",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print("=" * 70)
    print("  ProvenanceHub - Governance Review Request (SDK)")
    print("=" * 70)

    # 1. Initialize SDK client and authenticate
    print(f"\n[1/4] Connecting to platform at {args.api_url} as '{args.username}'...")
    client = ProvenanceHubClient(api_url=args.api_url)

    try:
        token_info = client.login(username=args.username, password=args.password)
        print(f"  ✓ Authentication successful (Token type: {token_info.get('token_type', 'Bearer')})")
    except Exception as e:
        print(f"  ✗ Authentication failed: {e}")
        sys.exit(1)

    # 2. Resolve target ModelVersion ID
    target_version_id = args.version_id
    target_version_info: dict[str, Any] | None = None

    if not target_version_id:
        print("\n[2/4] Searching platform catalog for eligible model versions...")
        try:
            models_data = client.get_models()
            models_list = models_data.get("items", []) if isinstance(models_data, dict) else models_data

            candidate_versions: list[dict[str, Any]] = []
            for m in models_list:
                m_id = m.get("id")
                m_name = m.get("name", "Unknown")
                versions_data = client.get_model_versions(m_id)
                v_items = versions_data.get("items", []) if isinstance(versions_data, dict) else versions_data
                for v in v_items:
                    v["_model_name"] = m_name
                    candidate_versions.append(v)

            if not candidate_versions:
                print("  ✗ No model versions found in catalog.")
                print("    Please run training and register a model checkpoint first.")
                sys.exit(1)

            print(f"  Found {len(candidate_versions)} registered model version(s):")
            for idx, cv in enumerate(candidate_versions):
                print(
                    f"    [{idx + 1}] {cv['_model_name']}:v{cv.get('version_tag')} "
                    f"| ID: {cv.get('id')} | State: {cv.get('lifecycle_state')}"
                )

            # Prioritize EVALUATED versions, then PENDING_APPROVAL
            evaluated_versions = [cv for cv in candidate_versions if cv.get("lifecycle_state") == "EVALUATED"]
            if evaluated_versions:
                target_version_info = evaluated_versions[0]
                target_version_id = str(target_version_info["id"])
                print(
                    f"\n  ✓ Selected evaluated candidate: {target_version_info['_model_name']}:v{target_version_info.get('version_tag')} "
                    f"({target_version_id})"
                )
            else:
                target_version_info = candidate_versions[0]
                target_version_id = str(target_version_info["id"])
                print(
                    f"\n  Using first candidate: {target_version_info['_model_name']}:v{target_version_info.get('version_tag')} "
                    f"({target_version_id}) [State: {target_version_info.get('lifecycle_state')}]"
                )

        except Exception as e:
            print(f"  ✗ Failed to query models catalog: {e}")
            sys.exit(1)
    else:
        # Validate UUID format
        try:
            uuid.UUID(target_version_id)
        except ValueError:
            print(f"  ✗ Invalid model_version_id format: '{target_version_id}'. Must be a valid UUID.")
            sys.exit(1)
        print(f"\n[2/4] Using specified ModelVersion UUID: {target_version_id}")

    # 3. Check existing approval records
    print("\n[3/4] Inspecting existing governance records for version...")
    try:
        approvals_data = client.get_approvals()
        appr_items = approvals_data.get("items", []) if isinstance(approvals_data, dict) else approvals_data
        existing_appr = next((a for a in appr_items if a.get("model_version_id") == target_version_id), None)

        if existing_appr:
            decision = existing_appr.get("decision")
            print(f"  ℹ Existing approval record found: ID {existing_appr.get('id')}")
            print(f"    Current Decision: {decision}")
            print(f"    Requested By: {existing_appr.get('requested_by')}")
            if decision in ("APPROVED", "REJECTED"):
                print(f"  ⚠ Notice: This version has already been finalized as '{decision}'.")
                print("    Submitting will return the finalized state without recreating the request.")
    except Exception as e:
        print(f"  (Could not fetch approval list: {e})")

    # 4. Submit for review via SDK
    print(f"\n[4/4] Submitting ModelVersion {target_version_id} for Governance Review...")
    try:
        # Use top-level SDK method or client method interchangeably
        approval_result = client.request_approval(
            model_version_id=target_version_id,
            notes=args.notes,
        )

        print("\n" + "=" * 70)
        print("  ✓ SUCCESS: Review Request Registered in Governance Gate")
        print("=" * 70)
        print(f"  Approval Request ID : {approval_result.get('id')}")
        print(f"  Model Version ID    : {approval_result.get('model_version_id')}")
        print(f"  Decision Status     : {approval_result.get('decision')}")
        print(f"  Lifecycle State     : {approval_result.get('lifecycle_state')}")
        print(f"  Requested By        : {approval_result.get('requested_by')}")
        print(f"  Notes               : {approval_result.get('decision_notes')}")
        print(f"  Created At          : {approval_result.get('created_at')}")
        print("\n  Track and decide this request in the ProvenanceHub Web UI:")
        print("  http://localhost:3336/approvals")
        print("=" * 70)

    except Exception as e:
        print(f"\n  ✗ Review submission rejected by server: {e}")
        print("    Tip: A version must be in 'EVALUATED' state with passing benchmark evaluations")
        print("    before an approval request can be accepted by the governance engine.")
        sys.exit(1)


if __name__ == "__main__":
    main()
