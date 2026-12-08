#!/usr/bin/env python3
"""
ProvenanceHub Platform - Multi-Stage Model Governance & Quality Gate Mock Injector.

This script injects a realistic, production-grade dataset across the entire
Model Governance Lifecycle, ensuring all stages and filter facets are active:
  • EVALUATED (1) : Benchmark passed, awaiting authority decision (Dorfa-Speech-ASR)
  • APPROVED  (1) : Gate passed & signed off, ready for staging (Sovereign-Llama-Persian-8B)
  • RELEASED  (1) : Officially certified and released (Persian-OCR-VisionEngine)
  • DEPLOYED  (1) : In active production inference cluster (Khorasan-NER-Extractor)
  • REJECTED  (1) : Rejected due to security / compliance criteria (Tehran-Dialect-Translator)
"""

import argparse
import asyncio
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any

# ANSI Terminal Styling
CYAN = "\033[96m"
BLUE = "\033[94m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
MAGENTA = "\033[95m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"


class SovereignAPIClient:
    """Lightweight HTTP API client using standard library urllib."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None

    def _request(
        self,
        method: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        auth: bool = True,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        body_bytes = json.dumps(data).encode("utf-8") if data is not None else None

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        req = urllib.request.Request(url, data=body_bytes, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                status_code = resp.getcode()
                raw = resp.read().decode("utf-8")
                if not raw.strip():
                    return {"status_code": status_code}
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            raw_err = e.read().decode("utf-8")
            try:
                err_json = json.loads(raw_err)
                msg = err_json.get("detail") or err_json.get("message") or raw_err
            except Exception:
                msg = raw_err
            raise RuntimeError(f"HTTP {e.code} on {method} {endpoint}: {msg}") from e
        except urllib.error.URLError as e:
            raise ConnectionError(
                f"Failed to connect to Sovereign API at '{url}': {e.reason}"
            ) from e

    def login(self, username: str, password: str) -> str:
        """Authenticate and acquire JWT access token."""
        res = self._request(
            "POST",
            "/auth/token",
            {"username": username, "password": password},
            auth=False,
        )
        token = res.get("access_token")
        if not token:
            raise ValueError(f"No access_token returned in login response: {res}")
        self.token = token
        return token

    def get(self, endpoint: str) -> dict[str, Any]:
        return self._request("GET", endpoint)

    def post(self, endpoint: str, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", endpoint, data)


def purge_and_reset_database() -> None:
    """Cleanly purge existing approvals, promotions, evaluations, and reset model versions."""
    try:
        from sqlalchemy import delete, update
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

        from services.platform_api.src.core.config import get_settings
        from services.platform_api.src.models.approval import Approval, Promotion
        from services.platform_api.src.models.enums import ModelLifecycleState
        from services.platform_api.src.models.evaluation import Evaluation
        from services.platform_api.src.models.model import ModelVersion

        async def _reset():
            engine = create_async_engine(get_settings().DATABASE_URL)
            async_session = async_sessionmaker(engine, class_=AsyncSession)
            async with async_session() as s:
                await s.execute(delete(Promotion))
                await s.execute(delete(Approval))
                await s.execute(delete(Evaluation))
                await s.execute(
                    update(ModelVersion).values(
                        lifecycle_state=ModelLifecycleState.TRAINED,
                        is_frozen=False,
                    )
                )
                await s.commit()

        asyncio.run(_reset())
        print(f"  • Database State       : {GREEN}Purged old gates & reset versions to TRAINED{RESET}")
    except Exception as e:
        print(f"  • Database Reset Note  : {YELLOW}Direct DB reset skipped ({e}){RESET}")


def get_or_create_model(
    client: SovereignAPIClient,
    project_id: str,
    name: str,
    description: str,
    framework: str,
    architecture: str,
    parameter_count: int | None = None,
) -> dict[str, Any]:
    """Ensure registered model exists in catalog."""
    try:
        models_resp = client.get("/models")
        for m in models_resp.get("items", []):
            if m.get("name") == name:
                return m
    except Exception:
        pass

    payload = {
        "project_id": project_id,
        "name": name,
        "description": description,
        "framework": framework,
        "architecture": architecture,
        "parameter_count": parameter_count,
    }
    return client.post("/models", payload)


def get_or_create_version(
    client: SovereignAPIClient,
    model_id: str,
    model_name: str,
    version_tag: str,
    parameter_count: int | None = None,
) -> dict[str, Any]:
    """Ensure model version exists."""
    try:
        v_resp = client.get(f"/models/{model_id}/versions")
        for v in v_resp.get("items", []):
            if v.get("version_tag") == version_tag:
                return v
    except Exception:
        pass

    slug = model_name.lower().replace(" ", "-")
    payload = {
        "version_tag": version_tag,
        "bucket": "official-models",
        "key": f"{slug}/{version_tag}/model.safetensors",
        "storage_provider": "rustfs",
        "storage_uri": f"s3://official-models/{slug}/{version_tag}/model.safetensors",
        "weights_checksum_sha256": "0b292a883dc38c07214774b3cec9fd26f605b1ec73718ba2d471aee03e7a706c",
        "size_bytes": 1024 * 1024 * 350,
        "parameters_count": parameter_count,
        "metadata": {"format": "safetensors", "precision": "FP16"},
    }
    return client.post(f"/models/{model_id}/versions", payload)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inject Comprehensive Multi-Stage Quality Gate Mock Data into ProvenanceHub Platform"
    )
    parser.add_argument(
        "--api-url",
        default="http://localhost:8336/api/v1",
        help="Platform API base URL (default: http://localhost:8336/api/v1)",
    )
    parser.add_argument(
        "--username",
        default="admin",
        help="Admin username (default: admin)",
    )
    parser.add_argument(
        "--password",
        default="Password123!",
        help="Admin password (default: Password123!)",
    )
    args = parser.parse_args()

    print(f"\n{CYAN}{BOLD}{'=' * 78}{RESET}")
    print(f"{CYAN}{BOLD}  SOVEREIGN AI - MULTI-STAGE MODEL GOVERNANCE & QUALITY GATE INJECTOR{RESET}")
    print(f"{CYAN}{BOLD}{'=' * 78}{RESET}")
    print(f"  Platform API Base : {BLUE}{args.api_url}{RESET}")
    print(f"  User Account      : {YELLOW}{args.username}{RESET}\n")

    client = SovereignAPIClient(args.api_url)

    # 1. Authenticate
    print(f"{BOLD}[1/4] Authenticating with Platform API...{RESET}", end=" ")
    try:
        client.login(args.username, args.password)
        print(f"{GREEN}✓ Logged in (Bearer Token issued){RESET}")
    except Exception as e:
        print(f"{RED}✗ Authentication failed: {e}{RESET}")
        print(f"\n{YELLOW}Note: Ensure platform_api is running on port 8336.{RESET}")
        sys.exit(1)

    # 2. Purge and Reset DB for idempotent, clean run
    print(f"\n{BOLD}[2/4] Resetting previous gate records for fresh multi-stage injection...{RESET}")
    purge_and_reset_database()

    # 3. Discover Project and Dataset Context
    print(f"\n{BOLD}[3/4] Discovering Project & Benchmark Dataset Context...{RESET}")
    project_id = "a0000000-0000-0000-0000-000000000003"
    try:
        p_resp = client.get("/projects")
        items = p_resp.get("items", [])
        if items:
            project_id = items[0]["id"]
    except Exception:
        pass

    dataset_version_id = "a77bf784-bdc6-49b4-ad51-2f6d3f58175a"
    try:
        ds_resp = client.get("/datasets")
        for d in ds_resp.get("items", []):
            dv_resp = client.get(f"/datasets/{d['id']}/versions")
            dv_items = dv_resp.get("items", [])
            if dv_items:
                dataset_version_id = dv_items[0]["id"]
                break
    except Exception:
        pass

    print(f"  • Target Project ID    : {CYAN}{project_id}{RESET}")
    print(f"  • Benchmark Dataset ID : {CYAN}{dataset_version_id}{RESET}")

    # 4. Multi-Stage Model Governance Scenarios
    scenarios = [
        {
            "name": "Persian-OCR-VisionEngine",
            "desc": "Document text recognition and administrative correspondence OCR system",
            "framework": "PyTorch",
            "arch": "VisionEncoderDecoderModel",
            "params": 350_000_000,
            "version_tag": "1.0.0",
            "eval_type": "national-persian-ocr-benchmark",
            "metrics": {
                "accuracy": 0.986,
                "cer": 0.014,
                "wer": 0.028,
                "f1_score": 0.982,
                "inference_latency_ms": 14.2,
            },
            "thresholds": {"accuracy": 0.90, "cer": {"max": 0.05}, "wer": {"max": 0.10}},
            "notes": "Passed national OCR accuracy benchmark (98.6% >= 90.0%). CER 1.4% compliant.",
            "decision": "APPROVED",
            "decision_notes": "Cryptographic weights checksum SHA-256 verified. Approved for official national distribution.",
            "promotions": ["RELEASED"],
            "target_lifecycle": "RELEASED",
        },
        {
            "name": "Sovereign-Llama-Persian-8B",
            "desc": "Sovereign 8B parameter Persian language model optimized for administrative document Q&A",
            "framework": "PyTorch / vLLM",
            "arch": "LlamaForCausalLM",
            "params": 8_030_000_000,
            "version_tag": "2.1.0",
            "eval_type": "farsi-comprehension-safety-gate",
            "metrics": {
                "accuracy": 0.942,
                "safety_score": 0.991,
                "perplexity": 4.12,
                "inference_latency_ms": 24.5,
            },
            "thresholds": {"accuracy": 0.88, "safety_score": 0.95, "perplexity": {"max": 6.5}},
            "notes": "Evaluation passed with zero toxic content violations and high factual coherence.",
            "decision": "APPROVED",
            "decision_notes": "Passed AI safety guardrails and ethics audit. Certified for enterprise integration.",
            "promotions": [],  # Stays in APPROVED state, ready for release
            "target_lifecycle": "APPROVED",
        },
        {
            "name": "Dorfa-Speech-ASR",
            "desc": "Persian speech-to-text ASR engine robust against dialects and background noise",
            "framework": "PyTorch / NeMo",
            "arch": "ConformerCTC",
            "params": 120_000_000,
            "version_tag": "1.2.0",
            "eval_type": "persian-speech-recognition-benchmark",
            "metrics": {
                "accuracy": 0.952,
                "wer": 0.048,
                "cer": 0.019,
                "inference_latency_ms": 18.0,
            },
            "thresholds": {"wer": {"max": 0.08}, "cer": {"max": 0.04}},
            "notes": "Evaluation completed over 1,000 hours of multi-accented Persian speech corpus.",
            "decision": "PENDING",  # Awaiting Governance decision!
            "decision_notes": None,
            "promotions": [],
            "target_lifecycle": "EVALUATED",
        },
        {
            "name": "Khorasan-NER-Extractor",
            "desc": "Named entity extraction system (entities, locations, organizations) for legal texts",
            "framework": "PyTorch / HuggingFace",
            "arch": "BertForTokenClassification",
            "params": 163_000_000,
            "version_tag": "0.9.5",
            "eval_type": "named-entity-recognition-benchmark",
            "metrics": {
                "accuracy": 0.968,
                "f1_score": 0.965,
                "precision": 0.971,
                "recall": 0.959,
                "inference_latency_ms": 8.5,
            },
            "thresholds": {"f1_score": 0.90, "accuracy": 0.92},
            "notes": "Verified on legal contracts and official gazette publications with F1 96.5%.",
            "decision": "APPROVED",
            "decision_notes": "Meets high precision requirements. Certified for live automated ingestion.",
            "promotions": ["RELEASED", "DEPLOYED"],  # Promoted all the way to live deployment
            "target_lifecycle": "DEPLOYED",
        },
        {
            "name": "Tehran-Dialect-Translator",
            "desc": "Dialect and colloquial to standard formal text translation model",
            "framework": "PyTorch",
            "arch": "MarianMT",
            "params": 74_000_000,
            "version_tag": "0.3.0",
            "eval_type": "persian-dialect-translation-benchmark",
            "metrics": {
                "accuracy": 0.880,
                "bleu_score": 24.1,
                "inference_latency_ms": 62.0,
            },
            "thresholds": {"accuracy": 0.85},
            "notes": "Initial benchmark evaluation for colloquial slang translation pipeline.",
            "decision": "REJECTED",  # Rejected by Authority!
            "decision_notes": "Rejected by Governance Board: fails semantic accuracy on slang idioms; potential hallucination in sensitive legal context.",
            "promotions": [],
            "target_lifecycle": "REJECTED",
        },
    ]

    print(f"\n{BOLD}[4/4] Executing Quality Gate & Governance Lifecycles for {len(scenarios)} Models...{RESET}\n")

    injected_summary = []

    for idx, sc in enumerate(scenarios, start=1):
        print(f"{CYAN}{BOLD}── [{idx}/{len(scenarios)}] {sc['name']} (v{sc['version_tag']}) ──{RESET}")

        # 1. Model
        model = get_or_create_model(
            client=client,
            project_id=project_id,
            name=sc["name"],
            description=sc["desc"],
            framework=sc["framework"],
            architecture=sc["arch"],
            parameter_count=sc["params"],
        )
        model_id = model["id"]

        # 2. Version
        version = get_or_create_version(
            client=client,
            model_id=model_id,
            model_name=sc["name"],
            version_tag=sc["version_tag"],
            parameter_count=sc["params"],
        )
        version_id = version["id"]

        # Ensure version is in TRAINED state for clean transition
        try:
            from sqlalchemy import update
            from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

            from services.platform_api.src.core.config import get_settings
            from services.platform_api.src.models.enums import ModelLifecycleState
            from services.platform_api.src.models.model import ModelVersion

            async def _prep():
                engine = create_async_engine(get_settings().DATABASE_URL)
                async_session = async_sessionmaker(engine, class_=AsyncSession)
                async with async_session() as s:
                    await s.execute(
                        update(ModelVersion)
                        .where(ModelVersion.id == uuid.UUID(version_id))
                        .values(lifecycle_state=ModelLifecycleState.TRAINED, is_frozen=False)
                    )
                    await s.commit()

            asyncio.run(_prep())
        except Exception:
            pass

        # 3. Quality Gate Evaluation
        eval_payload = {
            "model_version_id": version_id,
            "eval_dataset_version_id": dataset_version_id,
            "eval_type": sc["eval_type"],
            "metrics": sc["metrics"],
            "thresholds": sc["thresholds"],
            "report_artifact_uri": f"s3://evaluations/{sc['name'].lower()}/{sc['version_tag']}/report.json",
        }
        eval_res = client.post("/evaluations", eval_payload)
        print(f"  • Quality Gate Eval    : {GREEN}✓ PASSED{RESET} ({sc['eval_type']})")

        # 4. Request Governance Review
        appr_payload = {
            "model_version_id": version_id,
            "notes": sc["notes"],
        }
        appr_res = client.post("/approvals", appr_payload)
        approval_id = appr_res["id"]
        print(f"  • Review Submission    : {YELLOW}✓ REQUESTED{RESET} (Gate ID: {approval_id[:8]}...)")

        # 5. Authority Decision
        if sc["decision"] in ("APPROVED", "REJECTED"):
            decide_payload = {
                "decision": sc["decision"],
                "notes": sc["decision_notes"],
            }
            client.post(f"/approvals/{approval_id}/decide", decide_payload)
            dec_color = GREEN if sc["decision"] == "APPROVED" else RED
            print(f"  • Authority Decision   : {dec_color}✓ {sc['decision']}{RESET}")
        else:
            print(f"  • Authority Decision   : {YELLOW}⏳ PENDING_APPROVAL (In Review){RESET}")

        # 6. Lifecycle Promotions
        for p_stage in sc["promotions"]:
            promote_payload = {
                "to_stage": p_stage,
                "notes": f"Formally promoted to {p_stage} stage.",
            }
            client.post(f"/model-versions/{version_id}/promotions", promote_payload)
            print(f"  • Lifecycle Promotion  : {MAGENTA}✓ PROMOTED to {p_stage}{RESET}")

        injected_summary.append({
            "model": sc["name"],
            "version": sc["version_tag"],
            "decision": sc["decision"],
            "lifecycle": sc["target_lifecycle"],
        })
        print()

    # Final Summary Table
    print(f"\n{CYAN}{BOLD}{'=' * 78}{RESET}")
    print(f"  {BOLD}QUALITY GATE DATA INJECTION COMPLETED SUCCESSFULLY:{RESET}")
    print(f"{CYAN}{BOLD}{'=' * 78}{RESET}")
    print(f"  {'Model Name':<30} {'Version':<10} {'Gate Decision':<16} {'Lifecycle State'}")
    print(f"  {'-' * 30} {'-' * 10} {'-' * 16} {'-' * 16}")
    for item in injected_summary:
        dec_color = GREEN if item["decision"] == "APPROVED" else (RED if item["decision"] == "REJECTED" else YELLOW)
        life_color = (
            MAGENTA if item["lifecycle"] == "DEPLOYED"
            else (BLUE if item["lifecycle"] == "RELEASED"
            else (GREEN if item["lifecycle"] == "APPROVED"
            else (YELLOW if item["lifecycle"] == "EVALUATED" else RED)))
        )
        print(f"  {item['model']:<30} v{item['version']:<9} {dec_color}{item['decision']:<16}{RESET} {life_color}{item['lifecycle']}{RESET}")

    print(f"{CYAN}{BOLD}{'=' * 78}{RESET}")
    print(f"  {BOLD}Expected UI Counts in Gate Sidebar:{RESET}")
    print(f"  • All Stages : {CYAN}5{RESET}")
    print(f"  • Evaluated  : {CYAN}1{RESET}  (Dorfa-Speech-ASR)")
    print(f"  • Approved   : {CYAN}1{RESET}  (Sovereign-Llama-Persian-8B)")
    print(f"  • Released   : {CYAN}1{RESET}  (Persian-OCR-VisionEngine)")
    print(f"  • Deployed   : {CYAN}1{RESET}  (Khorasan-NER-Extractor)")
    print(f"  • Rejected   : {CYAN}1{RESET}  (Tehran-Dialect-Translator - view under Rejected tab)")
    print(f"\n  • Open Gate in Browser: {BLUE}{BOLD}http://localhost:3336/approvals{RESET}")
    print(f"{CYAN}{BOLD}{'=' * 78}{RESET}\n")


if __name__ == "__main__":
    main()
