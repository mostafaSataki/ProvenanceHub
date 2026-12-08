"""Integration tests for S3/MinIO StorageService abstraction."""

import hashlib
import io
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from botocore.response import StreamingBody

from services.platform_api.src.core.config import Settings
from services.platform_api.src.core.exceptions import (
    BucketNotFoundError,
    BucketUnavailableError,
    ChecksumMismatchError,
    ObjectNotFoundError,
    StorageError,
)
from services.platform_api.src.services.storage_service import S3Storage, StorageService


class MockS3Client:
    """In-memory mock of boto3 S3 client for fast, deterministic integration tests."""

    def __init__(self, endpoint_url: str = "http://localhost:9000") -> None:
        self.endpoint_url = endpoint_url
        self.buckets: dict[str, dict[str, dict[str, Any]]] = {}
        self.active_multiparts: dict[str, dict[str, Any]] = {}
        self.aborted_multiparts: list[str] = []

    def head_bucket(self, Bucket: str) -> dict[str, Any]:
        if Bucket not in self.buckets:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "NoSuchBucket"}},
                "HeadBucket",
            )
        return {}

    def create_bucket(self, Bucket: str) -> dict[str, Any]:
        if Bucket not in self.buckets:
            self.buckets[Bucket] = {}
        return {}

    def list_buckets(self) -> dict[str, Any]:
        return {"Buckets": [{"Name": b} for b in self.buckets.keys()]}

    def list_objects_v2(
        self, Bucket: str, Prefix: str = "", Delimiter: str = ""
    ) -> dict[str, Any]:
        if Bucket not in self.buckets:
            raise ClientError(
                {"Error": {"Code": "NoSuchBucket", "Message": "Bucket does not exist"}},
                "ListObjectsV2",
            )
        contents = []
        common_prefixes: set[str] = set()
        for key, item in self.buckets[Bucket].items():
            if not key.startswith(Prefix):
                continue
            suffix = key[len(Prefix):]
            if Delimiter and Delimiter in suffix:
                folder_part = suffix.split(Delimiter)[0] + Delimiter
                common_prefixes.add(Prefix + folder_part)
            else:
                contents.append(
                    {
                        "Key": key,
                        "Size": len(item["data"]),
                        "LastModified": datetime.now(UTC),
                        "ETag": item["ETag"],
                    }
                )
        return {
            "Contents": contents,
            "CommonPrefixes": [{"Prefix": cp} for cp in sorted(common_prefixes)],
            "KeyCount": len(contents) + len(common_prefixes),
        }

    def put_object(
        self,
        Bucket: str,
        Key: str,
        Body: Any,
        ContentType: str = "application/octet-stream",
        Metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if Bucket not in self.buckets:
            raise ClientError(
                {
                    "Error": {
                        "Code": "NoSuchBucket",
                        "Message": "The specified bucket does not exist",
                    }
                },
                "PutObject",
            )
        if isinstance(Body, bytes):
            data = Body
        elif hasattr(Body, "read"):
            data = Body.read()
        else:
            data = bytes(Body)

        etag = hashlib.md5(data).hexdigest()
        self.buckets[Bucket][Key] = {
            "data": data,
            "ContentType": ContentType,
            "Metadata": Metadata or {},
            "ETag": etag,
            "ContentLength": len(data),
        }
        return {"ETag": etag}

    def create_multipart_upload(
        self,
        Bucket: str,
        Key: str,
        ContentType: str = "application/octet-stream",
        Metadata: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        if Bucket not in self.buckets:
            raise ClientError(
                {"Error": {"Code": "NoSuchBucket", "Message": "The specified bucket does not exist"}},
                "CreateMultipartUpload",
            )
        upload_id = f"mp-upload-{len(self.active_multiparts) + 1}"
        self.active_multiparts[upload_id] = {
            "Bucket": Bucket,
            "Key": Key,
            "ContentType": ContentType,
            "Metadata": Metadata or {},
            "parts": {},
        }
        return {"UploadId": upload_id}

    def upload_part(
        self,
        Bucket: str,
        Key: str,
        UploadId: str,
        PartNumber: int,
        Body: Any,
    ) -> dict[str, Any]:
        if UploadId not in self.active_multiparts:
            raise ClientError(
                {"Error": {"Code": "NoSuchUpload", "Message": "The specified multipart upload does not exist"}},
                "UploadPart",
            )
        if isinstance(Body, bytes):
            data = Body
        elif hasattr(Body, "read"):
            data = Body.read()
        else:
            data = bytes(Body)

        etag = f'"{hashlib.md5(data).hexdigest()}"'
        self.active_multiparts[UploadId]["parts"][PartNumber] = (etag, data)
        return {"ETag": etag}

    def complete_multipart_upload(
        self,
        Bucket: str,
        Key: str,
        UploadId: str,
        MultipartUpload: dict[str, Any],
    ) -> dict[str, Any]:
        if UploadId not in self.active_multiparts:
            raise ClientError(
                {"Error": {"Code": "NoSuchUpload", "Message": "The specified multipart upload does not exist"}},
                "CompleteMultipartUpload",
            )
        upload_info = self.active_multiparts.pop(UploadId)
        sorted_parts = sorted(MultipartUpload.get("Parts", []), key=lambda p: p["PartNumber"])
        full_data = bytearray()
        for p in sorted_parts:
            part_num = p["PartNumber"]
            _, part_data = upload_info["parts"][part_num]
            full_data.extend(part_data)

        combined_bytes = bytes(full_data)
        etag = f'"{hashlib.md5(combined_bytes).hexdigest()}-{len(sorted_parts)}"'
        self.buckets[Bucket][Key] = {
            "data": combined_bytes,
            "ContentType": upload_info["ContentType"],
            "Metadata": upload_info["Metadata"],
            "ETag": etag,
            "ContentLength": len(combined_bytes),
        }
        return {"ETag": etag, "Bucket": Bucket, "Key": Key}

    def abort_multipart_upload(
        self,
        Bucket: str,
        Key: str,
        UploadId: str,
    ) -> dict[str, Any]:
        if UploadId in self.active_multiparts:
            del self.active_multiparts[UploadId]
        self.aborted_multiparts.append(UploadId)
        return {}

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        if Bucket not in self.buckets:
            raise ClientError(
                {"Error": {"Code": "NoSuchBucket", "Message": "Bucket does not exist"}},
                "GetObject",
            )
        if Key not in self.buckets[Bucket]:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist"}},
                "GetObject",
            )
        item = self.buckets[Bucket][Key]
        raw_io = io.BytesIO(item["data"])
        return {
            "Body": StreamingBody(raw_io, len(item["data"])),
            "ContentType": item["ContentType"],
            "ContentLength": item["ContentLength"],
            "Metadata": item["Metadata"],
            "ETag": item["ETag"],
        }

    def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        if Bucket not in self.buckets:
            raise ClientError(
                {"Error": {"Code": "NoSuchBucket", "Message": "Bucket does not exist"}},
                "HeadObject",
            )
        if Key not in self.buckets[Bucket]:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not Found"}},
                "HeadObject",
            )
        item = self.buckets[Bucket][Key]
        return {
            "ContentLength": item["ContentLength"],
            "ContentType": item["ContentType"],
            "Metadata": item["Metadata"],
            "ETag": item["ETag"],
        }

    def delete_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        if Bucket in self.buckets and Key in self.buckets[Bucket]:
            del self.buckets[Bucket][Key]
        return {}

    def generate_presigned_url(
        self, ClientMethod: str, Params: dict[str, Any], ExpiresIn: int = 3600
    ) -> str:
        bucket = Params.get("Bucket", "")
        key = Params.get("Key", "")
        return f"{self.endpoint_url}/{bucket}/{key}?method={ClientMethod}&expires={ExpiresIn}"


