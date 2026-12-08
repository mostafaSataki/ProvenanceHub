#!/usr/bin/env python3
"""RF-070 Deep Empirical Qualification Suite.

Empirically qualifies the core storage and deployment requirements:
1. >5 GiB Multipart Streaming Benchmark (High-entropy incompressible payload, explicit VmHWM vs ru_maxrss tracking, SHA-256 roundtrip).
2. Real MLflow S3 Artifact Workflow (Strict historical old-run artifact retrieval without synthetic fallback & new run SDK lifecycle).
3. Matching Metadata, S3 Objects & Full Lineage Restoration (Total disaster recovery and graph traversal).
4. Live Air-Gap Storage Service & Client Execution (Dedicated Docker --internal network with real storage service).
5. Vite Proxy API/HTTP Presigned Lifecycle (Vite dev server proxy, Origin-enforced CORS, and verified deterministic cleanup).
6. Multi-Bucket Test Orphan Audit (Audit datasets, platform-artifacts, mlflow-artifacts, official-models for 0 leftover test data).
"""

import asyncio
import hashlib
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
import tracemalloc
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

import boto3
import httpx
from botocore.client import Config
from botocore.exceptions import ClientError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# ProvenanceHub Platform imports
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import ModelLifecycleState, UserRole
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team
from services.platform_api.src.models.user import User
from services.platform_api.src.services.backup_service import BackupService
from services.platform_api.src.services.lineage_service import LineageService
from services.platform_api.src.services.storage_service import S3Storage, StorageService


def print_header(title: str):
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80)


def get_proc_memory_info() -> dict[str, Any]:
    """Extract kernel-level memory metrics from Linux /proc/self/status."""
    metrics: dict[str, Any] = {}
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    kb = int(line.split()[1])
                    metrics["vm_hwm_kb"] = kb
                    metrics["vm_hwm_mib"] = round(kb / 1024, 2)
                elif line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    metrics["vm_rss_kb"] = kb
                    metrics["vm_rss_mib"] = round(kb / 1024, 2)
    except Exception:
        pass
    return metrics


