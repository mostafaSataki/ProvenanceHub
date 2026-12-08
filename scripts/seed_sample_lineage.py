#!/usr/bin/env python3
"""
Seed Sample Model with Full End-to-End Lineage & Provenance Graph.

This script demonstrates how ProvenanceHub Platform establishes full traceability:
1. Datasets & Versioning (lakeFS commit + Checksum)
2. Training Run Tracking (MLflow run + GitLab commit + Hyperparameters)
3. Model & Artifact Registration (RustFS storage + SHA-256)
4. Quality Gate Evaluation (Automated benchmark metrics vs. thresholds)
5. Governance Review & Approval (Sign-off record)
6. Environment Promotion & Deployment (Production release)
"""

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE_URL = os.getenv("PLATFORM_API_URL", "http://localhost:8336/api/v1")
GITLAB_REPO_URL = os.getenv("GITLAB_REPO_URL", "http://localhost:8929/root/persian-ocr-training.git")
GITLAB_COMMIT_HASH = os.getenv("GITLAB_COMMIT_HASH", "edb29f57dcc0f000df77f088afa3f247359930e3")


def call_api(method: str, endpoint: str, body: dict = None, token: str = None) -> dict:
    url = f"{BASE_URL}{endpoint}"
    data = json.dumps(body).encode("utf-8") if body else None
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8")
        # Let caller handle 409 conflict
        if e.code == 409:
            raise e
        print(f"\n[ERROR {e.code}] {method} {endpoint}")
        try:
            print(json.dumps(json.loads(error_body), indent=2))
        except Exception:
            print(error_body)
        raise e


def get_or_create_dataset(token, project_id, name, description, format="parquet"):
    try:
        ds = call_api("POST", "/datasets", {
            "project_id": project_id,
            "name": name,
            "description": description,
            "format": format
        }, token=token)
        return ds
    except urllib.error.HTTPError as e:
        if e.code == 409:
            datasets = call_api("GET", f"/datasets?project_id={project_id}", token=token)
            for d in datasets.get("items", []):
                if d["name"] == name:
                    return d
        raise e


def get_or_create_dataset_version(token, dataset_id, payload):
    try:
        ver = call_api("POST", f"/datasets/{dataset_id}/versions", payload, token=token)
        return ver
    except urllib.error.HTTPError as e:
        if e.code == 409:
            vers = call_api("GET", f"/datasets/{dataset_id}/versions", token=token)
            items = vers.get("items", [])
            for v in items:
                if v.get("version_tag") in (payload.get("version_tag"), f"v{payload.get('version_tag')}") or v.get("checksum_sha256") == payload.get("checksum_sha256"):
                    return v
            if items:
                return items[0]
        raise e


def get_or_create_model(token, project_id, name, description, framework, architecture, param_count):
    try:
        m = call_api("POST", "/models", {
            "project_id": project_id,
            "name": name,
            "description": description,
            "framework": framework,
            "architecture": architecture,
            "parameter_count": param_count
        }, token=token)
        return m
    except urllib.error.HTTPError as e:
        if e.code == 409:
            models = call_api("GET", "/models", token=token)
            for m in models.get("items", []):
                if m["name"] == name:
                    return m
        raise e