@pytest.fixture
def mock_s3() -> MockS3Client:
    """Fixture providing initialized mock S3 client with standard buckets."""
    client = MockS3Client()
    client.create_bucket("platform-artifacts")
    client.create_bucket("datasets")
    client.create_bucket("official-models")
    client.create_bucket("evaluations")
    client.create_bucket("mlflow-artifacts")
    return client


@pytest.fixture
def storage(mock_s3: MockS3Client) -> StorageService:
    """StorageService instance backed by mock S3."""
    return StorageService(s3_client=mock_s3)


def test_credentials_loaded_from_settings():
    """Verify credentials and endpoint are loaded exclusively from Settings (NFR-001)."""
    custom_settings = Settings(
        S3_ENDPOINT_URL="http://minio.corp.internal:9000",
        S3_ACCESS_KEY_ID="custom_key",
        S3_SECRET_ACCESS_KEY="custom_secret",
        S3_REGION="eu-central-1",
        S3_SECURE=True,
    )
    with patch(
        "services.platform_api.src.services.storage_service.get_settings",
        return_value=custom_settings,
    ):
        srv = StorageService()
        assert srv.endpoint_url == "http://minio.corp.internal:9000"
        assert srv.access_key_id == "custom_key"
        assert srv.secret_access_key == "custom_secret"
        assert srv.region_name == "eu-central-1"
        assert srv.secure is True