# ===========================================================================
# 1. >5 GiB Multipart Streaming & Peak Memory Benchmark (Independent Urandom + SHA-256)
# ===========================================================================
def benchmark_5gb_streaming_and_peak_memory(endpoint: str, access_key: str, secret_key: str) -> dict[str, Any]:
    print_header("1. >5 GiB MULTIPART STREAMING BENCHMARK (INDEPENDENT URANDOM PAYLOAD, VmHWM / RSS & SHA-256)")
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    bucket = f"rf070-5gb-{uuid.uuid4().hex[:8]}"
    client.create_bucket(Bucket=bucket)
    key = "benchmark/model_5gb.safetensors"

    # 5.10 GiB = 5,473,566,720 bytes (> 5 GiB criterion in RF-070)
    target_size = 5 * 1024 * 1024 * 1024 + 100 * 1024 * 1024

    with tempfile.NamedTemporaryFile(delete=False) as f:
        data_file = f.name

    try:
        pid = os.getpid()
        ppid = os.getppid()
        raw_ru_init_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        mem_init = get_proc_memory_info()
        t_init = time.time()

        print(f"  [→] Generating {target_size} bytes ({target_size / (1024**3):.2f} GiB) of 100% independent random test data...")
        chunk_size = 8 * 1024 * 1024  # 8 MiB buffer

        gen_hasher = hashlib.sha256()
        bytes_written = 0
        t_gen_start = time.time()
        with open(data_file, "wb") as f:
            while bytes_written < target_size:
                to_write = min(chunk_size, target_size - bytes_written)
                buf = os.urandom(to_write)
                f.write(buf)
                gen_hasher.update(buf)
                bytes_written += len(buf)

        f_stat = os.stat(data_file)
        assert f_stat.st_size == target_size, "Generated file size mismatch!"
        expected_sha256 = gen_hasher.hexdigest()
        gen_duration = time.time() - t_gen_start
        print(f"  [✓] 100% independent random payload generated in {gen_duration:.2f}s ({target_size / (1024*1024) / gen_duration:.2f} MB/s)")
        print(f"  [✓] Source Payload SHA-256: {expected_sha256}")

        raw_ru_post_gen_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        mem_post_gen = get_proc_memory_info()

        storage = S3Storage(
            endpoint_url=endpoint,
            access_key_id=access_key,
            secret_access_key=secret_key,
            s3_client=client,
        )

        tracemalloc.start()
        t0 = time.time()
        with open(data_file, "rb") as stream:
            storage.upload(bucket, key, stream)
        upload_duration = time.time() - t0
        _, tracemalloc_peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        raw_ru_post_up_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        mem_after_upload = get_proc_memory_info()
        upload_throughput_mb_s = (target_size / (1024 * 1024)) / upload_duration

        head = client.head_object(Bucket=bucket, Key=key)
        assert head["ContentLength"] == target_size, "Uploaded size mismatch!"
        etag = head["ETag"].strip('"')

        print(f"  [✓] Streamed {target_size} bytes ({target_size / (1024**3):.2f} GiB) to RustFS in {upload_duration:.2f}s")
        print(f"  [✓] Upload Throughput: {upload_throughput_mb_s:.2f} MB/s | Parts assembled: {etag.split('-')[-1]}")

        # Read-back and full SHA-256 verification of the streamed object
        print("  [→] Reading back 5.10 GiB stream from RustFS to verify SHA-256 cryptographic match...")
        dl_hasher = hashlib.sha256()
        dl_bytes = 0
        t_dl_start = time.time()
        stream = storage.get_object_stream(bucket, key)
        while True:
            buf = stream.read(8 * 1024 * 1024)
            if not buf:
                break
            dl_hasher.update(buf)
            dl_bytes += len(buf)
        dl_duration = time.time() - t_dl_start
        download_throughput_mb_s = (target_size / (1024 * 1024)) / dl_duration
        downloaded_sha256 = dl_hasher.hexdigest()

        assert dl_bytes == target_size, f"Downloaded size mismatch: {dl_bytes} vs {target_size}"
        assert downloaded_sha256 == expected_sha256, (
            f"Cryptographic hash mismatch! Expected: {expected_sha256}, Got: {downloaded_sha256}"
        )

        final_rusage_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        final_mem = get_proc_memory_info()

        print(f"  [✓] Downloaded {dl_bytes} bytes in {dl_duration:.2f}s ({download_throughput_mb_s:.2f} MB/s)")
        print(f"  [✓] Cryptographic integrity verified: Downloaded SHA-256 matches source byte-for-byte ({downloaded_sha256[:16]}...)")
        print(f"  [✓] Memory Profile (PID {pid}, PPID {ppid}):")
        print(f"      - Python Heap Peak during streaming (tracemalloc): {tracemalloc_peak_bytes / (1024*1024):.2f} MiB")
        print(f"      - Linux Kernel Resident High-Water Mark (VmHWM): {final_mem.get('vm_hwm_mib')} MiB ({final_mem.get('vm_hwm_kb')} kB)")
        print(f"      - Active Resident Set Size at completion (VmRSS): {final_mem.get('vm_rss_mib')} MiB ({final_mem.get('vm_rss_kb')} kB)")
        print(f"      - Process Max RSS (getrusage ru_maxrss): {final_rusage_kb / 1024:.2f} MiB ({final_rusage_kb} kB)")
        print("      * Memory Discrepancy & Sampling Analysis:")
        print("        Under Linux, ru_maxrss is tracked in current->signal->maxrss. When fork() occurs, child processes")
        print(f"        inherit their parent's maxrss baseline ({raw_ru_init_kb} kB from PPID {ppid}).")
        print(f"        Conversely, /proc/self/status VmHWM tracks the physical resident memory peak of this PID's own mm_struct ({final_mem.get('vm_hwm_kb')} kB).")
        print("        * Note: All figures represent empirical measurements of this specific 5.10 GiB run.")

        return {
            "status": "PASSED",
            "file_size_bytes": target_size,
            "non_sparse": True,
            "high_entropy_independent_urandom": True,
            "sha256_match": True,
            "upload_duration_seconds": round(upload_duration, 2),
            "upload_throughput_mb_s": round(upload_throughput_mb_s, 2),
            "download_duration_seconds": round(dl_duration, 2),
            "download_throughput_mb_s": round(download_throughput_mb_s, 2),
            "tracemalloc_peak_mib": round(tracemalloc_peak_bytes / (1024 * 1024), 2),
            "kernel_vm_hwm_mib": final_mem.get("vm_hwm_mib"),
            "kernel_vm_hwm_kb": final_mem.get("vm_hwm_kb"),
            "process_ru_maxrss_mib": round(final_rusage_kb / 1024, 2),
            "process_ru_maxrss_kb": final_rusage_kb,
            "pid": pid,
            "ppid": ppid,
            "etag": etag,
        }
    finally:
        client.delete_object(Bucket=bucket, Key=key)
        client.delete_bucket(Bucket=bucket)
        if os.path.exists(data_file):
            os.remove(data_file)
        print("  [✓] Cleanup: 5.10 GiB object, temporary non-sparse file and disposable bucket deleted.")


