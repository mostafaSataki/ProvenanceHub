#!/usr/bin/env python3
"""Script to verify GitLab connectivity and provision sample Persian OCR repository."""

import json
import os
import sys
import time

import requests

GITLAB_URL = os.getenv("GITLAB_ENDPOINT_URL", "http://localhost:8929")
GITLAB_API = f"{GITLAB_URL}/api/v4"
PRIVATE_TOKEN = os.getenv("GITLAB_API_TOKEN", "")
GITLAB_ROOT_PASSWORD = os.getenv("GITLAB_ROOT_PASSWORD", "")
REPO_NAME = "persian-ocr-training"

SAMPLE_TRAIN_PY = '''"""
persian-ocr-training / train.py
Sample training script for Persian OCR / TrOCR vision models
Integrated with ProvenanceHub MLflow & LakeFS
"""
import os
import argparse
import mlflow

def main():
    parser = argparse.ArgumentParser(description="Persian OCR Training")
    parser.add_argument("--epochs", type=int, default=10, help="Number of epochs")
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size")
    parser.add_argument("--learning-rate", type=float, default=5e-5, help="Learning rate")
    args = parser.parse_args()

    print("🚀 Starting Persian OCR Training Pipeline...")
    print(f"Git Commit: {os.getenv('GIT_COMMIT', 'HEAD')}")
    print(f"Dataset Branch: {os.getenv('LAKEFS_BRANCH', 'main')}")
    
    # MLflow Tracking integration
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("Persian-TrOCR-Production")
    
    with mlflow.start_run(run_name="trocr-stage1-run"):
        mlflow.log_params({
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "learning_rate": args.learning_rate,
            "architecture": "microsoft/trocr-base-stage1",
            "git_commit": os.getenv("GIT_COMMIT", "HEAD"),
        })
        
        # Simulated metrics
        for epoch in range(1, args.epochs + 1):
            loss = 0.85 / (epoch ** 0.5)
            cer = 0.18 / (epoch ** 0.4)
            accuracy = 0.82 + (0.015 * epoch)
            mlflow.log_metrics({"train_loss": loss, "char_error_rate": cer, "accuracy": accuracy}, step=epoch)
            print(f"Epoch {epoch}/{args.epochs} - Loss: {loss:.4f} - CER: {cer:.4f} - Acc: {accuracy:.4f}")

    print("✅ Training completed successfully. Model artifacts logged.")

if __name__ == "__main__":
    main()
'''

SAMPLE_README_MD = '''# Persian OCR Model Training Pipeline

This repository contains training and fine-tuning scripts for Persian OCR models based on the TrOCR architecture.

## Integration with ProvenanceHub Platform:
- **MLflow Tracking**: Log hyperparameters, metrics, and trained model weights.
- **lakeFS**: Version control for document images and text dataset artifacts.
- **GitLab CI/CD**: Automated testing, quality gates, and training pipelines.

### Local Execution:
```bash
python3 train.py --epochs 10 --batch-size 32 --learning-rate 5e-5
```
'''


def wait_for_gitlab(timeout_seconds=60):
    """Ensure GitLab API is responsive."""
    print(f"⏳ Verifying GitLab connectivity at {GITLAB_URL}...")
    start = time.time()
    while time.time() - start < timeout_seconds:
        try:
            res = requests.get(f"{GITLAB_API}/user", headers={"PRIVATE-TOKEN": PRIVATE_TOKEN}, timeout=4)
            if res.status_code == 200:
                user = res.json()
                print(f"✓ GitLab API accessible as user: {user.get('username')} ({user.get('name')})")
                return True
        except Exception:
            pass
        time.sleep(2)
    print("❌ Failed to reach GitLab API.")
    return False