def test_calculate_sha256(storage: StorageService):
    """Test chunked SHA-256 computation on bytes and file streams."""
    # 1. Byte calculation
    data = b"Enterprise Air-Gapped AI Platform"
    expected = hashlib.sha256(data).hexdigest()
    assert storage.calculate_sha256(data) == expected

    # 2. Large chunked stream calculation (>64KB chunk size)
    large_data = b"0123456789ABCDEF" * 10000  # 160 KB
    large_stream = io.BytesIO(large_data)
    expected_large = hashlib.sha256(large_data).hexdigest()

    computed_large = storage.calculate_sha256(large_stream)
    assert computed_large == expected_large
    # Verify stream is rewound to initial position
    assert large_stream.tell() == 0


def test_ensure_buckets_exist(storage: StorageService, mock_s3: MockS3Client):
    """Test bucket creation and idempotence."""
    # Clear buckets
    mock_s3.buckets.clear()

    # ensure_buckets_exist should create standard buckets
    created = storage.ensure_buckets_exist()
    assert len(created) == len(storage.standard_buckets)
    for b in storage.standard_buckets:
        assert b in mock_s3.buckets

    # Second call should be idempotent
    second_call = storage.ensure_buckets_exist()
    assert len(second_call) == len(storage.standard_buckets)


def test_upload_and_download_file(storage: StorageService):
    """Test uploading file stream and downloading it back."""
    payload = b'{"model": "qwen2.5", "weights": [0.12, 0.45]}'
    stream = io.BytesIO(payload)
    key = "weights/model.bin"
    bucket = "official-models"

    result = storage.upload_file(
        bucket=bucket,
        key=key,
        file_stream=stream,
        content_type="application/octet-stream",
    )

    assert result["bucket"] == bucket
    assert result["key"] == key
    assert result["uri"] == f"s3://{bucket}/{key}"
    assert result["size_bytes"] == len(payload)
    assert result["sha256"] == hashlib.sha256(payload).hexdigest()

    # Download
    downloaded = storage.download_file(bucket=bucket, key=key)
    assert downloaded == payload


def test_upload_with_expected_sha256(storage: StorageService):
    """Test upload succeeds with matching checksum and raises ChecksumMismatchError on mismatch."""
    payload = b"Training dataset chunk 001"
    correct_hash = hashlib.sha256(payload).hexdigest()
    bad_hash = "0" * 64
    bucket = "datasets"
    key = "v1/chunk0.parquet"

    # Success with correct hash
    res = storage.upload_file(
        bucket=bucket,
        key=key,
        file_stream=io.BytesIO(payload),
        expected_sha256=correct_hash,
    )
    assert res["sha256"] == correct_hash

    # Failure with mismatch
    with pytest.raises(ChecksumMismatchError) as exc_info:
        storage.upload_file(
            bucket=bucket,
            key="v1/chunk_bad.parquet",
            file_stream=io.BytesIO(payload),
            expected_sha256=bad_hash,
        )
    assert "Checksum mismatch" in str(exc_info.value)