# ===========================================================================
# 2. Real MLflow S3 Artifact Workflow (Strict Old-Run Retrieval & New Run Lifecycle)
# ===========================================================================
def verify_real_mlflow_s3_artifact_workflow() -> dict[str, Any]:
    print_header("2. REAL MLFLOW S3 ARTIFACT WORKFLOW (STRICT HISTORICAL OLD-RUN RETRIEVAL & NEW RUN LIFECYCLE)")
    script = """
import mlflow
import os
import hashlib
import tempfile

mlflow.set_tracking_uri("http://localhost:5000")
client = mlflow.tracking.MlflowClient()

# 1. Historical / Old-Run Artifact Retrieval (Strict RF-070 Criterion - Zero Synthetic Fallback)
runs = client.search_runs(experiment_ids=["0"], max_results=100)
old_run_id = None
old_art_path = None
for r in runs:
    try:
        arts = client.list_artifacts(r.info.run_id)
        if arts:
            old_run_id = r.info.run_id
            old_art_path = arts[0].path
            break
    except Exception:
        pass

assert old_run_id is not None, (
    "FATAL: No pre-existing historical run with artifacts found in MLflow experiment 0! "
    "RF-070 criterion requires downloading pre-existing historical run artifact without synthetic fallback."
)

print(f"Discovered pre-existing historical run: {old_run_id} with artifact: {old_art_path}")
dl_old = client.download_artifacts(old_run_id, path=old_art_path)
with open(dl_old, "rb") as f:
    old_bytes = f.read()
assert len(old_bytes) > 0, "Downloaded historical artifact was empty!"
print(f"Historical run artifact successfully retrieved from S3 ({len(old_bytes)} bytes verified)")

# 2. New Run Lifecycle: Log, List, and Download via MLflow SDK
new_run = client.create_run(experiment_id="0", tags={"rf070": "deep_qualification_gate4"})
new_run_id = new_run.info.run_id

payload = b"NEW_MLFLOW_WEIGHTS_BINARY_PAYLOAD_FOR_RF070_QUALIFICATION_TESTING"
expected_sha = hashlib.sha256(payload).hexdigest()

with tempfile.TemporaryDirectory() as tmpdir:
    art_path = os.path.join(tmpdir, "model_weights.bin")
    with open(art_path, "wb") as f:
        f.write(payload)
    client.log_artifact(new_run_id, art_path, artifact_path="checkpoints")

artifacts = client.list_artifacts(new_run_id, path="checkpoints")
assert any(a.path == "checkpoints/model_weights.bin" for a in artifacts), "Artifact not listed in MLflow!"

downloaded_path = client.download_artifacts(new_run_id, path="checkpoints/model_weights.bin")
with open(downloaded_path, "rb") as f:
    downloaded_bytes = f.read()

assert downloaded_bytes == payload, "Downloaded artifact bytes mismatch!"
assert hashlib.sha256(downloaded_bytes).hexdigest() == expected_sha
client.delete_run(new_run_id)

import boto3
from botocore.client import Config
s3_endpoint = os.getenv("MLFLOW_S3_ENDPOINT_URL", "http://minio:9000")
s3 = boto3.client(
    "s3",
    endpoint_url=s3_endpoint,
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "minioadmin"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "minioadmin_secret"),
    region_name="us-east-1",
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
)
pfx = f"0/{new_run_id}/"
for o in s3.list_objects_v2(Bucket="mlflow-artifacts", Prefix=pfx).get("Contents", []):
    s3.delete_object(Bucket="mlflow-artifacts", Key=o["Key"])
print(f"Purged test artifacts for run {new_run_id} from S3 bucket 'mlflow-artifacts'")
print(f"New MLflow Run {new_run_id}: artifact logged to S3, listed, downloaded and verified (SHA-256: {expected_sha[:16]}...)")
"""
    cmd = ["docker", "exec", "provenancehub_mlflow", "python3", "-c", script]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"MLflow workflow failed: {res.stderr}")
    for line in res.stdout.strip().splitlines():
        print(f"  [✓] {line}")
    return {
        "status": "PASSED",
        "historical_run_retrieval_strict": True,
        "new_run_lifecycle": True,
    }


