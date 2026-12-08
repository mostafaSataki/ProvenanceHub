#!/usr/bin/env python3
"""
ProvenanceHub — External Training Telemetry Worker Simulator
-----------------------------------------------------------
This script demonstrates how an external training cluster (Slurm, Kubernetes,
bare-metal GPU node, or cloud VM) streams real-time loss and accuracy metrics
to the ProvenanceHub platform.

Usage:
    python scripts/demo_external_training.py --steps 20 --interval 1.0
    python scripts/demo_external_training.py --run-id <UUID> --steps 30
"""

import argparse
import math
import random
import sys
import time
from typing import Any

try:
    import httpx
except ImportError:
    print("[ERROR] 'httpx' is required for this demo. Install via: pip install httpx")
    sys.exit(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stream training loss and accuracy telemetry to ProvenanceHub platform"
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="http://127.0.0.1:8000",
        help="Base URL of ProvenanceHub Platform API (default: http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Existing TrainingRun UUID (if omitted, an active run will be found or registered)",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=25,
        help="Total training steps to simulate (default: 25)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.2,
        help="Seconds between metric steps (default: 1.2s)",
    )
    parser.add_argument(
        "--token",
        type=str,
        default=None,
        help="Optional API token or Bearer JWT for authentication",
    )
    return parser.parse_args()


def get_headers(token: str | None) -> dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def find_or_create_run(client: httpx.Client, base_url: str, headers: dict[str, str]) -> str:
    """Find the latest active/pending run or register a new training run."""
    # 1. Try to list existing runs
    try:
        res = client.get(f"{base_url}/api/v1/runs?limit=10", headers=headers, timeout=5.0)
        if res.status_code == 200:
            data = res.json()
            items = data.get("items", [])
            for item in items:
                if item.get("status") in ("PENDING", "RUNNING"):
                    print(f"[*] Found existing active run: '{item['run_name']}' ({item['id']})")
                    return item["id"]
    except Exception as exc:
        print(f"[!] Could not query existing runs: {exc}")

    # 2. Query experiments to register a new run
    exp_id = None
    try:
        exp_res = client.get(f"{base_url}/api/v1/projects", headers=headers, timeout=5.0)
        if exp_res.status_code == 200:
            projects = exp_res.json().get("items", [])
            if projects:
                p_id = projects[0]["id"]
                exps_res = client.get(
                    f"{base_url}/api/v1/projects/{p_id}/experiments",
                    headers=headers,
                    timeout=5.0,
                )
                if exps_res.status_code == 200:
                    exps = exps_res.json().get("items", [])
                    if exps:
                        exp_id = exps[0]["id"]
    except Exception:
        pass

    if not exp_id:
        print("[!] No existing experiment found. Please launch a run from the Web UI first,")
        print("    or pass an explicit --run-id <UUID> argument.")
        sys.exit(1)

    # 3. Create run
    run_name = f"Remote-Worker-H100-{int(time.time())}"
    create_payload = {
        "experiment_id": exp_id,
        "run_name": run_name,
        "git_repo_url": "https://git.provenancehub.local/nlp/dorren-llm.git",
        "git_commit_hash": "a" * 40,
        "git_branch": "feature/remote-telemetry",
        "training_config": {"precision": "bfloat16", "deepspeed": "ZeRO-3"},
        "hyperparameters": {"learning_rate": 2e-4, "batch_size": 256, "sequence_length": 4096},
        "hardware_info": {
            "gpu_type": "NVIDIA H100 SXM5 80GB",
            "gpu_count": 8,
            "node_count": 1,
            "cluster_name": "tehran-dc1-compute",
        },
    }
    create_res = client.post(
        f"{base_url}/api/v1/runs", json=create_payload, headers=headers, timeout=10.0
    )
    if create_res.status_code not in (200, 201):
        print(f"[ERROR] Failed to register run: {create_res.status_code} {create_res.text}")
        sys.exit(1)

    new_run = create_res.json()
    print(f"[+] Successfully registered new run: '{new_run['run_name']}' ({new_run['id']})")
    return new_run["id"]