def test_object_exists_and_metadata(storage: StorageService):
    """Test object_exists and get_object_metadata."""
    bucket = "platform-artifacts"
    key = "configs/train.json"
    payload = b'{"epochs": 3, "lr": 0.001}'

    assert storage.object_exists(bucket, key) is False

    storage.upload_file(
        bucket=bucket, key=key, file_stream=payload, content_type="application/json"
    )

    assert storage.object_exists(bucket, key) is True

    meta = storage.get_object_metadata(bucket, key)
    assert meta["bucket"] == bucket
    assert meta["key"] == key
    assert meta["size_bytes"] == len(payload)
    assert meta["content_type"] == "application/json"
    assert meta["sha256"] == hashlib.sha256(payload).hexdigest()


def test_delete_object(storage: StorageService):
    """Test deleting an object from bucket."""
    bucket = "evaluations"
    key = "reports/eval.json"
    storage.upload_file(bucket=bucket, key=key, file_stream=b"{}")
    assert storage.object_exists(bucket, key) is True

    storage.delete_object(bucket=bucket, key=key)
    assert storage.object_exists(bucket, key) is False


def test_missing_object_error_handling(storage: StorageService):
    """Test ObjectNotFoundError on missing object."""
    with pytest.raises(ObjectNotFoundError):
        storage.download_file("official-models", "missing.bin")

    with pytest.raises(ObjectNotFoundError):
        storage.get_object_metadata("official-models", "missing.bin")


def test_missing_bucket_error_handling(storage: StorageService):
    """Test BucketNotFoundError on missing bucket."""
    with pytest.raises(BucketNotFoundError):
        storage.upload_file("nonexistent-bucket", "key.bin", b"data")

    with pytest.raises(BucketNotFoundError):
        storage.download_file("nonexistent-bucket", "key.bin")

    with pytest.raises(BucketNotFoundError):
        storage.object_exists("nonexistent-bucket", "key.bin")


def test_unreachable_endpoint_error_handling():
    """Test BucketUnavailableError when S3 endpoint is down."""

    class FailingS3Client:
        def head_bucket(self, **kwargs):
            raise EndpointConnectionError(endpoint_url="http://bad-host:9000")

        def put_object(self, **kwargs):
            raise EndpointConnectionError(endpoint_url="http://bad-host:9000")

        def get_object(self, **kwargs):
            raise EndpointConnectionError(endpoint_url="http://bad-host:9000")

        def head_object(self, **kwargs):
            raise EndpointConnectionError(endpoint_url="http://bad-host:9000")

        def delete_object(self, **kwargs):
            raise EndpointConnectionError(endpoint_url="http://bad-host:9000")

    failing_service = StorageService(s3_client=FailingS3Client())

    with pytest.raises(BucketUnavailableError):
        failing_service.ensure_buckets_exist(["bucket"])

    with pytest.raises(BucketUnavailableError):
        failing_service.upload_file("bucket", "key", b"data")

    with pytest.raises(BucketUnavailableError):
        failing_service.download_file("bucket", "key")

    with pytest.raises(BucketUnavailableError):
        failing_service.object_exists("bucket", "key")

    with pytest.raises(BucketUnavailableError):
        failing_service.delete_object("bucket", "key")


def test_presigned_urls(storage: StorageService):
    """Test generation of presigned GET and PUT URLs."""
    get_url = storage.generate_presigned_get("datasets", "corpus.parquet", expires_in=1800)
    assert "datasets/corpus.parquet" in get_url
    assert "method=get_object" in get_url
    assert "expires=1800" in get_url

    put_url = storage.generate_presigned_put(
        "official-models", "model.safetensors", expires_in=7200
    )
    assert "official-models/model.safetensors" in put_url
    assert "method=put_object" in put_url
    assert "expires=7200" in put_url


def test_download_stream(storage: StorageService):
    """Test streaming download of an object."""
    payload = b"Streaming content line 1\nStreaming content line 2"
    storage.upload_file("datasets", "stream.txt", payload)

    stream_body = storage.download_stream("datasets", "stream.txt")
    read_content = stream_body.read()
    assert read_content == payload