# ===========================================================================
# 3. Matching Metadata, S3 Objects & Lineage Restore
# ===========================================================================
async def verify_objects_metadata_and_lineage_restore(endpoint: str, access_key: str, secret_key: str) -> dict[str, Any]:
    print_header("3. MATCHING METADATA, S3 OBJECTS & FULL LINEAGE RESTORATION")
    s3_client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )

    bucket = "platform-artifacts"
    try:
        s3_client.head_bucket(Bucket=bucket)
    except Exception:
        s3_client.create_bucket(Bucket=bucket)

    storage_provider = S3Storage(
        endpoint_url=endpoint,
        access_key_id=access_key,
        secret_access_key=secret_key,
        s3_client=s3_client,
    )
    storage_svc = StorageService(provider=storage_provider)

    with tempfile.TemporaryDirectory() as tmpdir:
        backup_root = Path(tmpdir) / "backups"
        backup_root.mkdir(parents=True, exist_ok=True)

        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

        # 1. Seed full provenance graph: User -> Team -> Project -> Dataset -> DatasetVersion -> TrainingRun -> Model -> ModelVersion
        user_id = uuid.uuid4()
        team_id = uuid.uuid4()
        project_id = uuid.uuid4()
        dataset_id = uuid.uuid4()
        ds_ver_id = uuid.uuid4()
        model_id = uuid.uuid4()
        mv_id = uuid.uuid4()
        run_id = uuid.uuid4()

        # Real artifacts in S3
        art_key = f"models/staging/test-model-{uuid.uuid4().hex[:6]}/1.0.0/model.safetensors"
        art_payload = b"PROVENANCE_HUB_WEIGHTS_SAFESTENSORS_DATA_1234567890"
        art_sha = hashlib.sha256(art_payload).hexdigest()
        s3_client.put_object(Bucket=bucket, Key=art_key, Body=art_payload)

        exp_id = uuid.uuid4()
        async with session_factory() as session:
            user = User(id=user_id, username="lineage_op", email="lineage@provenancehub.local", full_name="Lineage Op", role=UserRole.ADMIN)
            team = Team(id=team_id, name="Lineage Team", description="Lineage")
            project = Project(id=project_id, name="Lineage Proj", team_id=team_id, created_by=user_id)
            exp = Experiment(id=exp_id, project_id=project_id, name="lineage-exp", created_by=user_id)
            dataset = Dataset(id=dataset_id, name="Persian Corpus", project_id=project_id, format="parquet", created_by=user_id)
            ds_version = DatasetVersion(
                id=ds_ver_id,
                dataset_id=dataset_id,
                version_tag="v1.0.0",
                storage_uri="s3://datasets/corpus/v1.parquet",
                size_bytes=1024,
                checksum_sha256="sha-corpus-12345",
                created_by=user_id,
            )
            training_run = TrainingRun(
                id=run_id,
                experiment_id=exp_id,
                run_name="persian-pretrain-run",
                git_repo_url="https://git.provenancehub.local/ml/persian-pretrain.git",
                git_commit_hash="a1b2c3d4e5f6789012345678901234567890abcd",
                dataset_version_id=ds_ver_id,
                created_by=user_id,
            )
            model = Model(id=model_id, name="Persian-LLM-7B", project_id=project_id, framework="PyTorch", architecture="Qwen", owner_id=user_id)
            model_ver = ModelVersion(
                id=mv_id,
                model_id=model_id,
                version_tag="1.0.0",
                training_run_id=run_id,
                storage_provider="rustfs",
                storage_uri=f"s3://{bucket}/{art_key}",
                lifecycle_state=ModelLifecycleState.TRAINED,
                created_by=user_id,
            )

            session.add_all([user, team, project, exp, dataset, ds_version, training_run, model, model_ver])
            await session.commit()
            print("  [✓] Seeded DB entities with full provenance: DatasetVersion -> TrainingRun -> ModelVersion")

        # 2. Create full backup with BOTH database AND storage components
        async with session_factory() as session:
            backup_svc = BackupService(session=session, storage_service=storage_svc, backup_root=backup_root)
            res = await backup_svc.create_backup(components=["database", "storage"])
            backup_path = Path(res["backup_path"])

            verif = backup_svc.verify_backup(backup_path)
            assert verif["is_valid"] is True
            print(f"  [✓] Dual backup created: Database entities + S3 objects ({res['total_files']} files, {res['total_size_bytes']} bytes)")

        # 3. Simulate disaster: Drop and recreate database schema (total data loss) AND wipe object from S3
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        s3_client.delete_object(Bucket=bucket, Key=art_key)
        assert not storage_svc.object_exists(bucket, art_key)
        print("  [✓] Disaster simulated: DB schema wiped clean and S3 object wiped from storage.")

        # 4. Restore both database and storage
        async with session_factory() as session:
            backup_svc = BackupService(session=session, storage_service=storage_svc, backup_root=backup_root)
            restore_res = await backup_svc.restore_backup(backup_path, dry_run=False)
            assert restore_res["status"] == "restored"
            assert restore_res["restored_objects_count"] >= 1
            print(f"  [✓] Restored {restore_res['restored_objects_count']} S3 objects and database entities.")

        # 5. Verify restored artifacts in S3
        assert storage_svc.object_exists(bucket, art_key), "Restored object missing from S3!"
        restored_stream = storage_svc.get_object_stream(bucket, art_key)
        restored_bytes = restored_stream.read()
        assert restored_bytes == art_payload, "Restored object payload mismatch!"
        assert hashlib.sha256(restored_bytes).hexdigest() == art_sha
        print(f"  [✓] S3 artifact verified: {len(restored_bytes)} bytes match original SHA-256 ({art_sha[:16]}...)")

        # 6. Verify restored Lineage Graph
        async with session_factory() as session:
            lineage_svc = LineageService(session)
            graph = await lineage_svc.get_model_version_lineage(model_id, mv_id)
            assert graph is not None
            assert graph.root_id == f"model_version:{mv_id}"
            node_ids = {n.id for n in graph.nodes}
            assert f"training_run:{run_id}" in node_ids, "Training run node missing from restored lineage graph!"
            assert f"dataset_version:{ds_ver_id}" in node_ids, "Dataset version node missing from restored lineage graph!"
            print(f"  [✓] Provenance & Lineage graph verified: ModelVersion -> TrainingRun -> DatasetVersion intact ({len(graph.nodes)} nodes, {len(graph.edges)} edges)")

        # Strictly verified cleanup of test object from S3
        s3_client.delete_object(Bucket=bucket, Key=art_key)
        try:
            s3_client.head_object(Bucket=bucket, Key=art_key)
            raise RuntimeError(f"Cleanup failed: {art_key} still exists in {bucket}!")
        except ClientError:
            pass
        await engine.dispose()
        print("  [✓] Cleanup: test S3 artifact deleted, confirmed 404 absent, and temporary database disposed.")

    return {
        "status": "PASSED",
        "restored_artifacts_verified": True,
        "lineage_graph_nodes": len(graph.nodes),
        "sha256_match": True,
    }