def main():
    print("============================================================")
    print("  🚀 Seeding End-to-End Sovereign Lineage & Governance Flow ")
    print("============================================================")

    # 1. Authenticate as Admin
    print("\n[1/7] Authenticating with Platform API...")
    auth_resp = call_api("POST", "/auth/token", {
        "username": "admin",
        "password": "Password123!"
    })
    token = auth_resp["access_token"]
    print("  ✓ Authentication successful (JWT token acquired).")

    # 2. Retrieve Project & Default Experiment
    print("\n[2/7] Fetching Project and Experiment context...")
    projects = call_api("GET", "/projects", token=token)
    project_id = projects["items"][0]["id"]
    experiment_id = "a0000000-0000-0000-0000-000000000004"
    print(f"  ✓ Project: ProvenanceHub-Core ({project_id})")
    print(f"  ✓ Experiment: Default-Foundation-Experiment ({experiment_id})")

    # 2.5 Ensure RustFS sample artifacts exist for registered versions
    try:
        import boto3
        s3 = boto3.client(
            "s3",
            endpoint_url=os.environ.get("S3_ENDPOINT_URL", "http://localhost:9000"),
            aws_access_key_id=os.environ.get("S3_ACCESS_KEY_ID", "platform_user"),
            aws_secret_access_key=os.environ.get("S3_SECRET_ACCESS_KEY", "platform_secret_123"),
        )
        sample_bytes = b"ProvenanceHub Sample OCR Corpus weights & parquet stub"
        s3.put_object(Bucket="official-models", Key="OCRCorpus/smaple1", Body=sample_bytes)
        s3.put_object(Bucket="datasets", Key="persian-ocr-training-corpus/v1.0.0/train.parquet", Body=sample_bytes)
    except Exception:
        pass

    # 3. Register Training Dataset & Version (lakeFS provenance)
    print("\n[3/7] Registering upstream training dataset...")
    train_ds = get_or_create_dataset(
        token=token,
        project_id=project_id,
        name="persian-ocr-training-corpus",
        description="50,000 verified Persian documents dataset for OCR foundation training",
        format="parquet"
    )
    train_ds_id = train_ds["id"]

    train_ds_ver = get_or_create_dataset_version(token, train_ds_id, {
        "version_tag": "1.0.0",
        "storage_uri": "s3://official-models/OCRCorpus/smaple1",
        "checksum_sha256": "feac3dbb5383edaa830129d68e103c0e8804ce2176cc61d705aed1e840ef6b5f",
        "size_bytes": 1048576,
        "record_count": 50000,
        "lakefs_repo": "datasets-persian-ocr",
        "lakefs_branch": "main",
        "lakefs_commit_id": "c8f71290e4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9",
        "metadata": {
            "source": "Sovereign Documents Archive",
            "language": "fa",
            "cleaned": True
        }
    })
    train_ver_id = train_ds_ver["id"]
    print(f"  ✓ Dataset Version: persian-ocr-training-corpus:1.0.0 ({train_ver_id})")

    # 4. Create MLflow Training Run (Linked to GitLab & lakeFS dataset)
    print("\n[4/7] Registering training run with GitLab commit and hyperparameters...")
    unique_suffix = uuid.uuid4().hex[:6]
    run = call_api("POST", "/runs", {
        "experiment_id": experiment_id,
        "run_name": f"run-persian-ocr-finetuning-{unique_suffix}",
        "dataset_version_id": train_ver_id,
        "git_repo_url": GITLAB_REPO_URL,
        "git_commit_hash": GITLAB_COMMIT_HASH,
        "git_branch": "main",
        "hyperparameters": {
            "learning_rate": 0.0003,
            "batch_size": 32,
            "epochs": 20,
            "optimizer": "AdamW",
            "scheduler": "cosine"
        },
        "training_config": {
            "framework": "PyTorch",
            "precision": "fp16",
            "gpu_count": 4
        }
    }, token=token)
    run_id = run["id"]
    print(f"  ✓ Training Run: {run['run_name']} ({run_id})")
    print(f"    GitLab Repo:   {GITLAB_REPO_URL}")
    print(f"    GitLab Commit: {GITLAB_COMMIT_HASH}")

    # 5. Register Model & Version (Linked to Training Run & RustFS artifact)
    print("\n[5/7] Registering model and version artifact...")
    model = get_or_create_model(
        token=token,
        project_id=project_id,
        name="Persian-OCR-VisionEngine",
        description="State-of-the-art sovereign Persian OCR engine for document processing",
        framework="PyTorch",
        architecture="TrOCRForCausalLM",
        param_count=350000000
    )
    model_id = model["id"]

    # Check existing versions to pick next version tag
    existing_vers = call_api("GET", f"/models/{model_id}/versions", token=token)
    v_num = len(existing_vers.get("items", [])) + 1
    v_tag = f"1.{v_num}.0"

    model_ver = call_api("POST", f"/models/{model_id}/versions", {
        "version_tag": v_tag,
        "bucket": "official-models",
        "key": "OCRCorpus/smaple1",
        "training_run_id": run_id,
        "quantization": "INT8",
        "parameters_count": 350000000,
        "metadata": {
            "license": "Sovereign-Proprietary",
            "domain": "document-ocr"
        }
    }, token=token)
    model_ver_id = model_ver["id"]
    print(f"  ✓ Model: Persian-OCR-VisionEngine ({model_id})")
    print(f"  ✓ Model Version: v{v_tag} ({model_ver_id})")

    # 5.5 Transition state to TRAINED so it can enter Quality Gate
    print("\n[5.5] Transitioning model version state to TRAINED...")
    call_api("PATCH", f"/model-versions/{model_ver_id}/state", {
        "target_state": "TRAINED",
        "reason": "Training run completed and artifact weights verified."
    }, token=token)
    print("  ✓ State transitioned: DRAFT -> TRAINED")

    # 6. Benchmark Evaluation (Quality Gate)
    print("\n[6/7] Running Quality Gate Evaluation against gold benchmark dataset...")
    eval_ds = get_or_create_dataset(
        token=token,
        project_id=project_id,
        name="persian-ocr-gold-benchmark",
        description="Gold standard ground truth dataset for OCR character & word accuracy",
        format="parquet"
    )
    eval_ds_ver = get_or_create_dataset_version(token, eval_ds["id"], {
        "version_tag": "1.0.0",
        "storage_uri": "s3://official-models/OCRCorpus/smaple1",
        "checksum_sha256": "feac3dbb5383edaa830129d68e103c0e8804ce2176cc61d705aed1e840ef6b5f",
        "size_bytes": 1048576,
        "record_count": 2500,
        "lakefs_repo": "datasets-eval",
        "lakefs_branch": "main",
        "lakefs_commit_id": "e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8"
    })

    # Execute evaluation
    evaluation = call_api("POST", "/evaluations", {
        "model_version_id": model_ver_id,
        "eval_dataset_version_id": eval_ds_ver["id"],
        "eval_type": "OCR Accuracy & Latency Gate",
        "metrics": {
            "character_accuracy": 0.984,
            "word_accuracy": 0.961,
            "cer": 0.016,
            "wer": 0.039,
            "latency_ms": 26.5
        },
        "thresholds": {
            "character_accuracy": 0.95,
            "word_accuracy": 0.90
        }
    }, token=token)
    eval_id = evaluation["id"]
    eval_status = evaluation["status"]
    print(f"  ✓ Quality Gate: OCR Accuracy & Latency Gate -> {eval_status} ({eval_id})")
    print("  ✓ State automatically transitioned: TRAINED -> EVALUATED")

    # 7. Governance Approval & Promotion to Released
    print("\n[7/7] Requesting Governance Approval and Promoting Model...")
    approval_req = call_api("POST", "/approvals", {
        "model_version_id": model_ver_id,
        "notes": "Quality gate passed with 98.4% character accuracy. Requesting governance approval."
    }, token=token)
    approval_id = approval_req["id"]
    print("  ✓ State transitioned: EVALUATED -> PENDING_APPROVAL")

    approval_dec = call_api("POST", f"/approvals/{approval_id}/decide", {
        "decision": "APPROVED",
        "notes": "Verified OCR accuracy metrics and compliance requirements. Approved for production."
    }, token=token)
    print(f"  ✓ Governance Decision: {approval_dec['decision']} by Compliance Officer")
    print("  ✓ State transitioned: PENDING_APPROVAL -> APPROVED")

    promotion = call_api("POST", f"/model-versions/{model_ver_id}/promotions", {
        "to_stage": "RELEASED",
        "notes": "Promoted to RELEASED stage and ready for cluster deployment."
    }, token=token)
    print(f"  ✓ Promotion to RELEASED: Successfully promoted (Stage: {promotion['to_stage']})")

    print("\n============================================================")
    print("  🎉 End-to-End Lineage Setup Completed Successfully!")
    print("============================================================")
    print("  👉 Open in Web Console:")
    print(f"     http://localhost:3336/models/{model_id}")
    print("     (Click on the 'Interactive Lineage DAG' tab to view)")
    print("  🦊 GitLab Repository:")
    print(f"     {GITLAB_REPO_URL.replace('.git', '')}")
    print("============================================================\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Failed with exception: {e}")
        sys.exit(1)