def test_storage_list_buckets_and_objects(storage: StorageService):
    """Test listing buckets and objects with prefix/directory separation."""
    buckets = storage.list_buckets()
    assert "official-models" in buckets
    assert "datasets" in buckets

    # Upload hierarchical artifacts
    storage.upload("official-models", "qwen/v1/model.safetensors", b"dummy weights v1")
    storage.upload("official-models", "qwen/v1/config.json", b"{}")
    storage.upload("official-models", "qwen/v2/model.safetensors", b"dummy weights v2")
    storage.upload("official-models", "root_notes.txt", b"top-level file")

    # List root prefix ""
    root_items = storage.list_objects("official-models", prefix="")
    names = [item["name"] for item in root_items]
    assert "qwen" in names
    assert "root_notes.txt" in names
    qwen_dir = next(item for item in root_items if item["name"] == "qwen")
    assert qwen_dir["is_directory"] is True
    assert qwen_dir["key"] == "qwen/"

    # List subfolder "qwen/"
    qwen_items = storage.list_objects("official-models", prefix="qwen/")
    qwen_dir_names = [item["name"] for item in qwen_items]
    assert "v1" in qwen_dir_names
    assert "v2" in qwen_dir_names

    # List leaf files "qwen/v1/"
    v1_items = storage.list_objects("official-models", prefix="qwen/v1/")
    v1_names = [item["name"] for item in v1_items]
    assert "model.safetensors" in v1_names
    assert "config.json" in v1_names
    model_file = next(item for item in v1_items if item["name"] == "model.safetensors")
    assert model_file["is_directory"] is False
    assert model_file["size_bytes"] == len(b"dummy weights v1")


def test_calculate_sha256_deterministic_vectors(storage: StorageService):
    """Test incremental streaming SHA-256 calculation against standard cryptographic vectors."""
    # 1. Known deterministic string "hello world"
    # echo -n "hello world" | sha256sum -> b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9
    storage.upload("datasets", "hello.txt", b"hello world")
    hello_digest = storage.calculate_sha256("datasets", "hello.txt", chunk_size=4)
    assert hello_digest == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

    # 2. Empty file
    # sha256("") -> e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
    storage.upload("datasets", "empty.bin", b"")
    empty_digest = storage.calculate_sha256("datasets", "empty.bin")
    assert empty_digest == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    # 3. Multi-chunk binary payload with chunk_size smaller than total payload
    binary_payload = b"A" * (128 * 1024) + b"B" * (128 * 1024)
    expected_hash = hashlib.sha256(binary_payload).hexdigest()
    storage.upload("official-models", "large_tensor.bin", binary_payload)
    chunked_digest = storage.calculate_sha256("official-models", "large_tensor.bin", chunk_size=32 * 1024)
    assert chunked_digest == expected_hash

    # 4. Verified object size
    assert storage.get_object_size("official-models", "large_tensor.bin") == len(binary_payload)


def test_path_traversal_detection(storage: StorageService):
    """Verify that path traversal attempts are rejected."""
    with pytest.raises(StorageError, match="path traversal or absolute path detected"):
        storage.list_objects("official-models", prefix="../secret")

    with pytest.raises(StorageError, match="path traversal or absolute path detected"):
        storage.get_object_metadata("official-models", key="../../etc/passwd")

    with pytest.raises(StorageError, match="path traversal or absolute path detected"):
        storage.calculate_sha256("official-models", key="/leading_slash/bad")


def test_s3_storage_direct_interface(mock_s3: MockS3Client):
    """Verify S3Storage concrete class implements StorageProvider directly."""
    s3_storage = S3Storage(s3_client=mock_s3)
    buckets = s3_storage.list_buckets()
    assert isinstance(buckets, list)

    s3_storage.upload("datasets", "test_file.dat", b"s3 direct test")
    assert s3_storage.object_exists("datasets", "test_file.dat") is True
    assert s3_storage.get_object_size("datasets", "test_file.dat") == len(b"s3 direct test")

    meta = s3_storage.get_object_metadata("datasets", "test_file.dat")
    assert meta["bucket"] == "datasets"
    assert meta["key"] == "test_file.dat"

    assert s3_storage.delete("datasets", "test_file.dat") is True
    assert s3_storage.object_exists("datasets", "test_file.dat") is False