def main() -> None:
    args = parse_args()
    base_url = args.api_url.rstrip("/")
    headers = get_headers(args.token)

    print("=" * 70)
    print("  SOVEREIGN AI — EXTERNAL TRAINING TELEMETRY WORKER SIMULATOR")
    print("=" * 70)
    print(f"[*] Connecting to Platform API: {base_url}")

    with httpx.Client() as client:
        # Resolve target run ID
        run_id = args.run_id
        if not run_id:
            run_id = find_or_create_run(client, base_url, headers)

        print(f"[*] Target Run ID: {run_id}")
        print(f"[*] Simulated Steps: {args.steps} | Interval: {args.interval}s")
        print(f"[*] Open Web UI: http://localhost:5173/runs/{run_id}")
        print("-" * 70)
        print(
            f"{'Step':>6} | {'Loss':>8} | {'Accuracy':>10} | {'Val Loss':>9} | {'Val Acc':>9} | Status"
        )
        print("-" * 70)

        total_steps = args.steps
        for step in range(1, total_steps + 1):
            # Realistic loss decay curve: starting ~2.80 decaying towards ~0.35
            decay = math.exp(-step / (total_steps * 0.45))
            noise_loss = (random.random() - 0.5) * 0.04
            train_loss = max(0.12, 2.65 * decay + 0.28 + noise_loss)

            # Realistic accuracy growth curve: starting ~45% growing towards ~96%
            acc_growth = 1.0 - math.exp(-step / (total_steps * 0.38))
            noise_acc = (random.random() - 0.5) * 0.015
            train_acc = min(0.985, max(0.40, 0.45 + 0.51 * acc_growth + noise_acc))

            # Validation metrics computed periodically (or with slight lag)
            val_loss = None
            val_acc = None
            if step % 2 == 0 or step == total_steps:
                val_loss = round(train_loss * (1.04 + random.random() * 0.05), 4)
                val_acc = round(train_acc * (0.98 + random.random() * 0.015), 4)

            tokens_per_sec = int(3800 + random.randint(-150, 150))

            payload: dict[str, Any] = {
                "metrics": {
                    "loss": round(train_loss, 4),
                    "accuracy": round(train_acc, 4),
                    "tokens_per_sec": tokens_per_sec,
                    "current_step": step,
                    "total_steps": total_steps,
                },
                "step": step,
                "timestamp": int(time.time() * 1000),
            }
            if val_loss is not None:
                payload["metrics"]["val_loss"] = val_loss
            if val_acc is not None:
                payload["metrics"]["val_accuracy"] = val_acc

            try:
                res = client.post(
                    f"{base_url}/api/v1/runs/{run_id}/metrics",
                    json=payload,
                    headers=headers,
                    timeout=5.0,
                )
                if res.status_code == 200:
                    status_text = "STREAMED"
                else:
                    status_text = f"ERR {res.status_code}"
            except Exception as exc:
                status_text = f"NET_ERR ({exc})"

            val_loss_str = f"{val_loss:.4f}" if val_loss is not None else "—"
            val_acc_str = f"{(val_acc * 100):.1f}%" if val_acc is not None else "—"

            print(
                f"{step:>6} | {train_loss:>8.4f} | {(train_acc * 100):>9.1f}% | "
                f"{val_loss_str:>9} | {val_acc_str:>9} | {status_text}"
            )

            if step < total_steps:
                time.sleep(args.interval)

        # Mark Run as COMPLETED
        print("-" * 70)
        print("[*] Training completed. Finalizing run status to COMPLETED...")
        try:
            status_res = client.patch(
                f"{base_url}/api/v1/runs/{run_id}/status",
                json={"status": "COMPLETED"},
                headers=headers,
                timeout=5.0,
            )
            if status_res.status_code == 200:
                print("[+] Successfully finalized run status: COMPLETED")
            else:
                print(f"[!] Warning updating status: {status_res.status_code} {status_res.text}")
        except Exception as exc:
            print(f"[!] Network error finalizing status: {exc}")

        print("=" * 70)
        print("[✓] All telemetry streamed! View live dashboard at:")
        print(f"    http://localhost:5173/runs/{run_id}")
        print("=" * 70)


if __name__ == "__main__":
    main()