def get_or_create_project():
    """Find or create the persian-ocr-training project."""
    headers = {"PRIVATE-TOKEN": PRIVATE_TOKEN}

    # Check if project exists
    res = requests.get(f"{GITLAB_API}/projects?search={REPO_NAME}", headers=headers)
    if res.status_code == 200:
        for p in res.json():
            if p.get("path") == REPO_NAME:
                print(f"✓ Found existing project: {p.get('web_url')}")
                return p

    # Create new project
    print(f"📦 Creating project '{REPO_NAME}' on GitLab...")
    payload = {
        "name": REPO_NAME,
        "path": REPO_NAME,
        "visibility": "public",
        "initialize_with_readme": True,
        "default_branch": "main",
        "description": "Persian OCR and TrOCR vision model training scripts integrated with ProvenanceHub",
    }
    create_res = requests.post(f"{GITLAB_API}/projects", headers=headers, json=payload)
    if create_res.status_code in (200, 201):
        p = create_res.json()
        print(f"✓ Created project: {p.get('web_url')}")
        return p
    else:
        print(f"❌ Failed to create project: {create_res.status_code} {create_res.text}")
        sys.exit(1)


def commit_sample_files(project_id):
    """Commit train.py and update README.md via GitLab Commits API."""
    headers = {"PRIVATE-TOKEN": PRIVATE_TOKEN}

    # Check if train.py exists
    file_res = requests.get(f"{GITLAB_API}/projects/{project_id}/repository/files/train.py?ref=main", headers=headers)

    actions = []
    if file_res.status_code == 404:
        actions.append({
            "action": "create",
            "file_path": "train.py",
            "content": SAMPLE_TRAIN_PY,
        })
    else:
        actions.append({
            "action": "update",
            "file_path": "train.py",
            "content": SAMPLE_TRAIN_PY,
        })

    # Update README
    actions.append({
        "action": "update",
        "file_path": "README.md",
        "content": SAMPLE_README_MD,
    })

    commit_payload = {
        "branch": "main",
        "commit_message": "feat: add Persian TrOCR training pipeline script and ProvenanceHub integration docs",
        "actions": actions,
    }

    commit_res = requests.post(f"{GITLAB_API}/projects/{project_id}/repository/commits", headers=headers, json=commit_payload)
    if commit_res.status_code in (200, 201):
        commit_info = commit_res.json()
        print(f"✓ Committed sample files! Commit SHA: {commit_info.get('id')}")
        return commit_info.get("id")
    else:
        # If nothing changed, fetch latest commit on main
        print(f"Notice: {commit_res.text}")
        branch_res = requests.get(f"{GITLAB_API}/projects/{project_id}/repository/branches/main", headers=headers)
        if branch_res.status_code == 200:
            commit_id = branch_res.json().get("commit", {}).get("id")
            print(f"✓ Latest commit on main: {commit_id}")
            return commit_id
        return None


def main():
    if not PRIVATE_TOKEN:
        print("Error: GITLAB_API_TOKEN environment variable must be set.", file=sys.stderr)
        sys.exit(1)
    if not wait_for_gitlab():
        sys.exit(1)

    project = get_or_create_project()
    project_id = project["id"]
    commit_sha = commit_sample_files(project_id)

    print("\n" + "=" * 65)
    print("GitLab CE Setup & Integration Summary:")
    print("=" * 65)
    print(f"  Web Interface URL:  {GITLAB_URL}")
    print("  Root Username:      root")
    print(f"  Project Web URL:    {project.get('web_url')}")
    print(f"  Project Clone URL:  {project.get('http_url_to_repo')}")
    print(f"  Project Commit SHA: {commit_sha}")
    print("=" * 65)

    # Save summary to a gitignored local json file for tests and integrations
    summary = {
        "gitlab_url": GITLAB_URL,
        "repo_url": project.get("web_url"),
        "clone_url": project.get("http_url_to_repo"),
        "commit_sha": commit_sha,
        "username": "root",
    }
    with open("scripts/gitlab_info.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print("Wrote scripts/gitlab_info.json successfully.")


if __name__ == "__main__":
    main()
