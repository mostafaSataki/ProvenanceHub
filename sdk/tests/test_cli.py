"""Unit tests for the provenance-hub CLI."""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path

import httpx
from provenance_hub.cli import run_cli
from provenance_hub.client import ProvenanceHubClient


def _make_client(handler) -> ProvenanceHubClient:
    return ProvenanceHubClient(
        api_url="http://testserver",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_cli_verify_artifact_match_and_mismatch(tmp_path: Path, capsys) -> None:
    """Verify verify-artifact exits 0 on SHA-256 match and 1 on mismatch."""
    weights = tmp_path / "model.safetensors"
    payload = b"provenance-hub-weights-v1"
    weights.write_bytes(payload)
    expected_sha = hashlib.sha256(payload).hexdigest()
    mv_id = str(uuid.uuid4())

    client = _make_client(
        lambda req: httpx.Response(
            200,
            json={"id": mv_id, "weights_checksum_sha256": expected_sha},
        )
    )
    code = run_cli(["verify-artifact", str(weights), "--model-version", mv_id], client=client)
    assert code == 0
    assert "OK:" in capsys.readouterr().out

    mismatch_client = _make_client(
        lambda req: httpx.Response(
            200,
            json={"id": mv_id, "weights_checksum_sha256": "0" * 64},
        )
    )
    bad_code = run_cli(
        ["verify-artifact", str(weights), "--model-version", mv_id],
        client=mismatch_client,
    )
    assert bad_code == 1
    assert "FAIL: Checksum mismatch" in capsys.readouterr().err


def test_cli_gate_check_pass_and_fail(capsys) -> None:
    """Verify gate-check enforces approval, evaluations, and --require-reproducible."""
    mv_id = str(uuid.uuid4())

    passing_client = _make_client(
        lambda req: httpx.Response(
            200,
            json={
                "root_id": f"model_version:{mv_id}",
                "reproducibility": {
                    "is_reproducible": False,
                    "missing_elements": ["Base Model"],
                    "approval": {"decision": "APPROVED"},
                    "evaluation": [{"status": "PASSED"}],
                },
            },
        )
    )
    assert run_cli(["gate-check", mv_id], client=passing_client) == 0
    assert "GATE PASSED" in capsys.readouterr().out

    assert run_cli(["gate-check", mv_id, "--require-reproducible"], client=passing_client) == 2
    assert "reproducibility incomplete" in capsys.readouterr().err


def test_cli_lineage_export_and_compare(tmp_path: Path, capsys) -> None:
    """Verify lineage export writes output file and compare prints JSON."""
    mv_id = str(uuid.uuid4())
    model_id = str(uuid.uuid4())
    out_file = tmp_path / "lineage.mmd"

    def handler(req: httpx.Request) -> httpx.Response:
        if "/api/v1/lineage/export/" in req.url.path:
            return httpx.Response(
                200,
                json={
                    "model_version_id": mv_id,
                    "format": "mermaid",
                    "digest_sha256": "abc123",
                    "content": "flowchart LR\n    n0[\"MODEL_VERSION: v1\"]\n",
                },
            )
        if "/compare" in req.url.path:
            return httpx.Response(200, json={"model_id": model_id, "metric_deltas": []})
        return httpx.Response(404)

    client = _make_client(handler)
    code = run_cli(
        ["lineage", "export", mv_id, "--format", "mermaid", "--output", str(out_file)],
        client=client,
    )
    assert code == 0
    assert out_file.read_text(encoding="utf-8").startswith("flowchart LR")
    assert "sha256=abc123" in capsys.readouterr().out

    cmp_code = run_cli(
        ["compare", model_id, "--base", mv_id, "--target", mv_id],
        client=client,
    )
    assert cmp_code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["model_id"] == model_id


def test_cli_audit_verify(capsys) -> None:
    """Verify audit verify exits 0 when valid and 2 when chain is broken."""
    ok_client = _make_client(
        lambda req: httpx.Response(
            200,
            json={
                "is_valid": True,
                "total_events": 5,
                "verified_events": 5,
                "head_hash": "a" * 64,
            },
        )
    )
    assert run_cli(["audit", "verify"], client=ok_client) == 0
    assert "AUDIT CHAIN VALID" in capsys.readouterr().out

    bad_client = _make_client(
        lambda req: httpx.Response(
            200,
            json={
                "is_valid": False,
                "total_events": 5,
                "verified_events": 2,
                "broken_at_id": 3,
                "failure_reason": "digest mismatch",
            },
        )
    )
    assert run_cli(["audit", "verify"], client=bad_client) == 2
    assert "AUDIT CHAIN INVALID at id=3" in capsys.readouterr().err


def test_cli_policy_check(capsys) -> None:
    """Verify policy-check exits 0 when passed and 2 when policy fails."""
    mv_id = str(uuid.uuid4())
    ok_client = _make_client(
        lambda req: httpx.Response(
            200,
            json={"passed": True, "score": 1.0, "passed_rules": 4, "total_rules": 4, "results": []},
        )
    )
    assert run_cli(["policy-check", mv_id, "--require-reproducible"], client=ok_client) == 0
    assert "POLICY PASSED" in capsys.readouterr().out

    bad_client = _make_client(
        lambda req: httpx.Response(
            200,
            json={
                "passed": False,
                "score": 0.5,
                "passed_rules": 2,
                "total_rules": 4,
                "results": [
                    {"rule_id": "formal_approval_granted", "passed": False},
                    {"rule_id": "required_eval_types", "passed": False},
                ],
            },
        )
    )
    assert run_cli(["policy-check", mv_id, "--require-eval-type", "safety"], client=bad_client) == 2
    err = capsys.readouterr().err
    assert "POLICY FAILED" in err
    assert "formal_approval_granted" in err


def test_cli_impact(capsys) -> None:
    """Verify impact command fetches blast radius report and prints JSON."""
    dv_id = str(uuid.uuid4())
    client = _make_client(
        lambda req: httpx.Response(
            200,
            json={
                "source_type": "DATASET_VERSION",
                "source_id": dv_id,
                "total_downstream_models": 3,
                "risk_level": "HIGH",
            },
        )
    )
    assert run_cli(["impact", "dataset_version", dv_id], client=client) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["risk_level"] == "HIGH"
    assert out["total_downstream_models"] == 3