def test_signing_hostname_public_endpoint(mock_s3: MockS3Client):
    """Verify presigned URLs use S3_PUBLIC_ENDPOINT_URL rather than internal endpoint."""
    internal_endpoint = "http://rustfs:9000"
    public_endpoint = "https://s3-public.example.com"

    mock_s3.endpoint_url = internal_endpoint
    mock_presign = MockS3Client(endpoint_url=public_endpoint)

    service = StorageService(
        endpoint_url=internal_endpoint,
        public_endpoint_url=public_endpoint,
        s3_client=mock_s3,
        presign_client=mock_presign,
    )

    get_url = service.generate_presigned_get("datasets", "dataset.csv")
    put_url = service.generate_presigned_put("datasets", "dataset.csv")

    assert get_url.startswith("https://s3-public.example.com/datasets/dataset.csv")
    assert put_url.startswith("https://s3-public.example.com/datasets/dataset.csv")
    assert "rustfs:9000" not in get_url
    assert "rustfs:9000" not in put_url


def test_missing_sha256_metadata_handling(storage: StorageService, mock_s3: MockS3Client):
    """Verify that objects without sha256 in user metadata return None for sha256 (no ETag fallback),
    while calculate_sha256 computes the real cryptographic SHA-256."""
    payload = b"raw data without preset sha256"
    expected_sha256 = hashlib.sha256(payload).hexdigest()

    # Put object directly without metadata
    mock_s3.put_object("datasets", "raw_file.bin", payload, Metadata={})

    # get_object_metadata must return sha256 as None (NOT ETag)
    meta = storage.get_object_metadata("datasets", "raw_file.bin")
    assert meta["sha256"] is None
    assert meta["etag"] is not None
    assert meta["etag"] != expected_sha256

    # calculate_sha256 must calculate the actual real SHA-256
    computed = storage.calculate_sha256("datasets", "raw_file.bin")
    assert computed == expected_sha256


def test_multipart_upload_and_failure_cleanup(mock_s3: MockS3Client):
    """Verify that objects >= 8MB use multipart upload, and errors trigger abort_multipart_upload."""
    storage = StorageService(s3_client=mock_s3)
    large_size = 9 * 1024 * 1024  # 9 MB (> 8 MB threshold)
    large_payload = b"X" * large_size
    expected_sha256 = hashlib.sha256(large_payload).hexdigest()

    # 1. Successful multipart upload
    res = storage.upload("official-models", "large_weights.bin", large_payload)
    assert res["size_bytes"] == large_size
    assert res["sha256"] == expected_sha256
    assert storage.object_exists("official-models", "large_weights.bin")
    assert len(mock_s3.aborted_multiparts) == 0

    # 2. Simulated failure during upload_part
    def failing_upload_part(*args, **kwargs):
        raise ClientError({"Error": {"Code": "InternalError", "Message": "Simulated disk failure"}}, "UploadPart")

    mock_s3.upload_part = failing_upload_part

    with pytest.raises(StorageError, match="Multipart upload failed"):
        storage.upload("official-models", "fail_weights.bin", large_payload)

    # Abort multipart should have been triggered
    assert len(mock_s3.aborted_multiparts) > 0


def test_non_seekable_stream_upload(storage: StorageService):
    """Verify that non-seekable streams (generators / pipelines) are uploaded with bounded spooling."""
    data = b"streamed line 1\nstreamed line 2\nstreamed line 3\n"
    expected_sha256 = hashlib.sha256(data).hexdigest()

    class NonSeekableStream:
        def __init__(self, content: bytes):
            self.content = io.BytesIO(content)

        def read(self, size: int = -1) -> bytes:
            return self.content.read(size)

        def seek(self, offset: int, whence: int = 0) -> int:
            raise io.UnsupportedOperation("Stream is not seekable")

        def tell(self) -> int:
            raise io.UnsupportedOperation("Stream does not support tell")

    stream = NonSeekableStream(data)
    res = storage.upload("datasets", "streamed.txt", stream)

    assert res["sha256"] == expected_sha256
    assert res["size_bytes"] == len(data)

    retrieved = storage.get_object_stream("datasets", "streamed.txt").read()
    assert retrieved == data