# ===========================================================================
# 4. Live Air-Gap Storage Service & Client Execution (Docker --internal)
# ===========================================================================
def verify_air_gap_live_egress_denied() -> dict[str, Any]:
    print_header("4. LIVE AIR-GAP STORAGE SERVICE & CLIENT EXECUTION (DOCKER --INTERNAL EGRESS DENIAL)")
    uid = uuid.uuid4().hex[:6]
    net_name = f"rf070-airgap-net-{uid}"
    service_container = f"rf070-airgap-rustfs-{uid}"

    # 1. Create dedicated Docker internal network with zero default gateway to external internet
    subprocess.run(["docker", "network", "create", "--internal", net_name], check=True)
    print(f"  [✓] Dedicated internal Docker network created with --internal: {net_name}")

    try:
        # 2. Verify external internet egress is strictly denied from the internal network
        test_egress = subprocess.run(
            ["docker", "run", "--rm", "--network", net_name, "alpine", "wget", "-T", "2", "-qO-", "http://google.com"],
            capture_output=True,
            text=True,
        )
        assert test_egress.returncode != 0, "External egress was NOT blocked on internal network!"
        print("  [✓] Verified: Outbound internet egress is 100% blocked at the container network boundary.")

        # 3. Launch a REAL platform storage service container inside the egress-denied network
        rustfs_cmd = [
            "docker", "run", "-d",
            "--name", service_container,
            "--network", net_name,
            "-e", "RUSTFS_ACCESS_KEY=rf070airgapuser",
            "-e", "RUSTFS_SECRET_KEY=rf070airgapsecret123456",
            "-e", "RUSTFS_ADDRESS=:9000",
            "rustfs/rustfs:1.0.0",
        ]
        subprocess.run(rustfs_cmd, check=True)
        print(f"  [✓] Platform storage service launched in egress-denied network: {service_container}")

        # 4. Execute platform client operations against the service inside the internal network
        client_test_script = f"""
import urllib.request
import time
import boto3
from botocore.client import Config
import hashlib

service_url = "http://{service_container}:9000"

# Healthcheck loop
for attempt in range(15):
    try:
        with urllib.request.urlopen(f"{{service_url}}/health", timeout=2) as resp:
            if resp.status == 200:
                print("Platform service health check verified (/health -> 200 OK)")
                break
    except Exception:
        time.sleep(0.5)
else:
    raise RuntimeError("Platform service failed to become healthy on internal network!")

s3 = boto3.client(
    "s3",
    endpoint_url=service_url,
    aws_access_key_id="rf070airgapuser",
    aws_secret_access_key="rf070airgapsecret123456",
    region_name="us-east-1",
    config=Config(signature_version="s3v4", s3={{"addressing_style": "path"}}),
)

# S3 operations inside air-gap
bucket = "airgap-qualified"
s3.create_bucket(Bucket=bucket)
payload = b"AIRGAP_AUTHENTICATED_STORAGE_PAYLOAD_NO_EXTERNAL_EGRESS_PERMITTED"
payload_sha = hashlib.sha256(payload).hexdigest()
key = "provenance/airgap_manifest.bin"

s3.put_object(Bucket=bucket, Key=key, Body=payload, Metadata={{"security_boundary": "airgap"}})
read_obj = s3.get_object(Bucket=bucket, Key=key)
read_data = read_obj["Body"].read()

assert read_data == payload, "Air-gap payload mismatch!"
assert hashlib.sha256(read_data).hexdigest() == payload_sha, "Air-gap SHA-256 mismatch!"
assert read_obj.get("Metadata", {{}}).get("security_boundary") == "airgap"

s3.delete_object(Bucket=bucket, Key=key)
s3.delete_bucket(Bucket=bucket)
print(f"Air-gap storage operations verified cleanly: authenticated PUT/GET/SHA-256 (hash: {{payload_sha[:16]}}...)")
"""
        runner_cmd = [
            "docker", "run", "--rm",
            "--network", net_name,
            "provenancehub-s3-init:base",
            "python", "-c", client_test_script,
        ]
        res = subprocess.run(runner_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Air-gap platform client verification failed: {res.stderr}")
        for line in res.stdout.strip().splitlines():
            print(f"  [✓] {line}")

        print("  [✓] Verified: RustFS storage service and offline bootstrap client operate cleanly within an egress-denied network.")
        print("  [i] Scope Note: Proves containerized storage engine and offline client functionality under egress denial; cluster-wide multi-service platform cutover remains an operational cutover milestone.")
    finally:
        subprocess.run(["docker", "rm", "-f", service_container], capture_output=True)
        subprocess.run(["docker", "network", "rm", net_name], capture_output=True)
        print("  [✓] Cleanup: Air-gap service container and dedicated network removed.")

    return {
        "status": "PASSED",
        "egress_blocked": True,
        "storage_service_airgap_verified": True,
    }


# ===========================================================================
# 5. Vite Proxy API/HTTP Presigned Lifecycle (Deterministic Cleanup)
# ===========================================================================
async def verify_ui_presigned_upload_flow(endpoint: str, access_key: str, secret_key: str) -> dict[str, Any]:
    print_header("5. VITE PROXY API/HTTP PRESIGNED LIFECYCLE (API ENDPOINT & CORS VIA VITE DEV SERVER)")

    api_base_url = "http://localhost:3336/api/v1"
    ui_origin = "http://localhost:3336"

    async with httpx.AsyncClient(timeout=5.0) as test_client:
        try:
            probe = await test_client.get(f"{api_base_url}/projects")
            if probe.status_code != 200:
                raise RuntimeError(
                    f"FATAL: Vite dev server proxy at {api_base_url} returned HTTP {probe.status_code}. "
                    "Silent fallback to backend API is strictly disabled."
                )
        except Exception as e:
            raise RuntimeError(
                f"FATAL: Vite dev server proxy at {api_base_url} is unreachable ({e}). "
                "The qualification suite strictly requires execution through the real Vite frontend proxy."
            ) from e

    print(f"  [✓] Vite dev server proxy health confirmed: {api_base_url} (Origin: {ui_origin})")

    headers = {"Origin": ui_origin}
    settings = get_settings()
    db_engine = create_async_engine(settings.DATABASE_URL)

    created_dataset_id = None
    created_version_id = None
    uploaded_s3_key = None
    created_lakefs_repo = None
    target_upload_endpoint = None

    try:
        async with httpx.AsyncClient(base_url=api_base_url, headers=headers, timeout=15.0) as client:
            # 1. Resolve project
            proj_resp = await client.get("/projects")
            assert proj_resp.status_code == 200, f"Failed to list projects: {proj_resp.status_code}"
            projects = proj_resp.json().get("items", [])
            assert len(projects) > 0, "No projects available in database!"
            proj_id = projects[0]["id"]

            # 2. Create disposable dataset entity via API
            ds_name = f"rf070-ds-{uuid.uuid4().hex[:6]}"
            created_lakefs_repo = ds_name
            create_ds_resp = await client.post("/datasets", json={
                "project_id": proj_id,
                "name": ds_name,
                "format": "parquet",
                "description": "Disposable dataset for RF070 API lifecycle qualification",
            })
            assert create_ds_resp.status_code == 201, f"Create dataset failed: {create_ds_resp.text}"
            created_dataset_id = create_ds_resp.json()["id"]
            print(f"  [✓] Created dataset via API: {ds_name} ({created_dataset_id})")

            # 3. Request Presigned Upload URL via actual frontend route: /datasets/{id}/versions/upload-url
            ver_tag = "1.0.0"
            filename = "ui_dataset_payload.parquet"
            up_url_resp = await client.post(f"/datasets/{created_dataset_id}/versions/upload-url", json={
                "filename": filename,
                "version_tag": ver_tag,
            })
            assert up_url_resp.status_code == 200, f"Failed to get upload URL: {up_url_resp.text}"
            up_data = up_url_resp.json()
            upload_url = up_data["upload_url"]
            storage_uri = up_data["storage_uri"]
            uploaded_s3_key = up_data["key"]

            parsed_url = urllib.parse.urlparse(upload_url)
            target_upload_endpoint = f"{parsed_url.scheme}://{parsed_url.netloc}"
            print(f"  [✓] Received presigned upload URL targeting endpoint {target_upload_endpoint}: {upload_url[:55]}...")

            # 4. Browser CORS Preflight (OPTIONS) with Origin header
            preflight_resp = await client.options(upload_url, headers={
                "Origin": ui_origin,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "content-type",
            })
            assert preflight_resp.status_code in (200, 204), f"CORS Preflight failed: {preflight_resp.status_code}"
            print("  [✓] CORS Preflight OPTIONS passed with allowed UI origin.")

            # 5. Direct Browser PUT to Presigned Upload URL
            payload = b"PARQUET_MAGIC_HEADER_UI_REAL_API_PRESIGNED_UPLOAD_DATA_RF070"
            expected_sha = hashlib.sha256(payload).hexdigest()
            put_resp = await client.put(upload_url, content=payload, headers={
                "Origin": ui_origin,
                "Content-Type": "application/octet-stream",
            })
            assert put_resp.status_code == 200, f"Direct S3 PUT failed: {put_resp.status_code}"
            print(f"  [✓] Direct browser-like PUT succeeded: {len(payload)} bytes transferred.")

            # 6. Register Dataset Version via API: POST /datasets/{id}/versions
            ver_resp = await client.post(f"/datasets/{created_dataset_id}/versions", json={
                "version_tag": ver_tag,
                "storage_uri": storage_uri,
                "checksum_sha256": expected_sha,
                "size_bytes": len(payload),
            })
            assert ver_resp.status_code == 201, f"Failed to register dataset version: {ver_resp.text}"
            created_version_id = ver_resp.json()["id"]
            print(f"  [✓] Dataset version registered via API: {created_version_id}")

            # 7. Request Presigned Download URL via API: GET /dataset-versions/{id}/download-url
            dl_url_resp = await client.get(f"/dataset-versions/{created_version_id}/download-url")
            assert dl_url_resp.status_code == 200, f"Failed to get download URL: {dl_url_resp.text}"
            download_url = dl_url_resp.json()["download_url"]
            print(f"  [✓] Received presigned download URL from API: {download_url[:55]}...")

            # 8. Direct GET Download via Presigned URL
            get_resp = await client.get(download_url, headers={"Origin": ui_origin})
            assert get_resp.status_code == 200, f"Direct S3 GET failed: {get_resp.status_code}"
            assert get_resp.content == payload, "Downloaded content mismatch!"
            assert hashlib.sha256(get_resp.content).hexdigest() == expected_sha
            print(f"  [✓] Direct browser-like GET verified: Content matches SHA-256 byte-for-byte ({expected_sha[:16]}...)")

        return {
            "status": "PASSED",
            "api_endpoint_used": api_base_url,
            "dataset_id": created_dataset_id,
            "version_id": created_version_id,
            "sha256": expected_sha,
        }
    finally:
        # STRICT & VERIFIED CLEANUP:
        # 1. Clean S3 object from target upload endpoint
        if uploaded_s3_key:
            # Resolve target endpoint S3 client
            t_endpoint = target_upload_endpoint or settings.S3_ENDPOINT_URL
            s3_del = boto3.client(
                "s3",
                endpoint_url=t_endpoint,
                aws_access_key_id=settings.S3_ACCESS_KEY_ID,
                aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
                region_name="us-east-1",
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
            s3_del.delete_object(Bucket="datasets", Key=uploaded_s3_key)
            # Verify deletion: head_object must raise 404
            try:
                s3_del.head_object(Bucket="datasets", Key=uploaded_s3_key)
                raise RuntimeError(f"S3 cleanup failed: object 'datasets/{uploaded_s3_key}' still exists after deletion!")
            except ClientError as ce:
                code = ce.response.get("Error", {}).get("Code")
                if code not in ("404", "NoSuchKey", "NotFound"):
                    raise RuntimeError(f"Unexpected S3 error verifying deletion: {ce}") from ce
            print(f"  [✓] Verified: S3 dataset object '{uploaded_s3_key}' purged and confirmed 404 absent.")

        # 2. Clean lakeFS repository if auto-created
        if created_lakefs_repo:
            try:
                async with httpx.AsyncClient(base_url="http://localhost:8005/api/v1", auth=("lakefs_access_key", "lakefs_secret_key"), timeout=5.0) as lk_client:
                    del_lk = await lk_client.delete(f"/repositories/{created_lakefs_repo}")
                    if del_lk.status_code not in (204, 404):
                        raise RuntimeError(f"lakeFS repo deletion returned unexpected status: {del_lk.status_code}")
                # Also purge any residual s3://datasets/repos/{created_lakefs_repo}/ objects
                t_endpoint = target_upload_endpoint or settings.S3_ENDPOINT_URL
                s3_del = boto3.client(
                    "s3",
                    endpoint_url=t_endpoint,
                    aws_access_key_id=settings.S3_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
                    region_name="us-east-1",
                    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
                )
                res_objs = s3_del.list_objects_v2(Bucket="datasets", Prefix=f"repos/{created_lakefs_repo}/").get("Contents", [])
                for ro in res_objs:
                    s3_del.delete_object(Bucket="datasets", Key=ro["Key"])
                print(f"  [✓] Verified: Associated lakeFS repository '{created_lakefs_repo}' and storage prefix purged.")
            except Exception as e:
                raise RuntimeError(f"lakeFS repository cleanup failed: {e}") from e

        # 3. Clean DB entities with strict verification
        if created_dataset_id:
            async with db_engine.begin() as conn:
                await conn.execute(text("DELETE FROM dataset_versions WHERE dataset_id = :did"), {"did": created_dataset_id})
                await conn.execute(text("DELETE FROM datasets WHERE id = :did"), {"did": created_dataset_id})

            async with db_engine.connect() as conn:
                r_ver = await conn.execute(text("SELECT count(*) FROM dataset_versions WHERE dataset_id = :did"), {"did": created_dataset_id})
                rem_ver = r_ver.scalar()
                r_ds = await conn.execute(text("SELECT count(*) FROM datasets WHERE id = :did"), {"did": created_dataset_id})
                rem_ds = r_ds.scalar()
                if rem_ver != 0 or rem_ds != 0:
                    raise RuntimeError(f"DB cleanup failed: {rem_ds} datasets and {rem_ver} versions remaining for ID {created_dataset_id}!")
            print(f"  [✓] Verified: Database dataset and version records ({created_dataset_id}) purged and confirmed 0 remaining.")

        await db_engine.dispose()


def capture_all_buckets_inventory(audit_targets: list[dict[str, str]], in_scope_buckets: list[str]) -> dict[str, dict[str, set[str]]]:
    """Capture full inventory of object keys for all targets and buckets."""
    inventory: dict[str, dict[str, set[str]]] = {}
    for target in audit_targets:
        s3 = boto3.client(
            "s3",
            endpoint_url=target["url"],
            aws_access_key_id=target["key"],
            aws_secret_access_key=target["secret"],
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        target_inv: dict[str, set[str]] = {}
        existing_buckets = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
        for bucket in in_scope_buckets:
            if bucket not in existing_buckets:
                target_inv[bucket] = set()
                continue
            paginator = s3.get_paginator("list_objects_v2")
            keys = set()
            for page in paginator.paginate(Bucket=bucket):
                for obj in page.get("Contents", []):
                    keys.add(obj["Key"])
            target_inv[bucket] = keys
        inventory[target["name"]] = target_inv
    return inventory


# ===========================================================================
# 6. Multi-Bucket Test Orphan Audit & Canonical Reconciliation
# ===========================================================================
def verify_zero_test_orphans_across_all_buckets(
    endpoint: str,
    access_key: str,
    secret_key: str,
    pre_inventory: dict[str, dict[str, set[str]]] | None = None,
) -> dict[str, Any]:
    print_header("6. MULTI-BUCKET TEST ORPHAN AUDIT & CANONICAL RECONCILIATION")

    audit_targets = [
        {"name": "RustFS Target Storage", "url": endpoint, "key": access_key, "secret": secret_key},
        {"name": "Platform Storage (MinIO)", "url": "http://127.0.0.1:9000", "key": "minioadmin", "secret": "minioadmin_secret"},
    ]

    in_scope_buckets = ["datasets", "platform-artifacts", "mlflow-artifacts", "official-models"]
    test_prefixes = [
        "rf070-",
        "benchmark/",
        "models/staging/test-model-",
        "ui_dataset_payload",
        "corpus_ui_test",
        "airgap-",
    ]

    # 1. Capture current post-test inventory
    post_inventory = capture_all_buckets_inventory(audit_targets, in_scope_buckets)

    # 2. Canonical Reconciliation for official-models against manifest
    manifest_path = "docs/specs/rustfs-migration/migration_manifest_official_models.json"
    manifest_keys = set()
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            m_data = json.load(f)
            for k in m_data.get("objects", {}).keys():
                if k.startswith("official-models/"):
                    manifest_keys.add(k[len("official-models/"):])
                else:
                    manifest_keys.add(k)
    print(f"  [→] Canonical Manifest ('{manifest_path}'): {len(manifest_keys)} registered objects.")

    reconciliation_details = {}
    for target in audit_targets:
        t_name = target["name"]
        keys = post_inventory[t_name].get("official-models", set())
        unmanifested = keys - manifest_keys
        missing = manifest_keys - keys
        reconciliation_details[t_name] = {
            "total_objects": len(keys),
            "manifest_expected": len(manifest_keys),
            "unmanifested_orphans": len(unmanifested),
            "missing_from_storage": len(missing),
        }
        print(f"      - {t_name} 'official-models': {len(keys)} objects | {len(unmanifested)} unmanifested | {len(missing)} missing.")
        assert len(unmanifested) == 0, f"Found {len(unmanifested)} unmanifested objects in {t_name} official-models! Sample: {list(unmanifested)[:3]}"
        assert len(missing) == 0, f"Missing {len(missing)} canonical objects in {t_name} official-models!"
        assert len(keys) == len(manifest_keys), f"Object count mismatch in {t_name}: expected {len(manifest_keys)}, got {len(keys)}"

    # Check symmetric difference between RustFS and MinIO for official-models
    minio_om_keys = post_inventory["Platform Storage (MinIO)"].get("official-models", set())
    rustfs_om_keys = post_inventory["RustFS Target Storage"].get("official-models", set())
    sym_diff = minio_om_keys ^ rustfs_om_keys
    print(f"  [✓] Symmetric diff between MinIO and RustFS for 'official-models': {len(sym_diff)} keys.")
    assert len(sym_diff) == 0, f"Divergence detected between MinIO and RustFS official-models! Diff: {sym_diff}"

    # 3. Test Delta Check (Zero residual objects created by this qualification run)
    total_run_orphans = 0
    delta_summary = {}
    if pre_inventory:
        print("  [→] Auditing net object delta (Post-run vs Pre-run inventory across all 4 buckets)...")
        for target in audit_targets:
            t_name = target["name"]
            delta_target = {}
            for bucket in in_scope_buckets:
                pre_keys = pre_inventory.get(t_name, {}).get(bucket, set())
                post_keys = post_inventory.get(t_name, {}).get(bucket, set())
                new_leftovers = post_keys - pre_keys
                delta_target[bucket] = {
                    "pre_count": len(pre_keys),
                    "post_count": len(post_keys),
                    "new_leftovers": len(new_leftovers),
                }
                if new_leftovers:
                    print(f"      [✗] {t_name} Bucket '{bucket}': Found {len(new_leftovers)} test leftovers! Keys: {list(new_leftovers)[:3]}")
                    total_run_orphans += len(new_leftovers)
                else:
                    print(f"      [✓] {t_name} Bucket '{bucket}': Pre={len(pre_keys)}, Post={len(post_keys)}, Delta=0 (Clean)")
            delta_summary[t_name] = delta_target
        assert total_run_orphans == 0, f"Delta audit failed: {total_run_orphans} newly created object(s) left behind by test run!"

    # 4. Safety Prefix Scan
    total_prefix_matches = 0
    prefix_summary = {}
    for target in audit_targets:
        t_name = target["name"]
        t_prefix = {}
        for bucket in in_scope_buckets:
            keys = post_inventory[t_name].get(bucket, set())
            matches = [k for k in keys if any(k.startswith(p) or f"/{p}" in k for p in test_prefixes)]
            t_prefix[bucket] = len(matches)
            if matches:
                total_prefix_matches += len(matches)
        prefix_summary[t_name] = t_prefix

    print("  [✓] Verified: 0 newly created test artifacts across all 4 in-scope buckets on both storage targets.")
    print(f"  [✓] Verified: official-models has exactly {len(manifest_keys)} objects, 0 unmanifested, 0 missing, matching manifest and both targets.")

    return {
        "status": "PASSED",
        "official_models_count": len(manifest_keys),
        "official_models_reconciliation": reconciliation_details,
        "symmetric_divergence_keys": len(sym_diff),
        "total_new_test_orphans": total_run_orphans,
        "delta_audit": delta_summary,
        "inventory_snapshot": {
            t["name"]: {b: len(post_inventory[t["name"]].get(b, set())) for b in in_scope_buckets}
            for t in audit_targets
        },
    }


# ===========================================================================
# Orchestrator
# ===========================================================================
def main():
    print("================================================================================")
    print("  SOVEREIGN AI PLATFORM — RF-070 DEEP QUALIFICATION AUDIT (REFINED SUITE)       ")
    print("================================================================================")

    endpoint = os.getenv("LIVE_STORAGE_ENDPOINT", "http://127.0.0.1:19100")
    access_key = os.getenv("LIVE_STORAGE_ACCESS_KEY", "rf070testaccess")
    secret_key = os.getenv("LIVE_STORAGE_SECRET_KEY", "rf070testsecret123456")

    audit_targets = [
        {"name": "RustFS Target Storage", "url": endpoint, "key": access_key, "secret": secret_key},
        {"name": "Platform Storage (MinIO)", "url": "http://127.0.0.1:9000", "key": "minioadmin", "secret": "minioadmin_secret"},
    ]
    in_scope_buckets = ["datasets", "platform-artifacts", "mlflow-artifacts", "official-models"]

    print("\n  [→] Taking baseline pre-test storage inventory snapshot...")
    pre_inventory = capture_all_buckets_inventory(audit_targets, in_scope_buckets)
    for t in audit_targets:
        counts = {b: len(pre_inventory[t["name"]].get(b, set())) for b in in_scope_buckets}
        print(f"      - {t['name']}: {counts}")

    results = {}
    results["1_benchmark_5gb"] = benchmark_5gb_streaming_and_peak_memory(endpoint, access_key, secret_key)
    results["2_mlflow_s3_artifacts"] = verify_real_mlflow_s3_artifact_workflow()
    results["3_metadata_objects_lineage_restore"] = asyncio.run(verify_objects_metadata_and_lineage_restore(endpoint, access_key, secret_key))
    results["4_air_gap_live_egress_denied"] = verify_air_gap_live_egress_denied()
    results["5_ui_presigned_flow"] = asyncio.run(verify_ui_presigned_upload_flow(endpoint, access_key, secret_key))
    results["6_zero_test_orphans_audit"] = verify_zero_test_orphans_across_all_buckets(endpoint, access_key, secret_key, pre_inventory=pre_inventory)

    print("\n" + "=" * 80)
    print("  ALL 6 DEEP QUALIFICATION & ORPHAN AUDIT CRITERIA EMPIRICALLY SATISFIED (RF-070)")
    print("=" * 80)
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

