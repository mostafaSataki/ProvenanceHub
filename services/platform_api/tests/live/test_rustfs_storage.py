"""Real S3 interoperability checks against an explicitly supplied disposable endpoint."""

import hashlib
import io
import os
import runpy
import time
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import boto3
import pytest
from botocore.client import Config
from botocore.exceptions import ClientError

from services.platform_api.src.services.storage_service import S3Storage

pytestmark = pytest.mark.live_storage


@pytest.fixture(scope="module")
def live_config():
    names = (
        "LIVE_STORAGE_ENDPOINT",
        "LIVE_STORAGE_ACCESS_KEY",
        "LIVE_STORAGE_SECRET_KEY",
    )
    values = {name: os.getenv(name, "") for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        message = f"Live storage configuration missing: {', '.join(missing)}"
        if os.getenv("LIVE_STORAGE_REQUIRED") == "1":
            pytest.fail(message)
        pytest.skip(message)
    return values


@pytest.fixture(scope="module")
def live_client(live_config):
    return boto3.client(
        "s3",
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        aws_access_key_id=live_config["LIVE_STORAGE_ACCESS_KEY"],
        aws_secret_access_key=live_config["LIVE_STORAGE_SECRET_KEY"],
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


@pytest.fixture(scope="module")
def platform_client(live_config):
    access_key = os.getenv("LIVE_PLATFORM_ACCESS_KEY", "platform_user")
    secret_key = os.getenv("LIVE_PLATFORM_SECRET_KEY", "platform_secret_123")
    return boto3.client(
        "s3",
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


@pytest.fixture(scope="module")
def publisher_client(live_config):
    access_key = os.getenv("LIVE_PUBLISHER_ACCESS_KEY", "publisher_user")
    secret_key = os.getenv("LIVE_PUBLISHER_SECRET_KEY", "publisher_secret_123")
    return boto3.client(
        "s3",
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )



@pytest.fixture
def disposable_bucket(live_client):
    bucket = f"rf070-{uuid.uuid4().hex}"
    live_client.create_bucket(Bucket=bucket)
    try:
        yield bucket
    finally:
        paginator = live_client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket):
            for obj in page.get("Contents", []):
                live_client.delete_object(Bucket=bucket, Key=obj["Key"])
        live_client.delete_bucket(Bucket=bucket)


def test_real_s3_roundtrip_pagination_and_errors(live_client, live_config, disposable_bucket):
    bucket = disposable_bucket
    body = b"RustFS live test: " + bytes(range(256))
    checksum = hashlib.sha256(body).hexdigest()
    for index in range(3):
        live_client.put_object(
            Bucket=bucket,
            Key=f"fixture/{index}.bin",
            Body=body,
            ContentType="application/octet-stream",
            Metadata={"sha256": checksum},
            Tagging="test=rf070",
        )

    head = live_client.head_object(Bucket=bucket, Key="fixture/0.bin")
    assert head["ContentLength"] == len(body)
    assert head["ContentType"] == "application/octet-stream"
    assert head["Metadata"]["sha256"] == checksum
    assert live_client.get_object_tagging(Bucket=bucket, Key="fixture/0.bin")["TagSet"] == [
        {"Key": "test", "Value": "rf070"}
    ]
    response = live_client.get_object(Bucket=bucket, Key="fixture/0.bin")
    with response["Body"] as stream:
        assert hashlib.sha256(stream.read()).hexdigest() == checksum

    pages = list(
        live_client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix="fixture/", PaginationConfig={"PageSize": 2}
        )
    )
    assert len(pages) >= 2
    assert sum(len(page.get("Contents", [])) for page in pages) == 3

    with pytest.raises(ClientError):
        live_client.head_object(Bucket=bucket, Key="fixture/missing.bin")
    with pytest.raises(ClientError):
        live_client.head_bucket(Bucket=f"rf070-missing-{uuid.uuid4().hex}")
    bad_client = boto3.client(
        "s3",
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        aws_access_key_id="invalid-rf070-key",
        aws_secret_access_key="invalid-rf070-secret",
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    with pytest.raises(ClientError):
        bad_client.list_buckets()

    live_client.delete_object(Bucket=bucket, Key="fixture/0.bin")
    with pytest.raises(ClientError):
        live_client.head_object(Bucket=bucket, Key="fixture/0.bin")


def test_real_multipart_and_abort(live_client, live_config, disposable_bucket):
    bucket = disposable_bucket
    body = b"0123456789abcdef" * (640 * 1024)  # 10 MiB, above S3Storage's multipart threshold
    storage = S3Storage(
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        public_endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        access_key_id=live_config["LIVE_STORAGE_ACCESS_KEY"],
        secret_access_key=live_config["LIVE_STORAGE_SECRET_KEY"],
        s3_client=live_client,
    )
    result = storage.upload(bucket, "multipart/model.bin", io.BytesIO(body))
    assert result["sha256"] == hashlib.sha256(body).hexdigest()
    assert storage.calculate_sha256(bucket, "multipart/model.bin") == result["sha256"]
    assert (
        live_client.head_object(Bucket=bucket, Key="multipart/model.bin")["ETag"]
        .strip('"')
        .endswith("-2")
    )

    pending = live_client.create_multipart_upload(Bucket=bucket, Key="multipart/aborted.bin")
    live_client.upload_part(
        Bucket=bucket,
        Key="multipart/aborted.bin",
        UploadId=pending["UploadId"],
        PartNumber=1,
        Body=b"test",
    )
    live_client.abort_multipart_upload(
        Bucket=bucket, Key="multipart/aborted.bin", UploadId=pending["UploadId"]
    )
    assert not live_client.list_multipart_uploads(Bucket=bucket).get("Uploads")


def test_real_browser_presigned_put_get_and_expiry(live_client, live_config, disposable_bucket):
    endpoint = live_config["LIVE_STORAGE_ENDPOINT"]
    public_endpoint = os.getenv("LIVE_STORAGE_PUBLIC_ENDPOINT", endpoint)
    allowed_origin = os.getenv("LIVE_STORAGE_UI_ORIGIN", "http://localhost:5173")
    storage = S3Storage(
        endpoint_url=endpoint,
        public_endpoint_url=public_endpoint,
        access_key_id=live_config["LIVE_STORAGE_ACCESS_KEY"],
        secret_access_key=live_config["LIVE_STORAGE_SECRET_KEY"],
        s3_client=live_client,
    )
    bucket = disposable_bucket
    key = "browser/presigned.bin"
    ensure_cors = runpy.run_path("infrastructure/docker/init-s3.py")["ensure_cors"]
    ensure_cors(live_client, bucket, [allowed_origin])
    put_url = storage.generate_presigned_put(bucket, key, expires_in=30)
    get_url = storage.generate_presigned_get(bucket, key, expires_in=30)
    assert put_url.startswith(public_endpoint.rstrip("/") + "/")
    assert get_url.startswith(public_endpoint.rstrip("/") + "/")

    preflight = Request(
        put_url,
        method="OPTIONS",
        headers={
            "Origin": allowed_origin,
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    with urlopen(preflight, timeout=10) as response:
        assert response.headers.get("Access-Control-Allow-Origin") in (allowed_origin, "*")
        assert "PUT" in response.headers.get("Access-Control-Allow-Methods", "")

    payload = b"presigned RustFS browser roundtrip"
    with urlopen(
        Request(put_url, data=payload, method="PUT", headers={"Origin": allowed_origin}),
        timeout=10,
    ) as response:
        assert response.status == 200
        assert response.headers.get("Access-Control-Allow-Origin") in (allowed_origin, "*")
    with urlopen(Request(get_url, headers={"Origin": allowed_origin}), timeout=10) as response:
        assert response.read() == payload
        assert response.headers.get("Access-Control-Allow-Origin") in (allowed_origin, "*")

    short_url = storage.generate_presigned_get(bucket, key, expires_in=1)
    time.sleep(2)
    with pytest.raises(HTTPError) as expired:
        urlopen(short_url, timeout=10)
    assert expired.value.code in (400, 403)


def test_released_key_rejects_direct_writer_overwrite_and_delete(live_client, platform_client):
    """Qualification gate: run with the credential granted to ordinary platform writers."""
    if os.getenv("LIVE_STORAGE_TEST_RELEASE_POLICY") != "1":
        if os.getenv("LIVE_STORAGE_REQUIRED") == "1":
            pytest.fail("Release policy validation was required but not enabled")
        pytest.skip("Set LIVE_STORAGE_TEST_RELEASE_POLICY=1 with ordinary writer credentials")

    bucket = "official-models"
    key = f"released/gate-{uuid.uuid4().hex[:8]}/model.bin"
    original = b"approved model artifact"
    live_client.put_object(Bucket=bucket, Key=key, Body=original)

    try:
        try:
            platform_client.put_object(Bucket=bucket, Key=key, Body=b"changed model artifact")
        except ClientError as exc:
            assert exc.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")
        else:
            pytest.fail("Ordinary writer overwrote a released reference directly through S3")

        try:
            platform_client.delete_object(Bucket=bucket, Key=key)
        except ClientError as exc:
            assert exc.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")
        else:
            pytest.fail("Ordinary writer deleted a released reference directly through S3")

        response = platform_client.get_object(Bucket=bucket, Key=key)
        with response["Body"] as stream:
            assert stream.read() == original
    finally:
        live_client.delete_object(Bucket=bucket, Key=key)



def test_gate_ordinary_identity_rejected_on_official_models_headerless_put(platform_client):
    """Gate 1: Ordinary identity must be blocked by IAM on headerless PutObject to official-models (403 AccessDenied)."""
    key = f"models/unauthorized-test-{uuid.uuid4().hex[:8]}/model.bin"
    with pytest.raises(ClientError) as exc_info:
        platform_client.put_object(Bucket="official-models", Key=key, Body=b"illegal content")
    assert exc_info.value.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")


def test_gate_ordinary_identity_rejected_on_official_models_multipart(platform_client):
    """Gate 2: Ordinary identity must be blocked on multipart uploads to official-models (403 AccessDenied)."""
    key = f"models/unauthorized-multipart-{uuid.uuid4().hex[:8]}/model.bin"
    with pytest.raises(ClientError) as exc_info:
        platform_client.create_multipart_upload(Bucket="official-models", Key=key)
    assert exc_info.value.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")


def test_gate_ordinary_identity_rejected_on_official_models_delete(platform_client):
    """Gate 3: Ordinary identity cannot delete objects from official-models (403 AccessDenied)."""
    key = f"models/unauthorized-delete-{uuid.uuid4().hex[:8]}/model.bin"
    with pytest.raises(ClientError) as exc_info:
        platform_client.delete_object(Bucket="official-models", Key=key)
    assert exc_info.value.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")


def test_gate_ordinary_identity_cannot_modify_bucket_policy(platform_client):
    """Gate 4: Ordinary identity cannot alter or delete bucket policy (403 AccessDenied)."""
    with pytest.raises(ClientError) as exc_put:
        platform_client.put_bucket_policy(Bucket="official-models", Policy='{}')
    assert exc_put.value.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")

    with pytest.raises(ClientError) as exc_del:
        platform_client.delete_bucket_policy(Bucket="official-models")
    assert exc_del.value.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")


def test_gate_publisher_initial_and_subsequent_publish_and_immutability(publisher_client, live_client):
    """Gate 5: Publisher identity can publish initial and subsequent versions, but duplicate with If-None-Match is rejected (412 PreconditionFailed)."""
    model_name = f"gate-model-{uuid.uuid4().hex[:8]}"
    v1_key = f"models/{model_name}/v1.0.0/model.bin"
    v2_key = f"models/{model_name}/v2.0.0/model.bin"

    try:
        # 1. Initial version publish with If-None-Match succeeds
        res_v1 = publisher_client.put_object(
            Bucket="official-models", Key=v1_key, Body=b"version 1.0.0 binary content", IfNoneMatch="*"
        )
        assert res_v1["ResponseMetadata"]["HTTPStatusCode"] == 200

        # 2. Subsequent distinct version publish with If-None-Match succeeds
        res_v2 = publisher_client.put_object(
            Bucket="official-models", Key=v2_key, Body=b"version 2.0.0 binary content", IfNoneMatch="*"
        )
        assert res_v2["ResponseMetadata"]["HTTPStatusCode"] == 200

        # 3. Duplicate publish attempt on v1 with If-None-Match: * must be rejected with 412 PreconditionFailed
        with pytest.raises(ClientError) as exc_overwrite:
            publisher_client.put_object(
                Bucket="official-models", Key=v1_key, Body=b"corrupted overwrite", IfNoneMatch="*"
            )
        error_code = exc_overwrite.value.response["Error"]["Code"]
        http_status = exc_overwrite.value.response["ResponseMetadata"]["HTTPStatusCode"]
        assert error_code in ("PreconditionFailed", "AtLeastOneConditionalRequestParameterFailed")
        assert http_status == 412

        # 4. Publisher cannot delete from official-models
        with pytest.raises(ClientError) as exc_del:
            publisher_client.delete_object(Bucket="official-models", Key=v1_key)
        assert exc_del.value.response["Error"]["Code"] in ("AccessDenied", "Unauthorized")
    finally:
        live_client.delete_object(Bucket="official-models", Key=v1_key)
        live_client.delete_object(Bucket="official-models", Key=v2_key)



def test_gate_historical_inventory_compatibility(platform_client):
    """Gate 6: Strictly read-only verification that historical official-models objects exist with exact size and streaming SHA-256."""
    import json
    inventory_path = "inventory_official_models.json"
    if not os.path.exists(inventory_path):
        pytest.skip(f"Inventory manifest {inventory_path} not found")

    with open(inventory_path, encoding="utf-8") as f:
        inv = json.load(f)

    objects = inv.get("objects", {})
    assert len(objects) > 0, "Inventory must contain historical objects"

    for key, expected_item in objects.items():
        expected_size = expected_item["size_bytes"]
        expected_sha = expected_item["sha256"]

        # Strictly read-only check from target: missing object is a fatal gate failure (no automatic copy)
        try:
            head = platform_client.head_object(Bucket="official-models", Key=key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("404", "NoSuchKey"):
                pytest.fail(
                    f"Historical object '{key}' is missing from official-models target! "
                    "Independent migration is required before this gate can pass."
                )
            raise

        # Match size exactly
        assert head["ContentLength"] == expected_size, (
            f"Size mismatch for historical key '{key}': expected {expected_size}, got {head['ContentLength']}"
        )

        # Match real streaming SHA-256 with bounded 64KB chunks
        resp = platform_client.get_object(Bucket="official-models", Key=key)
        hasher = hashlib.sha256()
        body = resp["Body"]
        try:
            while chunk := body.read(65536):
                hasher.update(chunk)
        finally:
            body.close()

        computed_sha = hasher.hexdigest()
        assert computed_sha == expected_sha, (
            f"Cryptographic SHA-256 mismatch for historical key '{key}': expected {expected_sha}, got {computed_sha}"
        )


def test_gate_generic_uploads_do_not_enforce_if_none_match(platform_client):
    """Gate 7: Generic uploads to staging buckets (platform-artifacts) must NOT enforce If-None-Match."""
    key = f"staging/generic-test-{uuid.uuid4().hex[:8]}.bin"
    # Initial upload without header
    res1 = platform_client.put_object(Bucket="platform-artifacts", Key=key, Body=b"initial staging data")
    assert res1["ResponseMetadata"]["HTTPStatusCode"] == 200

    # Overwrite without header in staging bucket succeeds
    res2 = platform_client.put_object(Bucket="platform-artifacts", Key=key, Body=b"updated staging data")
    assert res2["ResponseMetadata"]["HTTPStatusCode"] == 200

    # Clean up staging test file
    platform_client.delete_object(Bucket="platform-artifacts", Key=key)


def test_gate_full_model_promotion_staging_to_official(platform_client, publisher_client, live_client, live_config):
    """Gate 8: End-to-end model release promotion from staging to official-models via StorageService."""
    from services.platform_api.src.services.storage_service import S3Storage, StorageService

    storage_provider = S3Storage(
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        access_key_id=os.getenv("LIVE_PLATFORM_ACCESS_KEY", "platform_user"),
        secret_access_key=os.getenv("LIVE_PLATFORM_SECRET_KEY", "platform_secret_123"),
        publisher_access_key_id=os.getenv("LIVE_PUBLISHER_ACCESS_KEY", "publisher_user"),
        publisher_secret_access_key=os.getenv("LIVE_PUBLISHER_SECRET_KEY", "publisher_secret_123"),
        s3_client=platform_client,
        publisher_client=publisher_client,
    )
    storage_service = StorageService(provider=storage_provider)

    model_prefix = f"promoted-model-{uuid.uuid4().hex[:8]}"
    staging_key = f"models/staging/{model_prefix}/v1.0.0/model.safetensors"
    official_key = f"{model_prefix}/v1.0.0/model.safetensors"
    payload = b"state-of-the-art weights bytes for promotion"
    expected_sha = hashlib.sha256(payload).hexdigest()

    try:
        # 1. Staging upload with ordinary identity
        storage_service.upload_file(
            bucket="platform-artifacts",
            key=staging_key,
            file_stream=io.BytesIO(payload),
            expected_sha256=expected_sha,
        )
        assert storage_service.object_exists("platform-artifacts", staging_key)

        # 2. Promote to official-models using publisher credentials and If-None-Match: *
        promo_result = storage_service.promote_object(
            source_bucket="platform-artifacts",
            source_key=staging_key,
            target_bucket="official-models",
            target_key=official_key,
            expected_sha256=expected_sha,
            if_none_match="*",
        )
        assert promo_result["sha256"] == expected_sha

        # Verify official object is readable by ordinary identity
        assert storage_service.object_exists("official-models", official_key)
        read_back = storage_service.download_file("official-models", official_key)
        assert read_back == payload

        # 3. Resumable recovery: repeat promotion with matching target -> skips upload safely without failing
        resumed_result = storage_service.promote_object(
            source_bucket="platform-artifacts",
            source_key=staging_key,
            target_bucket="official-models",
            target_key=official_key,
            expected_sha256=expected_sha,
            if_none_match="*",
        )
        assert resumed_result.get("resumed") is True
        assert resumed_result["sha256"] == expected_sha

        # 4. Conflicting target key with different checksum -> must fail with ImmutabilityViolationError
        from services.platform_api.src.core.exceptions import ImmutabilityViolationError

        conflict_payload = b"different-content-for-immutability-check"
        storage_service.upload_file(
            bucket="platform-artifacts",
            key=f"{staging_key}.different",
            file_stream=io.BytesIO(conflict_payload),
            expected_sha256=hashlib.sha256(conflict_payload).hexdigest(),
        )
        with pytest.raises(ImmutabilityViolationError):
            storage_service.promote_object(
                source_bucket="platform-artifacts",
                source_key=f"{staging_key}.different",
                target_bucket="official-models",
                target_key=official_key,
                expected_sha256=hashlib.sha256(conflict_payload).hexdigest(),
                if_none_match="*",
            )
    finally:
        live_client.delete_object(Bucket="official-models", Key=official_key)
        platform_client.delete_object(Bucket="platform-artifacts", Key=staging_key)
        platform_client.delete_object(Bucket="platform-artifacts", Key=f"{staging_key}.different")


def test_gate_multifile_promotion_with_simulated_failure_and_resumable_recovery(
    platform_client, publisher_client, live_client, live_config
):
    """Gate 9: Multi-file promotion with bounded streaming, partial failure recovery on second file, and immutability guard."""
    from services.platform_api.src.core.exceptions import ImmutabilityViolationError
    from services.platform_api.src.services.storage_service import S3Storage, StorageService

    storage_provider = S3Storage(
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        access_key_id=os.getenv("LIVE_PLATFORM_ACCESS_KEY", "platform_user"),
        secret_access_key=os.getenv("LIVE_PLATFORM_SECRET_KEY", "platform_secret_123"),
        publisher_access_key_id=os.getenv("LIVE_PUBLISHER_ACCESS_KEY", "publisher_user"),
        publisher_secret_access_key=os.getenv("LIVE_PUBLISHER_SECRET_KEY", "publisher_secret_123"),
        s3_client=platform_client,
        publisher_client=publisher_client,
    )
    storage_service = StorageService(provider=storage_provider)

    model_prefix = f"multi-model-{uuid.uuid4().hex[:8]}"
    v_tag = "1.0.0"

    file1_rel = "weights/model-part1.safetensors"
    file2_rel = "weights/model-part2.safetensors"

    file1_payload = b"A" * (128 * 1024)  # 128 KB
    file2_payload = b"B" * (256 * 1024)  # 256 KB

    file1_sha = hashlib.sha256(file1_payload).hexdigest()
    file2_sha = hashlib.sha256(file2_payload).hexdigest()

    file1_staging_key = f"models/staging/{model_prefix}/{v_tag}/{file1_rel}"
    file2_staging_key = f"models/staging/{model_prefix}/{v_tag}/{file2_rel}"

    file1_official_key = f"{model_prefix}/{v_tag}/{file1_rel}"
    file2_official_key = f"{model_prefix}/{v_tag}/{file2_rel}"
    conflict_key = f"{model_prefix}/{v_tag}/weights/conflict.safetensors"

    try:
        # 1. Upload both files to staging bucket
        storage_service.upload_file(
            bucket="platform-artifacts",
            key=file1_staging_key,
            file_stream=io.BytesIO(file1_payload),
            expected_sha256=file1_sha,
        )
        storage_service.upload_file(
            bucket="platform-artifacts",
            key=file2_staging_key,
            file_stream=io.BytesIO(file2_payload),
            expected_sha256=file2_sha,
        )

        # 2. Simulate partial promotion failure: file1 promotes, file2 simulates failure
        res1 = storage_service.promote_object(
            source_bucket="platform-artifacts",
            source_key=file1_staging_key,
            target_bucket="official-models",
            target_key=file1_official_key,
            expected_sha256=file1_sha,
            if_none_match="*",
        )
        assert res1["sha256"] == file1_sha
        assert storage_service.object_exists("official-models", file1_official_key)
        assert not storage_service.object_exists("official-models", file2_official_key)

        # File 2 fails (e.g. simulated network abort before upload)
        # Target now has partial promotion state: file1 exists, file2 does not.

        # 3. Retry promotion (resumable recovery):
        # File 1 already exists with matching SHA-256 -> must NOT hit 412, should be safely resumed/skipped!
        retry_res1 = storage_service.promote_object(
            source_bucket="platform-artifacts",
            source_key=file1_staging_key,
            target_bucket="official-models",
            target_key=file1_official_key,
            expected_sha256=file1_sha,
            if_none_match="*",
        )
        assert retry_res1.get("resumed") is True
        assert retry_res1["sha256"] == file1_sha

        # File 2 now proceeds to upload
        res2 = storage_service.promote_object(
            source_bucket="platform-artifacts",
            source_key=file2_staging_key,
            target_bucket="official-models",
            target_key=file2_official_key,
            expected_sha256=file2_sha,
            if_none_match="*",
        )
        assert res2["sha256"] == file2_sha
        assert storage_service.object_exists("official-models", file2_official_key)

        # 4. Target with NON-MATCHING checksum must halt release and raise ImmutabilityViolationError
        # Put a conflicting object at a new target key
        publisher_client.put_object(
            Bucket="official-models",
            Key=conflict_key,
            Body=b"existing-different-official-content",
            Metadata={"sha256": hashlib.sha256(b"existing-different-official-content").hexdigest()},
        )

        with pytest.raises(ImmutabilityViolationError) as exc_conflict:
            storage_service.promote_object(
                source_bucket="platform-artifacts",
                source_key=file1_staging_key,
                target_bucket="official-models",
                target_key=conflict_key,
                expected_sha256=file1_sha,
                if_none_match="*",
            )
        assert "non-matching checksum" in str(exc_conflict.value).lower() or "already exists" in str(exc_conflict.value).lower()

        # 5. Staging source modification after promotion must NOT be masked:
        # If the staging source file is modified, resumable recovery must reject it
        storage_service.upload_file(
            bucket="platform-artifacts",
            key=file1_staging_key,
            file_stream=io.BytesIO(b"tampered-staging-bytes-differing-from-target"),
            expected_sha256=hashlib.sha256(b"tampered-staging-bytes-differing-from-target").hexdigest(),
        )
        with pytest.raises(ImmutabilityViolationError) as exc_tamper:
            storage_service.promote_object(
                source_bucket="platform-artifacts",
                source_key=file1_staging_key,
                target_bucket="official-models",
                target_key=file1_official_key,
                expected_sha256=file1_sha,
                if_none_match="*",
            )
        assert "checksum mismatch" in str(exc_tamper.value).lower()
    finally:
        live_client.delete_object(Bucket="official-models", Key=file1_official_key)
        live_client.delete_object(Bucket="official-models", Key=file2_official_key)
        live_client.delete_object(Bucket="official-models", Key=conflict_key)
        platform_client.delete_object(Bucket="platform-artifacts", Key=file1_staging_key)
        platform_client.delete_object(Bucket="platform-artifacts", Key=file2_staging_key)



@pytest.mark.asyncio
async def test_gate_api_endpoint_promotion_state_transition(live_config, platform_client, publisher_client, live_client):
    """Gate 10: Test actual API endpoint PATCH /model-versions/{id}/state promoting staging artifacts to RELEASED."""
    from collections.abc import AsyncGenerator

    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from services.platform_api.src.api.deps import get_storage_service
    from services.platform_api.src.core.db import get_db_session
    from services.platform_api.src.main import app
    from services.platform_api.src.models.base import Base
    from services.platform_api.src.models.enums import UserRole
    from services.platform_api.src.models.project import Project
    from services.platform_api.src.models.team import Team, TeamMember
    from services.platform_api.src.models.user import User
    from services.platform_api.src.services.storage_service import S3Storage, StorageService

    # Setup live storage service pointing to RustFS
    live_storage_provider = S3Storage(
        endpoint_url=live_config["LIVE_STORAGE_ENDPOINT"],
        access_key_id=os.getenv("LIVE_PLATFORM_ACCESS_KEY", "platform_user"),
        secret_access_key=os.getenv("LIVE_PLATFORM_SECRET_KEY", "platform_secret_123"),
        publisher_access_key_id=os.getenv("LIVE_PUBLISHER_ACCESS_KEY", "publisher_user"),
        publisher_secret_access_key=os.getenv("LIVE_PUBLISHER_SECRET_KEY", "publisher_secret_123"),
        s3_client=platform_client,
        publisher_client=publisher_client,
    )
    live_storage_service = StorageService(provider=live_storage_provider)

    # In-memory test db for the test API instance
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:
        admin_user = User(
            id=uuid.uuid4(),
            username="admin_live",
            email="admin_live@platform.internal",
            full_name="Live Admin",
            role=UserRole.ADMIN,
        )
        team = Team(id=uuid.uuid4(), name="Release Live Team")
        project = Project(id=uuid.uuid4(), team_id=team.id, name="live-proj", created_by=admin_user.id)
        member = TeamMember(team_id=team.id, user_id=admin_user.id, role="OWNER")
        session.add_all([admin_user, team, project, member])
        await session.commit()

        # Upload a real model weights file to staging bucket on RustFS
        model_name = f"api-gate-model-{uuid.uuid4().hex[:6]}"
        v_tag = "1.0.0"
        weights_bytes = b"real-weights-content-for-api-gate-promotion"
        weights_sha = hashlib.sha256(weights_bytes).hexdigest()
        staging_rel = f"models/staging/{model_name}/{v_tag}/model.safetensors"
        official_rel = f"{model_name}/{v_tag}/model.safetensors"

        live_storage_service.upload_file(
            bucket="platform-artifacts",
            key=staging_rel,
            file_stream=io.BytesIO(weights_bytes),
            expected_sha256=weights_sha,
        )
        assert live_storage_service.object_exists("platform-artifacts", staging_rel)

        async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
            async with session_factory() as s:
                try:
                    yield s
                    await s.commit()
                except Exception:
                    await s.rollback()
                    raise

        def override_get_storage() -> StorageService:
            return live_storage_service

        app.dependency_overrides[get_db_session] = override_get_db
        app.dependency_overrides[get_storage_service] = override_get_storage

        try:
            transport = ASGITransport(app=app)
            headers = {"X-User-ID": str(admin_user.id)}
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                # 1. Create model
                m_res = await client.post(
                    "/api/v1/models",
                    json={
                        "project_id": str(project.id),
                        "name": model_name,
                        "framework": "PyTorch",
                        "architecture": "LLaMA-3",
                    },
                    headers=headers,
                )
                assert m_res.status_code == 201
                model_id = m_res.json()["id"]

                # 2. Create model version pointing to staging
                v_res = await client.post(
                    f"/api/v1/models/{model_id}/versions",
                    json={
                        "version_tag": v_tag,
                        "storage_uri": f"s3://platform-artifacts/{staging_rel}",
                        "weights_checksum_sha256": weights_sha,
                        "size_bytes": len(weights_bytes),
                        "metadata": {
                            "files": [
                                {
                                    "path": "model.safetensors",
                                    "size_bytes": len(weights_bytes),
                                    "sha256": weights_sha,
                                }
                            ]
                        },
                    },
                    headers=headers,
                )
                assert v_res.status_code == 201
                v_id = v_res.json()["id"]

                # Attach passed evaluation before requesting approval
                ds_res = await client.post(
                    "/api/v1/datasets",
                    json={
                        "project_id": str(project.id),
                        "name": f"eval-ds-{uuid.uuid4().hex[:6]}",
                        "format": "parquet",
                    },
                    headers=headers,
                )
                assert ds_res.status_code == 201
                ds_id = ds_res.json()["id"]

                dsv_res = await client.post(
                    f"/api/v1/datasets/{ds_id}/versions",
                    json={
                        "version_tag": "1.0.0",
                        "storage_uri": "s3://datasets/eval/1.0.0/",
                        "checksum_sha256": "e" * 64,
                        "size_bytes": 1000,
                    },
                    headers=headers,
                )
                assert dsv_res.status_code == 201
                dsv_id = dsv_res.json()["id"]

                eval_res = await client.post(
                    "/api/v1/evaluations",
                    json={
                        "model_version_id": str(v_id),
                        "eval_dataset_version_id": str(dsv_id),
                        "eval_type": "benchmark",
                        "metrics": {"acc": 0.95},
                        "thresholds": {"acc": 0.90},
                    },
                    headers=headers,
                )
                assert eval_res.status_code == 201

                # 3. Step through lifecycle to APPROVED
                s1 = await client.patch(f"/api/v1/model-versions/{v_id}/state", json={"target_state": "TRAINED"}, headers=headers)
                assert s1.status_code == 200
                s2 = await client.patch(f"/api/v1/model-versions/{v_id}/state", json={"target_state": "EVALUATED"}, headers=headers)
                assert s2.status_code == 200
                s3 = await client.patch(f"/api/v1/model-versions/{v_id}/state", json={"target_state": "PENDING_APPROVAL"}, headers=headers)
                assert s3.status_code == 200
                s4 = await client.patch(f"/api/v1/model-versions/{v_id}/state", json={"target_state": "APPROVED"}, headers=headers)
                assert s4.status_code == 200

                # 4. Verify that transition to RELEASED without storage service is a fatal error
                app.dependency_overrides[get_storage_service] = lambda: None
                s_fail = await client.patch(f"/api/v1/model-versions/{v_id}/state", json={"target_state": "RELEASED"}, headers=headers)
                assert s_fail.status_code in (400, 500)
                # Restore storage service
                app.dependency_overrides[get_storage_service] = override_get_storage

                # 5. Call real endpoint to promote to RELEASED
                s5 = await client.patch(f"/api/v1/model-versions/{v_id}/state", json={"target_state": "RELEASED", "reason": "Approved for live release"}, headers=headers)
                assert s5.status_code == 200
                assert s5.json()["lifecycle_state"] == "RELEASED"
                assert s5.json()["is_frozen"] is True

                # 6. Verify file is in official-models on RustFS
                assert live_storage_service.object_exists("official-models", official_rel)
                content = live_storage_service.download_file("official-models", official_rel)
                assert content == weights_bytes
        finally:
            app.dependency_overrides.clear()
            await engine.dispose()
            try:
                live_client.delete_object(Bucket="official-models", Key=official_rel)
                live_client.delete_object(Bucket="platform-artifacts", Key=staging_rel)
            except Exception:
                pass



