#!/usr/bin/env python3
"""Inventory all objects in official-models across active object stores.

This script produces a durable manifest of historical release checkpoints to ensure:
1. No historical model objects are lost or corrupted during architectural changes.
2. Valid s3://official-models/... URIs remain stable and backwards-compatible.
3. Cryptographic SHA-256 checksums and exact byte sizes are computed by streaming
   real payload bytes, rejecting any silent read failures.
4. Separate source and target tracking with no fallback credentials.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
from botocore.client import Config


def get_s3_client(endpoint_url: str, access_key: str, secret_key: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, connect_timeout=5, read_timeout=30),
    )


def compute_streaming_sha256_and_size(s3_client: Any, bucket: str, key: str) -> tuple[str, int]:
    """Stream object bytes to compute cryptographic SHA-256 and confirm byte length.
    
    Fails fatally on any read failure to ensure integrity gate strictly protects data.
    """
    hasher = hashlib.sha256()
    total_bytes = 0
    resp = s3_client.get_object(Bucket=bucket, Key=key)
    body = resp["Body"]
    try:
        while chunk := body.read(65536):
            hasher.update(chunk)
            total_bytes += len(chunk)
    finally:
        body.close()
    return hasher.hexdigest(), total_bytes


def inventory_bucket(s3_client: Any, bucket_name: str, endpoint_label: str) -> dict[str, dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    paginator = s3_client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket_name):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            size = obj["Size"]
            etag = obj.get("ETag", "").strip('"')
            last_modified = obj.get("LastModified")
            last_mod_str = (
                last_modified.isoformat()
                if isinstance(last_modified, datetime)
                else str(last_modified)
            )

            # Compute true cryptographic SHA-256 via streaming (gate fails on read error)
            sha256_hex, streamed_size = compute_streaming_sha256_and_size(s3_client, bucket_name, key)
            if streamed_size != size:
                raise RuntimeError(
                    f"Integrity gate violation on {endpoint_label}: size mismatch for '{key}': listed {size} vs streamed {streamed_size}"
                )

            items[key] = {
                "bucket": bucket_name,
                "key": key,
                "storage_uri": f"s3://{bucket_name}/{key}",
                "size_bytes": size,
                "etag": etag,
                "sha256": sha256_hex,
                "last_modified": last_mod_str,
                "endpoint_label": endpoint_label,
            }
    return items


def _resolve_secret(env_var: str, file_path: str | None = None) -> str | None:
    if file_path:
        p = Path(file_path)
        if p.is_file():
            return p.read_text(encoding="utf-8").strip()
        raise FileNotFoundError(f"Secret file not found: {file_path}")
    val = os.getenv(env_var)
    if val:
        return val.strip()
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inventory official-models bucket with true streaming SHA-256 (secrets via env or secret files only)"
    )
    parser.add_argument(
        "--manifest-path",
        default="docs/specs/rustfs-migration/inventory_official_models.json",
    )
    parser.add_argument("--source-endpoint", default=os.getenv("SOURCE_S3_ENDPOINT"))
    parser.add_argument("--source-access-key", default=os.getenv("SOURCE_S3_ACCESS_KEY"))
    parser.add_argument("--source-access-key-file", default=None, help="Path to file containing source access key")
    parser.add_argument("--source-secret-file", default=None, help="Path to file containing source secret key (or set SOURCE_S3_SECRET_KEY)")
    parser.add_argument("--target-endpoint", default=os.getenv("TARGET_S3_ENDPOINT"))
    parser.add_argument("--target-access-key", default=os.getenv("TARGET_S3_ACCESS_KEY"))
    parser.add_argument("--target-access-key-file", default=None, help="Path to file containing target access key")
    parser.add_argument("--target-secret-file", default=None, help="Path to file containing target secret key (or set TARGET_S3_SECRET_KEY)")
    args = parser.parse_args()

    source_endpoint = args.source_endpoint
    source_access_key = _resolve_secret("SOURCE_S3_ACCESS_KEY", args.source_access_key_file) or args.source_access_key
    source_secret_key = _resolve_secret("SOURCE_S3_SECRET_KEY", args.source_secret_file)

    # Require explicit credentials without fallback defaults
    if not (source_endpoint and source_access_key and source_secret_key):
        print(
            "Error: Source S3 credentials are required (set SOURCE_S3_ENDPOINT, SOURCE_S3_ACCESS_KEY, SOURCE_S3_SECRET_KEY, "
            "or use --source-secret-file). Secret keys must NOT be passed as CLI arguments.",
            file=sys.stderr,
        )
        return 1

    target_endpoint = args.target_endpoint
    target_access_key = _resolve_secret("TARGET_S3_ACCESS_KEY", args.target_access_key_file) or args.target_access_key
    target_secret_key = _resolve_secret("TARGET_S3_SECRET_KEY", args.target_secret_file)

    manifest_path = Path(args.manifest_path)
    print(f"Starting inventory of 'official-models' into {manifest_path}...")

    manifest: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "bucket": "official-models",
        "source_inventory": {
            "endpoint": source_endpoint,
            "objects": {},
        },
        "target_inventory": {
            "endpoint": target_endpoint,
            "objects": {},
        },
        "objects": {},
    }

    # 1. Inventory Source
    try:
        source_client = get_s3_client(source_endpoint, source_access_key, source_secret_key)
        source_items = inventory_bucket(source_client, "official-models", "source")
        manifest["source_inventory"]["objects"] = source_items
        manifest["objects"].update(source_items)
        print(f"Inventoried {len(source_items)} objects from source.")
    except Exception as exc:
        print(f"Integrity gate error during source inventory: {exc}", file=sys.stderr)
        return 1

    # 2. Inventory Target if configured
    if target_endpoint and target_access_key and target_secret_key:
        try:
            target_client = get_s3_client(target_endpoint, target_access_key, target_secret_key)
            target_items = inventory_bucket(target_client, "official-models", "target")
            manifest["target_inventory"]["objects"] = target_items
            print(f"Inventoried {len(target_items)} objects from target.")
        except Exception as exc:
            print(f"Integrity gate error during target inventory: {exc}", file=sys.stderr)
            return 1

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Successfully wrote verified inventory manifest to {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
