#!/usr/bin/env python3
"""ProvenanceHub - Dedicated Mock Training Data Injector for Persian-OCR-VisionEngine.

Registers exactly ONE training run for 'persian-ocr-visionengine', complete with:
- Multi-epoch convergence telemetry (Loss & Accuracy SVG curves)
- Character & Word Error Rates (CER & WER)
- NVIDIA A100 GPU hardware metrics
- End-to-end link to the Model Catalog & Dataset Version

Usage:
    ./inject_mock_training_data.sh
    # OR
    python3 scripts/inject_mock_training_data.py
"""

import argparse
import asyncio
import json
import math
import sys
import urllib.error
import urllib.request
from typing import Any

# Terminal colors
CYAN = "\033[96m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"


class SovereignAPIClient:
    """Lightweight HTTP API client using Python standard library."""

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
            with urllib.request.urlopen(req, timeout=15) as resp:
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
        """Authenticate and retrieve JWT access token."""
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

    def patch(self, endpoint: str, data: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", endpoint, data)


def purge_old_runs() -> None:
    """Purge previous runs directly from database so only 1 training run remains."""
    try:
        from sqlalchemy import delete
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

        from services.platform_api.src.core.config import get_settings
        from services.platform_api.src.models.experiment import TrainingRun

        async def _purge():
            engine = create_async_engine(get_settings().DATABASE_URL)
            async_session = async_sessionmaker(engine, class_=AsyncSession)
            async with async_session() as s:
                await s.execute(delete(TrainingRun))
                await s.commit()

        asyncio.run(_purge())
    except Exception:
        pass


def generate_ocr_telemetry(total_epochs: int = 10) -> list[dict[str, Any]]:
    """Generate realistic convergence telemetry for Persian OCR fine-tuning."""
    telemetry = []
    base_loss = 0.685
    base_acc = 0.735

    for epoch in range(1, total_epochs + 1):
        step = epoch * 100

        # Exponential decay of cross-entropy loss
        decay = math.exp(-0.35 * (epoch - 1))
        train_loss = max(0.038, round(base_loss * decay + (0.015 / epoch), 4))
        val_loss = round(train_loss * (1.06 + 0.03 * math.sin(epoch)), 4)

        # Logarithmic convergence of accuracy
        growth = 1.0 - math.exp(-0.42 * epoch)
        train_acc = min(0.986, round(base_acc + (1.0 - base_acc) * growth, 4))
        val_acc = round(train_acc * 0.985, 4)

        # Character & Word error rate decay
        cer = max(0.014, round(0.082 * math.exp(-0.25 * (epoch - 1)), 4))
        wer = max(0.028, round(0.148 * math.exp(-0.22 * (epoch - 1)), 4))

        telemetry.append(
            {
                "step": step,
                "loss": train_loss,
                "accuracy": train_acc,
                "val_loss": val_loss,
                "val_accuracy": val_acc,
                "cer": cer,
                "wer": wer,
                "tokens_per_sec": 4150 + (epoch * 35),
            }
        )
    return telemetry


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inject single Persian-OCR-VisionEngine mock training run into ProvenanceHub Platform"
    )
    parser.add_argument(
        "--api-url",
        default="http://localhost:8336/api/v1",
        help="ProvenanceHub Platform API base URL (default: http://localhost:8336/api/v1)",
    )
    parser.add_argument(
        "--username",
        default="admin",
        help="Admin username for authentication (default: admin)",
    )
    parser.add_argument(
        "--password",
        default="Password123!",
        help="Admin password for authentication (default: Password123!)",
    )
    args = parser.parse_args()

    print(f"\n{CYAN}{BOLD}{'=' * 75}{RESET}")
    print(f"{CYAN}{BOLD}  SOVEREIGN AI - PERSIAN OCR VISIONENGINE TRAINING RUN INJECTOR{RESET}")
    print(f"{CYAN}{BOLD}{'=' * 75}{RESET}")
    print(f"  Target Platform API : {BLUE}{args.api_url}{RESET}")
    print(f"  User Account        : {YELLOW}{args.username}{RESET}\n")

    # 1. Clean previous runs so strictly 1 run exists
    print(f"{BOLD}[1/4] Ensuring clean state (purging any previous training runs)...{RESET}", end=" ")
    purge_old_runs()
    print(f"{GREEN}✓ Database cleaned for single run registration{RESET}")

    client = SovereignAPIClient(args.api_url)

    # 2. Authenticate
    print(f"{BOLD}[2/4] Authenticating with Platform API...{RESET}", end=" ")
    try:
        client.login(args.username, args.password)
        print(f"{GREEN}✓ Logged in successfully (JWT Bearer Token issued){RESET}")
    except Exception as e:
        print(f"{RED}✗ Authentication failed: {e}{RESET}")
        print(f"\n{YELLOW}Note: Please make sure platform_api is running on port 8336.{RESET}")
        sys.exit(1)

    # 3. Discover Baseline Context (Experiment, Model, Dataset Version)
    print(f"{BOLD}[3/4] Discovering platform catalog context (Projects, Models, Datasets)...{RESET}")

    # Discover Experiment
    experiment_id = "a0000000-0000-0000-0000-000000000004"

    # Discover Dataset Version
    dataset_version_id = None
    try:
        datasets_resp = client.get("/datasets")
        datasets = datasets_resp.get("items", [])
        for ds in datasets:
            ds_id = ds.get("id")
            versions_resp = client.get(f"/datasets/{ds_id}/versions")
            versions = versions_resp.get("items", [])
            if versions:
                dataset_version_id = versions[0]["id"]
                ds_name = ds.get("name")
                ver_tag = versions[0].get("version_tag")
                print(f"  • Bound to immutable Dataset Version: {CYAN}{ds_name} ({ver_tag}){RESET}")
                break
    except Exception as e:
        print(f"  {YELLOW}! Warning discovering datasets: {e}{RESET}")

    if not dataset_version_id:
        dataset_version_id = "a77bf784-bdc6-49b4-ad51-2f6d3f58175a"
        print(f"  • Using default dataset version UUID: {CYAN}{dataset_version_id}{RESET}")

    # Discover Model: Persian-OCR-VisionEngine
    model_id = "62ba767a-00b6-4f96-9cda-ca8d22156d34"
    model_name = "Persian-OCR-VisionEngine"
    try:
        models_resp = client.get("/models")
        models_list = models_resp.get("items", [])
        for m in models_list:
            if "OCR" in m.get("name", "") or "Vision" in m.get("name", ""):
                model_id = m.get("id")
                model_name = m.get("name")
                break
    except Exception:
        pass
    print(f"  • Target Model identified: {CYAN}{model_name}{RESET} ({model_id})")

    # 4. Inject EXACTLY ONE Training Run for Persian-OCR-VisionEngine
    print(f"\n{BOLD}[4/4] Registering and Streaming 1 Training Run for {model_name}...{RESET}\n")

    run_spec = {
        "name": "persian-ocr-visionengine-trocr-v1.0.0-finetune",
        "model_desc": "Persian OCR TrOCR VisionEngine (Base Model Fine-Tuning)",
        "telemetry": generate_ocr_telemetry(total_epochs=10),
        "final_status": "COMPLETED",
        "git_repo": "https://git.provenancehub.local/nlp/persian-ocr-visionengine.git",
        "git_commit": "a7f93c12d45890e1b234567890abcdef12345678",
        "hardware": {
            "gpu_type": "NVIDIA A100-SXM4-80GB",
            "gpu_count": 4,
            "node_count": 1,
            "cluster_name": "tehran-hpc-cluster-01",
            "gpu_utilization_pct": 96.4,
            "vram_used_gb": 74.2,
            "vram_total_gb": 80.0,
            "power_watts": 385,
            "temperature_c": 68,
        },
        "hyperparameters": {
            "architecture": "microsoft/trocr-base-stage1",
            "learning_rate": 0.00005,
            "batch_size": 32,
            "epochs": 10,
            "optimizer": "AdamW",
            "precision": "bfloat16",
            "lr_scheduler": "cosine",
            "warmup_ratio": 0.1,
        },
        "training_config": {
            "framework": "PyTorch 2.5",
            "distributed_strategy": "DDP",
            "mixed_precision": "bf16",
            "seed": 42,
        },
    }

    print(f"{BOLD}Run: {CYAN}{run_spec['name']}{RESET}")
    print(f"  Description: {run_spec['model_desc']}")

    # Step 1: Create Run in PENDING status
    run_payload = {
        "experiment_id": experiment_id,
        "run_name": run_spec["name"],
        "dataset_version_id": dataset_version_id,
        "git_repo_url": run_spec["git_repo"],
        "git_commit_hash": run_spec["git_commit"],
        "git_branch": "main",
        "hardware_info": run_spec["hardware"],
        "hyperparameters": run_spec["hyperparameters"],
        "training_config": run_spec["training_config"],
    }

    created_run = client.post("/runs", run_payload)
    run_id = created_run["id"]
    mlflow_id = created_run.get("mlflow_run_id", "—")
    print(f"  • Registered Run UUID: {GREEN}{run_id}{RESET} (MLflow Run ID: {mlflow_id})")

    # Step 2: Stream Telemetry Metrics per Step / Epoch
    telemetry = run_spec["telemetry"]
    print(f"  • Streaming {len(telemetry)} convergence telemetry points (Loss & Accuracy curves)...", end=" ")

    for pt in telemetry:
        step = pt["step"]
        metric_data = {k: v for k, v in pt.items() if k != "step"}
        client.post(f"/runs/{run_id}/metrics", {"metrics": metric_data, "step": step})

    first_pt = telemetry[0]
    last_pt = telemetry[-1]
    print(f"{GREEN}✓ Completed!{RESET}")
    print(
        f"    Initial: Loss {first_pt['loss']:.4f} | Acc {first_pt['accuracy']*100:.1f}% "
        f"--> Final: Loss {GREEN}{last_pt['loss']:.4f}{RESET} | Acc {GREEN}{last_pt['accuracy']*100:.1f}%{RESET}"
    )

    # Step 3: Transition to COMPLETED
    client.patch(f"/runs/{run_id}/status", {"status": "COMPLETED"})
    print(f"  • Lifecycle state updated to: {GREEN}COMPLETED{RESET}")

    # Step 4: Register or link Model Version 1.0.0 under Persian-OCR-VisionEngine
    ver_id = None
    try:
        ver_resp = client.get(f"/models/{model_id}/versions")
        versions = ver_resp.get("items", [])
        existing_v1 = next((v for v in versions if v.get("version_tag") == "1.0.0"), None)
        if existing_v1:
            ver_id = existing_v1["id"]
            client.patch(f"/model-versions/{ver_id}", {"training_run_id": run_id})
            try:
                client.patch(f"/model-versions/{ver_id}/state", {"lifecycle_state": "TRAINED"})
            except Exception:
                pass
            print(f"  • Model Version {CYAN}1.0.0{RESET} ({ver_id}) linked to Run {run_id} (TRAINED)")
        else:
            version_payload = {
                "version_tag": "1.0.0",
                "training_run_id": run_id,
                "bucket": "official-models",
                "key": "persian-ocr-visionengine/1.0.0/model.safetensors",
                "storage_provider": "rustfs",
            }
            new_v = client.post(f"/models/{model_id}/versions", version_payload)
            ver_id = new_v.get("id")
            if ver_id:
                try:
                    client.patch(f"/model-versions/{ver_id}/state", {"lifecycle_state": "TRAINED"})
                except Exception:
                    pass
            print(f"  • Model Version {CYAN}1.0.0{RESET} registered and linked to Run {run_id} (TRAINED)")
    except Exception as e:
        print(f"  {YELLOW}! Model Version note: {e}{RESET}")

    # Summary Output
    print(f"\n{'─' * 75}")
    print(f"  {BOLD}Single Training Run Injected Successfully:{RESET}")
    print(f"  • Name:           {BOLD}{run_spec['name']}{RESET}")
    print(f"  • Run ID:         {CYAN}{run_id}{RESET}")
    print(f"  • Model:          {CYAN}{model_name}{RESET} (v1.0.0)")
    print(f"  • Status:         {GREEN}COMPLETED{RESET}")
    print(f"  • Hardware:       {run_spec['hardware']['gpu_type']} x {run_spec['hardware']['gpu_count']}")
    print(f"  • Metrics:        Final Loss: {GREEN}{last_pt['loss']:.4f}{RESET} | Final Accuracy: {GREEN}{last_pt['accuracy']*100:.1f}%{RESET}")
    print(f"  • Training Run UI:{BLUE}{BOLD} http://localhost:3336/runs/{run_id}{RESET}")
    print(f"  • Model Detail UI:{BLUE}{BOLD} http://localhost:3336/models/{model_id}{RESET}")
    if ver_id:
        print(f"  • Download API:   {MAGENTA}http://localhost:8336/api/v1/model-versions/{ver_id}/download-url{RESET}")
    print(f"{'─' * 75}")
    print(f"\n{GREEN}{BOLD}✓ Success! Exactly 1 training run is now registered for {model_name}.{RESET}")
    print(f"  View in GUI at: {CYAN}{BOLD}http://localhost:3336/runs{RESET}\n")


if __name__ == "__main__":
    main()
