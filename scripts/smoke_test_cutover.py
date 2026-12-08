#!/usr/bin/env python3
"""Smoke test suite post RF-100 cutover to verify RustFS, Platform API, MLflow, and lakeFS."""

import base64
import json
import logging
import urllib.request

import boto3
from botocore.config import Config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("smoke_test")

def main():
    logger.info("=== Running Post-Cutover Live Smoke Test Suite ===")

    # 1. RustFS Direct S3 Object Access
    logger.info("Test 1: Connecting to RustFS via S3 API...")
    s3 = boto3.client(
        "s3",
        endpoint_url="http://localhost:9000",
        aws_access_key_id="platform_user",
        aws_secret_access_key="platform_secret_123",
        region_name="us-east-1",
        config=Config(signature_version="s3v4")
    )
    buckets = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
    logger.info("RustFS buckets accessible to platform_user: %s", buckets)
    assert len(buckets) >= 4, f"Expected at least 4 buckets, got {len(buckets)}"

    obj = s3.get_object(Bucket="official-models", Key="demo-persian-ocr/v1.0.0/model-placeholder.json")
    content = obj["Body"].read().decode("utf-8")
    logger.info("Downloaded official model payload (%d chars): %s...", len(content), content[:50])
    assert "demo" in content.lower(), "Model content payload mismatch"

    # 2. Platform API Health
    logger.info("Test 2: Probing Platform API healthz...")
    with urllib.request.urlopen("http://localhost:8336/healthz") as resp:
        body = resp.read().decode().strip()
        logger.info("Platform API healthz response: HTTP %d %s", resp.status, body)
        assert resp.status == 200, f"Platform API healthz returned {resp.status}"

    # 3. MLflow Tracking Service
    logger.info("Test 3: Probing MLflow Tracking Service...")
    with urllib.request.urlopen("http://localhost:5000/health") as resp:
        health_body = resp.read().decode().strip()
        logger.info("MLflow health response: HTTP %d %s", resp.status, health_body)
        assert resp.status == 200, f"MLflow health returned {resp.status}"

    req_mlflow = urllib.request.Request(
        "http://localhost:5000/api/2.0/mlflow/experiments/search",
        data=b'{"max_results": 10}',
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req_mlflow) as resp:
        exp_data = json.loads(resp.read().decode())
        exps = [e["name"] for e in exp_data.get("experiments", [])]
        logger.info("MLflow experiments search: HTTP %d, found experiments: %s", resp.status, exps)
        assert resp.status == 200, f"MLflow search returned {resp.status}"

    # 4. lakeFS Repositories Service
    logger.info("Test 4: Probing lakeFS Service...")
    req = urllib.request.Request("http://localhost:8005/api/v1/repositories")
    auth_str = base64.b64encode(b"lakefs_access_key:lakefs_secret_key").decode("ascii")
    req.add_header("Authorization", f"Basic {auth_str}")
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode())
        repos = [r["id"] for r in data.get("results", [])]
        logger.info("lakeFS repositories list: HTTP %d, found %d repos: %s", resp.status, len(repos), repos)
        assert resp.status == 200, f"lakeFS returned {resp.status}"

    logger.info("=== ALL SMOKE TESTS PASSED 100% ===")

if __name__ == "__main__":
    main()
