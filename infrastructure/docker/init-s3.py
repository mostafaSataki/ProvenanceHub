#!/usr/bin/env python3
"""Idempotent S3 / RustFS bootstrap script for ProvenanceHub.

Fulfills requirement D-04:
1. Loads explicit endpoint, region, secret references, and bucket names from environment.
2. Retries transient endpoint failures with bounded backoff; fails immediately on auth/config errors.
3. Idempotently creates declared buckets if absent; handles concurrent ownership gracefully.
4. Emits sanitized/redacted logs (no secret leakage).
5. Returns exit code 0 on full success, 1 on any failure.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError, EndpointConnectionError
from botocore.exceptions import ConnectionError as BotoConnectionError

DEFAULT_BUCKETS = [
    "platform-artifacts",
    "datasets",
    "official-models",
    "evaluations",
    "mlflow-artifacts",
]

STANDARD_POLICIES: dict[str, dict[str, Any]] = {
    "platform-api-policy": {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetBucketLocation",
                    "s3:ListBucket",
                ],
                "Resource": [
                    "arn:aws:s3:::platform-artifacts",
                    "arn:aws:s3:::evaluations",
                    "arn:aws:s3:::official-models",
                    "arn:aws:s3:::datasets",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                    "s3:PutObject",
                    "s3:DeleteObject",
                    "s3:AbortMultipartUpload",
                    "s3:ListMultipartUploadParts",
                ],
                "Resource": [
                    "arn:aws:s3:::platform-artifacts/*",
                    "arn:aws:s3:::evaluations/*",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                ],
                "Resource": [
                    "arn:aws:s3:::official-models/*",
                    "arn:aws:s3:::datasets/*",
                ],
            },
        ],
    },
    "publisher-policy": {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetBucketLocation",
                    "s3:ListBucket",
                ],
                "Resource": [
                    "arn:aws:s3:::official-models",
                    "arn:aws:s3:::platform-artifacts",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                ],
                "Resource": [
                    "arn:aws:s3:::platform-artifacts/*",
                    "arn:aws:s3:::official-models/*",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:PutObject",
                    "s3:AbortMultipartUpload",
                    "s3:ListMultipartUploadParts",
                ],
                "Resource": [
                    "arn:aws:s3:::official-models/*",
                ],
            },
        ],
    },
    "mlflow-policy": {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetBucketLocation",
                    "s3:ListBucket",
                ],
                "Resource": [
                    "arn:aws:s3:::mlflow-artifacts",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                    "s3:PutObject",
                    "s3:DeleteObject",
                    "s3:AbortMultipartUpload",
                    "s3:ListMultipartUploadParts",
                ],
                "Resource": [
                    "arn:aws:s3:::mlflow-artifacts/*",
                ],
            },
        ],
    },
    "lakefs-policy": {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetBucketLocation",
                    "s3:ListBucket",
                ],
                "Resource": [
                    "arn:aws:s3:::datasets",
                ],
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                    "s3:PutObject",
                    "s3:DeleteObject",
                    "s3:AbortMultipartUpload",
                    "s3:ListMultipartUploadParts",
                ],
                "Resource": [
                    "arn:aws:s3:::datasets/*",
                ],
            },
        ],
    },
    "backup-policy": {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:ListAllMyBuckets",
                    "s3:GetBucketLocation",
                    "s3:ListBucket",
                    "s3:GetObject",
                ],
                "Resource": [
                    "arn:aws:s3:::*",
                ],
            },
        ],
    },
}



def log(msg: str) -> None:
    """Print log message with timestamp."""
    print(f"[s3-init] {msg}", flush=True)


def log_error(msg: str) -> None:
    """Print error message to stderr with timestamp."""
    print(f"[s3-init ERROR] {msg}", file=sys.stderr, flush=True)


def get_config() -> dict[str, Any]:
    """Load configuration from environment variables with safe defaults."""
    endpoint_url = os.getenv("S3_ENDPOINT_URL", "http://rustfs:9000").strip()
    region = os.getenv("S3_REGION", "us-east-1").strip()
    access_key = os.getenv("S3_ACCESS_KEY_ID", "").strip()
    secret_key = os.getenv("S3_SECRET_ACCESS_KEY", "").strip()
    secure_str = os.getenv("S3_SECURE", "false").strip().lower()
    secure = secure_str in ("true", "1", "yes")
    cors_origins = [
        origin.strip()
        for origin in os.getenv("S3_CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]

    buckets_env = os.getenv("S3_BUCKETS", "").strip()
    if buckets_env:
        buckets = [b.strip() for b in buckets_env.split(",") if b.strip()]
    else:
        buckets = list(DEFAULT_BUCKETS)

    max_retries = int(os.getenv("S3_INIT_MAX_RETRIES", "15"))
    retry_interval = float(os.getenv("S3_INIT_RETRY_INTERVAL", "2.0"))
    iam_enabled_env = os.getenv("S3_INIT_IAM_ENABLED", "").strip().lower()

    if iam_enabled_env:
        iam_enabled = iam_enabled_env in ("true", "1", "yes")
    else:
        provider = os.getenv("S3_STORAGE_PROVIDER", "").strip().lower()
        iam_enabled = provider == "rustfs"


    return {
        "endpoint_url": endpoint_url,
        "region": region,
        "access_key": access_key,
        "secret_key": secret_key,
        "secure": secure,
        "cors_origins": cors_origins,
        "buckets": buckets,
        "max_retries": max_retries,
        "retry_interval": retry_interval,
        "iam_enabled": iam_enabled,
    }



def create_s3_client(cfg: dict[str, Any]) -> Any:
    """Create a configured boto3 S3 client."""
    return boto3.client(
        "s3",
        endpoint_url=cfg["endpoint_url"],
        aws_access_key_id=cfg["access_key"],
        aws_secret_access_key=cfg["secret_key"],
        region_name=cfg["region"],
        use_ssl=cfg["secure"],
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=5,
        ),
    )


def wait_for_endpoint(s3_client: Any, cfg: dict[str, Any]) -> None:
    """Wait for S3 endpoint to become available with bounded backoff.

    Fails immediately on authentication or permanent client errors.
    """
    endpoint = cfg["endpoint_url"]
    max_retries = cfg["max_retries"]
    interval = cfg["retry_interval"]

    log(f"Connecting to S3 endpoint at '{endpoint}' (max retries: {max_retries})...")

    for attempt in range(1, max_retries + 1):
        try:
            # list_buckets serves as connectivity probe
            s3_client.list_buckets()
            log(f"Endpoint '{endpoint}' is reachable and authenticated successfully.")
            return
        except (EndpointConnectionError, BotoConnectionError, OSError) as exc:
            if attempt == max_retries:
                log_error(f"Endpoint '{endpoint}' unreachable after {max_retries} attempts: {exc}")
                raise
            log(
                f"Attempt {attempt}/{max_retries}: Endpoint not ready yet. Retrying in {interval}s..."
            )
            time.sleep(interval)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            # Permanent auth/permission errors must fail immediately without retrying
            if code in ("InvalidAccessKeyId", "SignatureDoesNotMatch", "AccessDenied"):
                log_error(
                    f"Authentication failed on endpoint '{endpoint}' (Code: {code}). Non-retryable."
                )
                raise
            # Other 5xx errors may be transient during startup
            if attempt == max_retries:
                log_error(f"Permanent error from endpoint '{endpoint}': {exc}")
                raise
            log(
                f"Attempt {attempt}/{max_retries}: Client returned {code}. Retrying in {interval}s..."
            )
            time.sleep(interval)


def ensure_bucket(s3_client: Any, bucket: str, region: str) -> None:
    """Ensure a single bucket exists idempotently."""
    try:
        s3_client.head_bucket(Bucket=bucket)
        log(f"Bucket '{bucket}' already exists.")
        return
    except ClientError as exc:
        error_code = str(exc.response.get("Error", {}).get("Code", ""))
        if error_code in ("404", "NoSuchBucket"):
            # Verified absence: create it
            pass
        elif error_code in ("403", "Forbidden", "AccessDenied"):
            log_error(
                f"Bucket '{bucket}' exists but is inaccessible (incompatible ownership/permissions)."
            )
            raise
        else:
            log_error(f"Unexpected error checking bucket '{bucket}': {exc}")
            raise

    # Create bucket
    log(f"Creating bucket '{bucket}' (region: {region})...")
    create_args: dict[str, Any] = {"Bucket": bucket}
    if region and region != "us-east-1":
        create_args["CreateBucketConfiguration"] = {"LocationConstraint": region}

    try:
        s3_client.create_bucket(**create_args)
        log(f"Bucket '{bucket}' created successfully.")
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            log(f"Bucket '{bucket}' already exists or created concurrently.")
        else:
            log_error(f"Failed to create bucket '{bucket}': {exc}")
            raise

    # Verify bucket is accessible after creation
    try:
        s3_client.head_bucket(Bucket=bucket)
    except Exception as exc:
        log_error(f"Verification failed after creating bucket '{bucket}': {exc}")
        raise


def ensure_cors(s3_client: Any, bucket: str, origins: list[str]) -> None:
    """Configure browser methods only when no CORS exists; reject incompatible existing rules."""
    if not origins:
        return
    desired = {
        "AllowedOrigins": origins,
        "AllowedMethods": ["GET", "PUT", "HEAD"],
        "AllowedHeaders": ["*"],
        "MaxAgeSeconds": 300,
    }
    try:
        existing = s3_client.get_bucket_cors(Bucket=bucket).get("CORSRules", [])
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code not in ("NoSuchCORSConfiguration", "NoSuchCORS"):
            raise
        s3_client.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": [desired]})
        existing = s3_client.get_bucket_cors(Bucket=bucket).get("CORSRules", [])
    if not any(
        set(rule.get("AllowedOrigins", [])) == set(origins)
        and {"GET", "PUT", "HEAD"}.issubset(set(rule.get("AllowedMethods", [])))
        and "*" in rule.get("AllowedHeaders", [])
        for rule in existing
    ):
        raise ValueError(f"Bucket '{bucket}' has incompatible CORS rules")


def ensure_iam_users_and_policies(cfg: dict[str, Any]) -> None:
    """Provision IAM policies and users using mc client if enabled and binary is present."""
    if not cfg.get("iam_enabled", False):
        log("IAM provisioning is disabled (iam_enabled=False). Skipping.")
        return

    mc_bin = shutil.which("mc")
    if not mc_bin:
        raise RuntimeError("mc command not found in PATH; required for IAM bootstrap")

    endpoint = cfg["endpoint_url"]
    root_access = cfg["access_key"]
    root_secret = cfg["secret_key"]

    # Validate role credentials upfront without hardcoded fallback credentials
    required_roles = [
        ("PLATFORM_S3_ACCESS_KEY_ID", "PLATFORM_S3_SECRET_ACCESS_KEY", "platform-api-policy"),
        ("PUBLISHER_S3_ACCESS_KEY_ID", "PUBLISHER_S3_SECRET_ACCESS_KEY", "publisher-policy"),
        ("MLFLOW_S3_ACCESS_KEY_ID", "MLFLOW_S3_SECRET_ACCESS_KEY", "mlflow-policy"),
        ("LAKEFS_S3_ACCESS_KEY_ID", "LAKEFS_S3_SECRET_ACCESS_KEY", "lakefs-policy"),
        ("BACKUP_S3_ACCESS_KEY_ID", "BACKUP_S3_SECRET_ACCESS_KEY", "backup-policy"),
    ]

    users_to_provision = []
    seen_access_keys = {root_access}

    for acc_env, sec_env, policy in required_roles:
        username = os.getenv(acc_env, "").strip()
        secret = os.getenv(sec_env, "").strip()
        if not username or not secret:
            raise RuntimeError(
                f"Missing required IAM credentials for role '{policy}': environment variables '{acc_env}' and '{sec_env}' "
                "must be explicitly provided. Hardcoded fallback credentials are strictly forbidden."
            )
        if username in seen_access_keys:
            raise RuntimeError(
                f"Identity separation violation: access key '{username}' for role '{policy}' conflicts with root or another service identity! "
                "All identities must be strictly distinct."
            )
        seen_access_keys.add(username)
        users_to_provision.append((username, secret, policy))

    alias_name = "bootstrap-target"
    alias_proc = subprocess.run(
        [mc_bin, "alias", "set", alias_name, endpoint, root_access, root_secret],
        capture_output=True,
        text=True,
    )
    if alias_proc.returncode != 0:
        raise RuntimeError(f"Failed to set mc alias '{alias_name}': {alias_proc.stderr.strip()}")

    # Provision standard policies with content comparison and verification
    def normalize_doc(doc: Any) -> str:
        return json.dumps(doc, sort_keys=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        for policy_name, policy_doc in STANDARD_POLICIES.items():
            policy_file = os.path.join(tmpdir, f"{policy_name}.json")
            with open(policy_file, "w", encoding="utf-8") as pf:
                json.dump(policy_doc, pf)

            # Query existing policy info
            info_proc = subprocess.run(
                [mc_bin, "--disable-pager", "--json", "admin", "policy", "info", alias_name, policy_name],
                capture_output=True,
                text=True,
            )
            existing_doc: dict[str, Any] | None = None
            if info_proc.returncode == 0 and info_proc.stdout.strip():
                try:
                    data = json.loads(info_proc.stdout.strip())
                    existing_doc = (
                        data.get("policyInfo", {}).get("Policy", {}).get("policy")
                        or data.get("Policy", {}).get("policy")
                        or data.get("policy")
                    )
                except Exception as e:
                    log(f"Warning: could not parse policy info for '{policy_name}': {e}")

            if existing_doc and normalize_doc(existing_doc) == normalize_doc(policy_doc):
                log(f"IAM Policy '{policy_name}' already exists and matches desired specification.")
            else:
                p_res = subprocess.run(
                    [mc_bin, "--disable-pager", "admin", "policy", "create", alias_name, policy_name, policy_file],
                    capture_output=True,
                    text=True,
                )
                if p_res.returncode != 0:
                    # If backend refused update with already exists, remove and recreate
                    if "already exists" in p_res.stderr.lower() or "already exists" in p_res.stdout.lower():
                        subprocess.run(
                            [mc_bin, "--disable-pager", "admin", "policy", "remove", alias_name, policy_name],
                            capture_output=True,
                            text=True,
                        )
                        p_res = subprocess.run(
                            [mc_bin, "--disable-pager", "admin", "policy", "create", alias_name, policy_name, policy_file],
                            capture_output=True,
                            text=True,
                        )
                if p_res.returncode != 0:
                    err_msg = p_res.stderr.strip() or p_res.stdout.strip()
                    raise RuntimeError(f"Failed to create/update IAM policy '{policy_name}': {err_msg}")

                # Verify updated live policy
                check_proc = subprocess.run(
                    [mc_bin, "--disable-pager", "--json", "admin", "policy", "info", alias_name, policy_name],
                    capture_output=True,
                    text=True,
                )
                if check_proc.returncode != 0:
                    raise RuntimeError(f"Failed to verify updated policy '{policy_name}': {check_proc.stderr.strip()}")
                try:
                    check_data = json.loads(check_proc.stdout.strip()) if check_proc.stdout.strip() else {}
                except Exception:
                    check_data = {}
                live_doc = (
                    check_data.get("policyInfo", {}).get("Policy", {}).get("policy")
                    or check_data.get("Policy", {}).get("policy")
                    or check_data.get("policy")
                )
                if not live_doc or normalize_doc(live_doc) != normalize_doc(policy_doc):
                    raise RuntimeError(
                        f"Live IAM policy '{policy_name}' verification failed: live document missing, invalid, or does not match desired policy!"
                    )

                log(f"IAM Policy '{policy_name}' updated and verified successfully.")

    for username, secret, policy in users_to_provision:
        if not username or not secret:
            continue
        u_res = subprocess.run(
            [mc_bin, "admin", "user", "add", alias_name, username, secret],
            capture_output=True,
            text=True,
        )
        if u_res.returncode != 0:
            err_msg = u_res.stderr.strip() or u_res.stdout.strip()
            raise RuntimeError(f"Failed to create/update IAM user '{username}': {err_msg}")
        log(f"IAM user '{username}' configured successfully.")

        att_res = subprocess.run(
            [mc_bin, "admin", "policy", "attach", alias_name, policy, "--user", username],
            capture_output=True,
            text=True,
        )
        if att_res.returncode != 0:
            err_msg = att_res.stderr.strip() or att_res.stdout.strip()
            raise RuntimeError(f"Failed to attach IAM policy '{policy}' to user '{username}': {err_msg}")
        log(f"IAM policy '{policy}' attached to user '{username}'.")


def run_init() -> int:
    """Main execution entrypoint. Returns 0 on success, 1 on failure."""
    cfg = get_config()

    # 1. Validate mandatory credentials
    if not cfg["access_key"] or not cfg["secret_key"]:
        log_error("S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be provided.")
        return 1

    log(f"Starting S3 bootstrap (Region: {cfg['region']}, Buckets: {len(cfg['buckets'])})...")

    # 2. Build S3 client
    try:
        s3_client = create_s3_client(cfg)
    except Exception as exc:
        log_error(f"Failed to initialize S3 client: {exc}")
        return 1

    # 3. Wait for endpoint with bounded backoff
    try:
        wait_for_endpoint(s3_client, cfg)
    except Exception:
        log_error("Storage endpoint readiness check failed.")
        return 1

    # 4. Idempotently ensure each bucket
    failures = []
    for bucket in cfg["buckets"]:
        try:
            ensure_bucket(s3_client, bucket, cfg["region"])
            ensure_cors(s3_client, bucket, cfg["cors_origins"])
        except Exception as exc:
            failures.append((bucket, str(exc)))

    if failures:
        log_error(f"Bootstrap failed for {len(failures)}/{len(cfg['buckets'])} buckets:")
        for b, err in failures:
            log_error(f"  - {b}: {err}")
        return 1

    # 5. Provision IAM policies and users if applicable (fatal on failure)
    if cfg.get("iam_enabled", True):
        try:
            ensure_iam_users_and_policies(cfg)
        except Exception as exc:
            log_error(f"IAM provisioning failed: {exc}")
            return 1

    log("All standard S3 buckets and IAM policies initialized and verified successfully.")
    return 0



if __name__ == "__main__":
    sys.exit(run_init())