def test_s3_storage_and_alias_interface(mock_s3: MockS3Client):
    """Verify S3Storage class, retirement of MinIOStorage alias, and client property."""
    import services.platform_api.src.services.storage_service as mod
    from services.platform_api.src.services.storage_service import S3Storage

    assert not hasattr(mod, "MinIOStorage"), "MinIOStorage alias must be retired and not exported"

    s3_inst = S3Storage(s3_client=mock_s3)
    assert s3_inst.client is mock_s3

    service = StorageService(provider=s3_inst)
    assert service.client is mock_s3
    assert service.backend is s3_inst


def test_signing_hostname_public_endpoint_from_settings(mock_s3: MockS3Client):
    """Verify that when S3_PUBLIC_ENDPOINT_URL is configured in Settings and only s3_client is injected,
    the presign client does NOT reuse s3_client and instead targets the public endpoint."""
    with patch("services.platform_api.src.services.storage_service.get_settings") as mock_settings:
        mock_settings.return_value = Settings(
            S3_ENDPOINT_URL="http://rustfs-internal:9000",
            S3_PUBLIC_ENDPOINT_URL="https://s3.external-public.com",
            S3_ACCESS_KEY_ID="test_key",
            S3_SECRET_ACCESS_KEY="test_secret",
            S3_STORAGE_PROVIDER="rustfs",
        )
        service = StorageService(s3_client=mock_s3)
        assert service.public_endpoint_url == "https://s3.external-public.com"
        assert service.presign_client is not mock_s3
        assert getattr(service.presign_client.meta, "endpoint_url", "") == "https://s3.external-public.com"


def test_stream_read_error_not_swallowed_as_non_seekable(storage: StorageService):
    """Verify that an I/O error during read() on a seekable stream raises immediately and is not swallowed."""
    class FailingReadStream:
        def __init__(self):
            self.pos = 0

        def seek(self, offset: int, whence: int = 0) -> int:
            if whence == io.SEEK_END:
                return 100
            self.pos = offset
            return self.pos

        def tell(self) -> int:
            return 100

        def read(self, size: int = -1) -> bytes:
            raise OSError("Simulated hardware I/O read failure")

    stream = FailingReadStream()
    with pytest.raises(OSError, match="Simulated hardware I/O read failure"):
        storage.upload("datasets", "corrupt.bin", stream)


def test_s3_storage_rejects_identical_publisher_credentials():
    """Verify S3Storage refuses to initialize if publisher credentials match ordinary credentials."""
    with pytest.raises(ValueError, match="Publisher credentials cannot be identical"):
        S3Storage(
            endpoint_url="http://rustfs:9000",
            access_key_id="same_user",
            secret_access_key="same_secret",
            publisher_access_key_id="same_user",
            publisher_secret_access_key="same_secret",
        )


def test_s3_storage_rejects_reusing_s3_client_as_publisher_client(mock_s3: MockS3Client):
    """Verify S3Storage refuses to reuse s3_client as publisher_client."""
    with pytest.raises(ValueError, match="Publisher client cannot be the same instance"):
        S3Storage(
            endpoint_url="http://rustfs:9000",
            access_key_id="ordinary_user",
            secret_access_key="ordinary_secret",
            s3_client=mock_s3,
            publisher_client=mock_s3,
        )


def test_s3_storage_upload_fails_fatally_without_publisher_when_requested(mock_s3: MockS3Client):
    """Verify uploading with use_publisher=True raises StorageError when publisher identity is absent."""
    backend = S3Storage(
        endpoint_url="http://rustfs:9000",
        access_key_id="ordinary_user",
        secret_access_key="ordinary_secret",
        s3_client=mock_s3,
        publisher_client=None,
    )
    assert backend.publisher_client is None
    with pytest.raises(StorageError, match="Publisher identity is not configured"):
        backend.upload(
            bucket="official-models",
            key="model.bin",
            file_stream=b"dummy",
            use_publisher=True,
        )




