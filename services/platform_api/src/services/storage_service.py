"""Generic S3 / RustFS Object Storage Service abstraction."""

import abc
import hashlib
import io
import logging
import tempfile
from collections.abc import Sequence
from datetime import datetime
from typing import Any, BinaryIO, cast

logger = logging.getLogger(__name__)

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError, EndpointConnectionError
from botocore.exceptions import ConnectionError as BotoConnectionError

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import (
    BucketNotFoundError,
    BucketUnavailableError,
    ChecksumMismatchError,
    ImmutabilityViolationError,
    ObjectNotFoundError,
    StorageError,
)

CHUNK_SIZE = 64 * 1024  # 64 KB default chunk for in-memory stream hashing
MULTIPART_THRESHOLD = 8 * 1024 * 1024  # 8 MB threshold to trigger multipart upload
MULTIPART_CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB chunk size for multipart upload
SPOOL_MAX_SIZE = 16 * 1024 * 1024  # 16 MB max in-memory spool before writing to temp disk


class StorageProvider(abc.ABC):
    """Abstract interface for object storage providers."""

    @abc.abstractmethod
    def list_buckets(self) -> list[str]:
        """List all available storage buckets."""

    @abc.abstractmethod
    def list_objects(
        self, bucket: str, prefix: str = "", delimiter: str = "/"
    ) -> list[dict[str, Any]]:
        """List objects and prefixes/directories within a bucket."""

    @abc.abstractmethod
    def get_object_metadata(self, bucket: str, key: str) -> dict[str, Any]:
        """Retrieve metadata, size, content type, and hash for an object."""

    @abc.abstractmethod
    def get_object_stream(self, bucket: str, key: str) -> Any:
        """Return a readable streaming body for an object."""

    @abc.abstractmethod
    def object_exists(self, bucket: str, key: str) -> bool:
        """Check whether an object exists in a bucket."""

    @abc.abstractmethod
    def get_object_size(self, bucket: str, key: str) -> int:
        """Get object size in bytes."""

    @abc.abstractmethod
    def calculate_sha256(self, bucket: str, key: str, chunk_size: int | None = None) -> str:
        """Compute SHA-256 incrementally by streaming object content."""

    @abc.abstractmethod
    def upload(
        self,
        bucket: str,
        key: str,
        file_stream: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
        if_none_match: str | None = None,
        use_publisher: bool = False,
    ) -> dict[str, Any]:
        """Upload file stream or bytes to storage."""

    @abc.abstractmethod
    def delete(self, bucket: str, key: str) -> bool:
        """Delete an object from bucket."""


class S3Storage(StorageProvider):
    """Generic S3 / RustFS implementation of StorageProvider with SigV4 and path-style addressing."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        public_endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region_name: str | None = None,
        secure: bool | None = None,
        s3_client: Any | None = None,
        presign_client: Any | None = None,
        publisher_client: Any | None = None,
        publisher_access_key_id: str | None = None,
        publisher_secret_access_key: str | None = None,
    ) -> None:
        settings = get_settings()
        self.endpoint_url = endpoint_url or settings.S3_ENDPOINT_URL
        self.public_endpoint_url = (
            public_endpoint_url
            or getattr(settings, "S3_PUBLIC_ENDPOINT_URL", None)
            or self.endpoint_url
        )
        self.access_key_id = access_key_id if access_key_id is not None else settings.S3_ACCESS_KEY_ID
        self.secret_access_key = secret_access_key if secret_access_key is not None else settings.S3_SECRET_ACCESS_KEY
        self.region_name = region_name or settings.S3_REGION
        self.secure = secure if secure is not None else settings.S3_SECURE

        self.standard_buckets = [
            settings.S3_BUCKET_PLATFORM_ARTIFACTS,
            settings.S3_BUCKET_DATASETS,
            settings.S3_BUCKET_OFFICIAL_MODELS,
            settings.S3_BUCKET_EVALUATIONS,
            settings.S3_BUCKET_MLFLOW_ARTIFACTS,
        ]

        if s3_client is not None:
            self.s3_client = s3_client
        else:
            self.s3_client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                region_name=self.region_name,
                use_ssl=self.secure,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                ),
            )

        if publisher_client is not None:
            if publisher_client is self.s3_client:
                raise ValueError(
                    "Publisher client cannot be the same instance as ordinary S3 client. "
                    "Strict identity separation is required."
                )
            self.publisher_client = publisher_client
        else:
            pub_access_key = publisher_access_key_id or getattr(settings, "S3_PUBLISHER_ACCESS_KEY_ID", "")
            pub_secret_key = publisher_secret_access_key or getattr(settings, "S3_PUBLISHER_SECRET_ACCESS_KEY", "")
            if pub_access_key and pub_secret_key:
                if pub_access_key == self.access_key_id:
                    raise ValueError(
                        "Publisher credentials cannot be identical to ordinary storage credentials. "
                        "Strict identity separation is required."
                    )
                self.publisher_client = boto3.client(
                    "s3",
                    endpoint_url=self.endpoint_url,
                    aws_access_key_id=pub_access_key,
                    aws_secret_access_key=pub_secret_key,
                    region_name=self.region_name,
                    use_ssl=self.secure,
                    config=Config(
                        signature_version="s3v4",
                        s3={"addressing_style": "path"},
                    ),
                )
            else:
                self.publisher_client = None


        if presign_client is not None:
            self.presign_client = presign_client
        elif self.public_endpoint_url == self.endpoint_url and s3_client is not None:
            self.presign_client = s3_client
        else:
            self.presign_client = boto3.client(
                "s3",
                endpoint_url=self.public_endpoint_url,
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                region_name=self.region_name,
                use_ssl=self.secure,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                ),
            )

    @property
    def client(self) -> Any:
        """Alias for s3_client for compatibility with callers accessing .client directly."""
        return self.s3_client

    def _validate_key(self, key: str) -> None:
        """Validate key against path traversal attacks."""
        if not key:
            return
        if ".." in key or key.startswith("/"):
            raise StorageError(
                f"Invalid storage key '{key}': path traversal or absolute path detected."
            )

    def list_buckets(self) -> list[str]:
        """List buckets available on storage server."""
        try:
            response = self.s3_client.list_buckets()
            return [b["Name"] for b in response.get("Buckets", [])]
        except (EndpointConnectionError, BotoConnectionError) as exc:
            raise BucketUnavailableError(
                f"Storage endpoint {self.endpoint_url} is unreachable."
            ) from exc
        except ClientError as exc:
            raise StorageError(f"Failed to list buckets: {exc}") from exc

    def list_objects(
        self, bucket: str, prefix: str = "", delimiter: str = "/"
    ) -> list[dict[str, Any]]:
        """List objects and directory prefixes in the specified bucket."""
        self._validate_key(prefix)
        items: list[dict[str, Any]] = []

        try:
            paginator = getattr(self.s3_client, "get_paginator", None)
            if paginator is not None and hasattr(self.s3_client, "meta"):
                page_iterator = paginator("list_objects_v2").paginate(
                    Bucket=bucket, Prefix=prefix, Delimiter=delimiter
                )
                for page in page_iterator:
                    self._process_list_page(page, bucket, prefix, items)
            else:
                response = self.s3_client.list_objects_v2(
                    Bucket=bucket, Prefix=prefix, Delimiter=delimiter
                )
                self._process_list_page(response, bucket, prefix, items)

            return items
        except (EndpointConnectionError, BotoConnectionError) as exc:
            raise BucketUnavailableError(
                f"Storage endpoint {self.endpoint_url} is unreachable."
            ) from exc
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchBucket"):
                raise BucketNotFoundError(f"Bucket '{bucket}' does not exist.") from exc
            raise StorageError(f"Failed to list objects in bucket '{bucket}': {exc}") from exc

    def _process_list_page(
        self, page: dict[str, Any], bucket: str, prefix: str, items: list[dict[str, Any]]
    ) -> None:
        """Process page of list_objects_v2 response, populating directories and files."""
        # 1. Process directories (CommonPrefixes)
        for cp in page.get("CommonPrefixes", []):
            common_prefix = cp.get("Prefix", "")
            if not common_prefix:
                continue
            clean = common_prefix.rstrip("/")
            dir_name = clean.split("/")[-1] if "/" in clean else clean
            items.append(
                {
                    "name": dir_name,
                    "key": common_prefix,
                    "bucket": bucket,
                    "size_bytes": 0,
                    "is_directory": True,
                    "is_prefix": True,
                    "last_modified": None,
                }
            )

        # 2. Process objects (Contents)
        for obj in page.get("Contents", []):
            key = obj.get("Key", "")
            if not key or (key == prefix and key.endswith("/")):
                continue
            is_dir = key.endswith("/")
            clean = key.rstrip("/")
            file_name = clean.split("/")[-1] if "/" in clean else clean
            last_mod = obj.get("LastModified")
            last_mod_str = (
                last_mod.isoformat()
                if isinstance(last_mod, datetime)
                else (str(last_mod) if last_mod else None)
            )
            items.append(
                {
                    "name": file_name,
                    "key": key,
                    "bucket": bucket,
                    "size_bytes": 0 if is_dir else obj.get("Size", 0),
                    "is_directory": is_dir,
                    "is_prefix": is_dir,
                    "last_modified": last_mod_str,
                }
            )

    def get_object_metadata(self, bucket: str, key: str) -> dict[str, Any]:
        """Retrieve object metadata, size, content type, and SHA-256 (if present in metadata).

        Removes false ETag-as-SHA256 fallback: if SHA-256 metadata is missing,
        returns None for sha256 while preserving ETag separately.
        """
        self._validate_key(key)
        try:
            response = self.s3_client.head_object(Bucket=bucket, Key=key)
            metadata = response.get("Metadata", {})
            sha256_hash = metadata.get("sha256")  # No false fallback to ETag!
            etag = response.get("ETag", "").strip('"')
            last_mod = response.get("LastModified")
            last_mod_str = (
                last_mod.isoformat()
                if isinstance(last_mod, datetime)
                else (str(last_mod) if last_mod else None)
            )
            return {
                "bucket": bucket,
                "key": key,
                "size_bytes": response.get("ContentLength", 0),
                "content_type": response.get("ContentType", "application/octet-stream"),
                "sha256": sha256_hash,
                "etag": etag,
                "last_modified": last_mod_str,
                "metadata": metadata,
            }
        except (EndpointConnectionError, BotoConnectionError) as exc:
            raise BucketUnavailableError(
                f"Storage endpoint {self.endpoint_url} is unreachable."
            ) from exc
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchKey"):
                raise ObjectNotFoundError(
                    f"Object '{key}' not found in bucket '{bucket}'."
                ) from exc
            if error_code == "NoSuchBucket":
                raise BucketNotFoundError(f"Bucket '{bucket}' does not exist.") from exc
            raise StorageError(f"Failed to get metadata for '{key}': {exc}") from exc

    def get_object_stream(self, bucket: str, key: str) -> Any:
        """Return readable streaming body for an object."""
        self._validate_key(key)
        try:
            response = self.s3_client.get_object(Bucket=bucket, Key=key)
            return response["Body"]
        except (EndpointConnectionError, BotoConnectionError) as exc:
            raise BucketUnavailableError(
                f"Storage endpoint {self.endpoint_url} is unreachable."
            ) from exc
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchKey"):
                raise ObjectNotFoundError(
                    f"Object '{key}' not found in bucket '{bucket}'."
                ) from exc
            if error_code == "NoSuchBucket":
                raise BucketNotFoundError(f"Bucket '{bucket}' does not exist.") from exc
            raise StorageError(f"Failed to get stream for '{key}': {exc}") from exc

    def object_exists(self, bucket: str, key: str) -> bool:
        """Check whether object exists in bucket without fetching full content."""
        self._validate_key(key)
        try:
            self.s3_client.head_object(Bucket=bucket, Key=key)
            return True
        except (EndpointConnectionError, BotoConnectionError) as exc:
            raise BucketUnavailableError(
                f"Storage endpoint {self.endpoint_url} is unreachable."
            ) from exc
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchKey"):
                return False
            if error_code == "NoSuchBucket":
                raise BucketNotFoundError(f"Bucket '{bucket}' does not exist.") from exc
            return False

    def get_object_size(self, bucket: str, key: str) -> int:
        """Get object size in bytes without reading content."""
        meta = self.get_object_metadata(bucket, key)
        return int(meta.get("size_bytes", 0))

    def calculate_sha256(self, bucket: str, key: str, chunk_size: int | None = None) -> str:
        """Compute SHA-256 hexadecimal hash incrementally by streaming object from storage."""
        settings = get_settings()
        step_chunk_size = chunk_size or getattr(settings, "STORAGE_CHUNK_SIZE_BYTES", 8 * 1024 * 1024)

        stream = self.get_object_stream(bucket, key)
        hasher = hashlib.sha256()

        try:
            while chunk := stream.read(step_chunk_size):
                hasher.update(chunk)
        finally:
            if hasattr(stream, "close"):
                try:
                    stream.close()
                except Exception:
                    pass

        return hasher.hexdigest()

    def upload(
        self,
        bucket: str,
        key: str,
        file_stream: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
        if_none_match: str | None = None,
        use_publisher: bool = False,
    ) -> dict[str, Any]:
        """Upload file stream or bytes to storage with bounded memory and SHA-256 verification."""
        self._validate_key(key)

        spool_file: Any = None
        stream_to_upload: BinaryIO
        size_bytes: int

        # 1. Handle stream input, bounded spooling for non-seekable streams, and SHA-256 calculation
        if isinstance(file_stream, (bytes, bytearray)):
            body_bytes = bytes(file_stream)
            size_bytes = len(body_bytes)
            computed_sha256 = hashlib.sha256(body_bytes).hexdigest()
            stream_to_upload = io.BytesIO(body_bytes)
        elif hasattr(file_stream, "seek") and hasattr(file_stream, "tell"):
            is_seekable = False
            try:
                file_stream.seek(0, io.SEEK_END)
                size_bytes = file_stream.tell()
                file_stream.seek(0)
                is_seekable = True
            except (io.UnsupportedOperation, OSError, AttributeError):
                is_seekable = False

            if is_seekable:
                computed_sha256 = self.calculate_stream_sha256(file_stream)
                file_stream.seek(0)
                stream_to_upload = file_stream
            else:
                spool_file = tempfile.SpooledTemporaryFile(max_size=SPOOL_MAX_SIZE)
                hasher = hashlib.sha256()
                total_len = 0
                while chunk := file_stream.read(CHUNK_SIZE):
                    hasher.update(chunk)
                    spool_file.write(chunk)
                    total_len += len(chunk)
                spool_file.seek(0)
                size_bytes = total_len
                computed_sha256 = hasher.hexdigest()
                stream_to_upload = spool_file
        else:
            # Non-seekable stream: stream into SpooledTemporaryFile with bounded memory
            spool_file = tempfile.SpooledTemporaryFile(max_size=SPOOL_MAX_SIZE)
            hasher = hashlib.sha256()
            total_len = 0
            while chunk := file_stream.read(CHUNK_SIZE):
                hasher.update(chunk)
                spool_file.write(chunk)
                total_len += len(chunk)
            spool_file.seek(0)
            size_bytes = total_len
            computed_sha256 = hasher.hexdigest()
            stream_to_upload = spool_file

        # 2. Verify expected SHA-256 if provided
        if expected_sha256 is not None:
            expected_clean = expected_sha256.strip().lower()
            if computed_sha256 != expected_clean:
                if spool_file is not None:
                    spool_file.close()
                raise ChecksumMismatchError(
                    f"Checksum mismatch for '{key}': expected {expected_clean}, calculated {computed_sha256}"
                )

        # 3. Perform upload (single PUT if below threshold or multipart unsupported, multipart otherwise)
        if use_publisher:
            if self.publisher_client is None:
                raise StorageError(
                    "Publisher identity is not configured. Falling back to ordinary identity is strictly forbidden."
                )
            active_client = self.publisher_client
        else:
            active_client = self.s3_client
        can_multipart = (
            size_bytes >= MULTIPART_THRESHOLD
            and hasattr(active_client, "create_multipart_upload")
            and callable(getattr(active_client, "create_multipart_upload", None))
        )

        try:
            if not can_multipart:
                try:
                    put_kwargs: dict[str, Any] = {
                        "Bucket": bucket,
                        "Key": key,
                        "Body": stream_to_upload,
                        "ContentType": content_type,
                        "Metadata": {"sha256": computed_sha256},
                    }
                    if if_none_match is not None:
                        put_kwargs["IfNoneMatch"] = if_none_match
                    active_client.put_object(**put_kwargs)
                except (EndpointConnectionError, BotoConnectionError) as exc:
                    raise BucketUnavailableError(
                        f"Storage endpoint {self.endpoint_url} is unreachable."
                    ) from exc
                except ClientError as exc:
                    error_code = exc.response.get("Error", {}).get("Code", "")
                    if error_code in ("PreconditionFailed", "412"):
                        raise ImmutabilityViolationError(
                            f"Object '{key}' already exists in '{bucket}' and cannot be overwritten (If-None-Match condition failed)."
                        ) from exc
                    if error_code in ("404", "NoSuchBucket"):
                        raise BucketNotFoundError(f"Bucket '{bucket}' does not exist.") from exc
                    raise StorageError(f"Failed to upload '{key}' to bucket '{bucket}': {exc}") from exc
            else:
                upload_id = None
                try:
                    mp_resp = active_client.create_multipart_upload(
                        Bucket=bucket,
                        Key=key,
                        ContentType=content_type,
                        Metadata={"sha256": computed_sha256},
                    )
                    upload_id = mp_resp["UploadId"]
                    parts = []
                    part_num = 1

                    while chunk := stream_to_upload.read(MULTIPART_CHUNK_SIZE):
                        part_resp = active_client.upload_part(
                            Bucket=bucket,
                            Key=key,
                            UploadId=upload_id,
                            PartNumber=part_num,
                            Body=chunk,
                        )
                        parts.append({"PartNumber": part_num, "ETag": part_resp["ETag"]})
                        part_num += 1

                    complete_kwargs: dict[str, Any] = {
                        "Bucket": bucket,
                        "Key": key,
                        "UploadId": upload_id,
                        "MultipartUpload": {"Parts": parts},
                    }
                    if if_none_match is not None:
                        complete_kwargs["IfNoneMatch"] = if_none_match
                    active_client.complete_multipart_upload(**complete_kwargs)
                except (EndpointConnectionError, BotoConnectionError) as exc:
                    if upload_id is not None:
                        try:
                            active_client.abort_multipart_upload(
                                Bucket=bucket, Key=key, UploadId=upload_id
                            )
                        except Exception:
                            pass
                    raise BucketUnavailableError(
                        f"Storage endpoint {self.endpoint_url} is unreachable."
                    ) from exc
                except Exception as exc:
                    if upload_id is not None:
                        try:
                            active_client.abort_multipart_upload(
                                Bucket=bucket, Key=key, UploadId=upload_id
                            )
                        except Exception:
                            pass
                    if isinstance(exc, ClientError):
                        error_code = exc.response.get("Error", {}).get("Code", "")
                        if error_code in ("PreconditionFailed", "412"):
                            raise ImmutabilityViolationError(
                                f"Object '{key}' already exists in '{bucket}' and cannot be overwritten (If-None-Match condition failed)."
                            ) from exc
                        if error_code in ("404", "NoSuchBucket"):
                            raise BucketNotFoundError(f"Bucket '{bucket}' does not exist.") from exc
                    raise StorageError(f"Multipart upload failed for '{key}' in '{bucket}': {exc}") from exc
        finally:
            if spool_file is not None:
                try:
                    spool_file.close()
                except Exception:
                    pass

        return {
            "bucket": bucket,
            "key": key,
            "uri": f"s3://{bucket}/{key}",
            "sha256": computed_sha256,
            "size_bytes": size_bytes,
            "content_type": content_type,
        }

    def delete(self, bucket: str, key: str) -> bool:
        """Delete an object from storage."""
        self._validate_key(key)
        try:
            self.s3_client.delete_object(Bucket=bucket, Key=key)
            return True
        except (EndpointConnectionError, BotoConnectionError) as exc:
            raise BucketUnavailableError(
                f"Storage endpoint {self.endpoint_url} is unreachable."
            ) from exc
        except ClientError as exc:
            raise StorageError(f"Failed to delete '{key}' from '{bucket}': {exc}") from exc

    def calculate_stream_sha256(self, stream_or_bytes: BinaryIO | bytes) -> str:
        """Compute SHA-256 for in-memory bytes or stream."""
        hasher = hashlib.sha256()

        if isinstance(stream_or_bytes, (bytes, bytearray)):
            hasher.update(stream_or_bytes)
            return hasher.hexdigest()

        current_pos = 0
        if hasattr(stream_or_bytes, "tell") and hasattr(stream_or_bytes, "seek"):
            try:
                current_pos = stream_or_bytes.tell()
            except (io.UnsupportedOperation, OSError, AttributeError):
                current_pos = 0

        while chunk := stream_or_bytes.read(CHUNK_SIZE):
            hasher.update(chunk)

        if hasattr(stream_or_bytes, "seek"):
            try:
                stream_or_bytes.seek(current_pos)
            except (io.UnsupportedOperation, OSError, AttributeError):
                pass

        return hasher.hexdigest()

    def generate_presigned_get(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        """Generate presigned download URL using public presign client."""
        self._validate_key(key)
        try:
            return cast(
                str,
                self.presign_client.generate_presigned_url(
                    ClientMethod="get_object",
                    Params={"Bucket": bucket, "Key": key},
                    ExpiresIn=expires_in,
                ),
            )
        except Exception as exc:
            raise StorageError(f"Failed to generate presigned GET url: {exc}") from exc

    def generate_presigned_put(
        self,
        bucket: str,
        key: str,
        expires_in: int = 3600,
        content_type: str | None = None,
    ) -> str:
        """Generate presigned upload URL using public presign client."""
        self._validate_key(key)
        params: dict[str, Any] = {"Bucket": bucket, "Key": key}
        if content_type is not None:
            params["ContentType"] = content_type

        try:
            return cast(
                str,
                self.presign_client.generate_presigned_url(
                    ClientMethod="put_object",
                    Params=params,
                    ExpiresIn=expires_in,
                ),
            )
        except Exception as exc:
            raise StorageError(f"Failed to generate presigned PUT url: {exc}") from exc



class StorageService:
    """Enterprise storage service orchestrating storage operations via StorageProvider."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        public_endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region_name: str | None = None,
        secure: bool | None = None,
        s3_client: Any | None = None,
        presign_client: Any | None = None,
        provider: StorageProvider | None = None,
    ) -> None:
        """Initialize storage service backed by S3Storage by default."""
        if provider is not None:
            self.backend = provider
            self.endpoint_url = getattr(provider, "endpoint_url", "")
            self.public_endpoint_url = getattr(provider, "public_endpoint_url", self.endpoint_url)
            self.access_key_id = getattr(provider, "access_key_id", "")
            self.secret_access_key = getattr(provider, "secret_access_key", "")
            self.region_name = getattr(provider, "region_name", "")
            self.secure = getattr(provider, "secure", False)
            self.standard_buckets = getattr(provider, "standard_buckets", [])
            self.s3_client = getattr(provider, "s3_client", None)
            self.publisher_client = getattr(provider, "publisher_client", None)
            self.presign_client = getattr(provider, "presign_client", self.s3_client)
        else:
            s3_storage = S3Storage(
                endpoint_url=endpoint_url,
                public_endpoint_url=public_endpoint_url,
                access_key_id=access_key_id,
                secret_access_key=secret_access_key,
                region_name=region_name,
                secure=secure,
                s3_client=s3_client,
                presign_client=presign_client,
            )
            self.backend = s3_storage
            self.endpoint_url = s3_storage.endpoint_url
            self.public_endpoint_url = s3_storage.public_endpoint_url
            self.access_key_id = s3_storage.access_key_id
            self.secret_access_key = s3_storage.secret_access_key
            self.region_name = s3_storage.region_name
            self.secure = s3_storage.secure
            self.standard_buckets = s3_storage.standard_buckets
            self.s3_client = s3_storage.s3_client
            self.publisher_client = s3_storage.publisher_client
            self.presign_client = s3_storage.presign_client

    @property
    def client(self) -> Any:
        """Alias for s3_client for compatibility with backup service and existing callers."""
        return self.s3_client

    def list_buckets(self) -> list[str]:
        """List all buckets."""
        return self.backend.list_buckets()

    def list_objects(
        self, bucket: str, prefix: str = "", delimiter: str = "/"
    ) -> list[dict[str, Any]]:
        """List objects and directories in a bucket."""
        return self.backend.list_objects(bucket=bucket, prefix=prefix, delimiter=delimiter)

    def get_object_metadata(self, bucket: str, key: str) -> dict[str, Any]:
        """Get object metadata, size, content type, and SHA-256."""
        return self.backend.get_object_metadata(bucket=bucket, key=key)

    def get_object_stream(self, bucket: str, key: str) -> Any:
        """Return readable streaming body for an object."""
        return self.backend.get_object_stream(bucket=bucket, key=key)

    def object_exists(self, bucket: str, key: str) -> bool:
        """Check whether object exists in bucket."""
        return self.backend.object_exists(bucket=bucket, key=key)

    def get_object_size(self, bucket: str, key: str) -> int:
        """Retrieve object size in bytes."""
        return self.backend.get_object_size(bucket=bucket, key=key)

    def calculate_sha256(
        self,
        target_or_bucket: BinaryIO | bytes | str,
        key: str | None = None,
        chunk_size: int | None = None,
    ) -> str:
        """Compute SHA-256 hash.

        Supports both:
        1. calculate_sha256(bucket, key, chunk_size) -> incremental streaming hash of stored object.
        2. calculate_sha256(stream_or_bytes) -> hash of in-memory bytes or stream (backward compatible).
        """
        if isinstance(target_or_bucket, str) and key is not None:
            return self.backend.calculate_sha256(bucket=target_or_bucket, key=key, chunk_size=chunk_size)
        if isinstance(self.backend, S3Storage):
            return self.backend.calculate_stream_sha256(cast(BinaryIO | bytes, target_or_bucket))
        hasher = hashlib.sha256()
        if isinstance(target_or_bucket, (bytes, bytearray)):
            hasher.update(target_or_bucket)
            return hasher.hexdigest()
        stream = cast(BinaryIO, target_or_bucket)
        while chunk := stream.read(CHUNK_SIZE):
            hasher.update(chunk)
        return hasher.hexdigest()

    def upload(
        self,
        bucket: str,
        key: str,
        file_stream: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
        if_none_match: str | None = None,
        use_publisher: bool = False,
    ) -> dict[str, Any]:
        """Upload to storage."""
        if hasattr(self.backend, "upload"):
            import inspect
            sig = inspect.signature(self.backend.upload)
            if "use_publisher" in sig.parameters:
                return self.backend.upload(
                    bucket=bucket,
                    key=key,
                    file_stream=file_stream,
                    content_type=content_type,
                    expected_sha256=expected_sha256,
                    if_none_match=if_none_match,
                    use_publisher=use_publisher,
                )
        return self.backend.upload(
            bucket=bucket,
            key=key,
            file_stream=file_stream,
            content_type=content_type,
            expected_sha256=expected_sha256,
            if_none_match=if_none_match,
        )

    def delete(self, bucket: str, key: str) -> bool:
        """Delete from storage."""
        return self.backend.delete(bucket=bucket, key=key)

    # Legacy & utility methods for complete backwards compatibility
    def ensure_buckets_exist(self, buckets: Sequence[str] | None = None) -> list[str]:
        """Verify standard buckets exist, creating missing ones idempotently."""
        target_buckets = list(buckets) if buckets is not None else self.standard_buckets
        created_or_verified: list[str] = []

        for bucket in target_buckets:
            try:
                self.s3_client.head_bucket(Bucket=bucket)
                created_or_verified.append(bucket)
            except (EndpointConnectionError, BotoConnectionError) as exc:
                raise BucketUnavailableError(
                    f"Storage endpoint {self.endpoint_url} is unreachable."
                ) from exc
            except ClientError as exc:
                error_code = exc.response.get("Error", {}).get("Code", "")
                if error_code in ("404", "NoSuchBucket"):
                    try:
                        self.s3_client.create_bucket(Bucket=bucket)
                        created_or_verified.append(bucket)
                    except ClientError as create_exc:
                        raise StorageError(
                            f"Failed to create bucket '{bucket}': {create_exc}"
                        ) from create_exc
                else:
                    raise StorageError(f"Error checking bucket '{bucket}': {exc}") from exc

        return created_or_verified

    def upload_file(
        self,
        bucket: str,
        key: str,
        file_stream: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
        expected_sha256: str | None = None,
        if_none_match: str | None = None,
        use_publisher: bool = False,
    ) -> dict[str, Any]:
        """Legacy alias for upload."""
        return self.upload(
            bucket=bucket,
            key=key,
            file_stream=file_stream,
            content_type=content_type,
            expected_sha256=expected_sha256,
            if_none_match=if_none_match,
            use_publisher=use_publisher,
        )

    def promote_object(
        self,
        source_bucket: str,
        source_key: str,
        target_bucket: str,
        target_key: str,
        expected_sha256: str | None = None,
        if_none_match: str | None = "*",
    ) -> dict[str, Any]:
        """Transfer object from staging to target using publisher identity with conditional write and resumable recovery."""
        if not self.object_exists(source_bucket, source_key):
            raise ObjectNotFoundError(
                f"Source staging object '{source_key}' not found in bucket '{source_bucket}'."
            )

        # 1. Always compute true streaming hash and size of the staging source in every attempt
        source_meta = self.get_object_metadata(source_bucket, source_key)
        source_size = int(source_meta.get("size_bytes", 0))
        source_sha = self.calculate_sha256(source_bucket, source_key)

        # If an expected manifest hash is provided, verify that the staging source matches it
        if expected_sha256:
            norm_expected = expected_sha256.strip().lower()
            if source_sha != norm_expected:
                raise ImmutabilityViolationError(
                    f"Staging source object '{source_key}' checksum mismatch (expected {norm_expected}, found {source_sha}). "
                    "Halting release promotion to prevent transferring corrupted or modified staging artifact."
                )

        # 2. Resumable recovery check: if destination already exists, verify both checksum and size
        if self.object_exists(target_bucket, target_key):
            target_meta = self.get_object_metadata(target_bucket, target_key)
            target_size = int(target_meta.get("size_bytes", 0))
            target_sha = self.calculate_sha256(target_bucket, target_key)

            # Destination must strictly match the verified source SHA and size
            if target_sha == source_sha and target_size == source_size:
                logger.info(
                    "Target object '%s' already exists in '%s' with matching SHA-256 (%s) and size (%d). Safely resuming promotion.",
                    target_key,
                    target_bucket,
                    target_sha,
                    target_size,
                )
                return {
                    "bucket": target_bucket,
                    "key": target_key,
                    "size_bytes": target_size,
                    "sha256": target_sha,
                    "etag": target_meta.get("etag", "").strip('"'),
                    "resumed": True,
                }
            raise ImmutabilityViolationError(
                f"Target object '{target_key}' already exists in '{target_bucket}' with non-matching checksum or size "
                f"(source: {source_sha} / {source_size}B, destination: {target_sha} / {target_size}B). "
                "Halting release promotion to preserve immutability."
            )

        stream = self.get_object_stream(source_bucket, source_key)
        return self.upload_file(
            bucket=target_bucket,
            key=target_key,
            file_stream=stream,
            expected_sha256=source_sha,
            if_none_match=if_none_match,
            use_publisher=True,
        )


    def download_file(self, bucket: str, key: str) -> bytes:
        """Download complete object as bytes."""
        stream = self.get_object_stream(bucket, key)
        return cast(bytes, stream.read())

    def download_stream(self, bucket: str, key: str) -> Any:
        """Return readable streaming body for an object."""
        return self.get_object_stream(bucket, key)

    def delete_object(self, bucket: str, key: str) -> bool:
        """Legacy alias for delete."""
        return self.delete(bucket, key)

    def generate_presigned_get(self, bucket: str, key: str, expires_in: int = 3600) -> str:
        """Generate presigned download URL."""
        if hasattr(self.backend, "generate_presigned_get"):
            return self.backend.generate_presigned_get(bucket, key, expires_in=expires_in)
        try:
            return cast(
                str,
                self.presign_client.generate_presigned_url(
                    ClientMethod="get_object",
                    Params={"Bucket": bucket, "Key": key},
                    ExpiresIn=expires_in,
                ),
            )
        except Exception as exc:
            raise StorageError(f"Failed to generate presigned GET url: {exc}") from exc

    def generate_presigned_put(
        self,
        bucket: str,
        key: str,
        expires_in: int = 3600,
        content_type: str | None = None,
    ) -> str:
        """Generate presigned upload URL."""
        if hasattr(self.backend, "generate_presigned_put"):
            return self.backend.generate_presigned_put(
                bucket, key, expires_in=expires_in, content_type=content_type
            )
        params: dict[str, Any] = {"Bucket": bucket, "Key": key}
        if content_type is not None:
            params["ContentType"] = content_type

        try:
            return cast(
                str,
                self.presign_client.generate_presigned_url(
                    ClientMethod="put_object",
                    Params=params,
                    ExpiresIn=expires_in,
                ),
            )
        except Exception as exc:
            raise StorageError(f"Failed to generate presigned PUT url: {exc}") from exc


__all__ = [
    "StorageProvider",
    "S3Storage",
    "StorageService",
    "CHUNK_SIZE",
    "MULTIPART_THRESHOLD",
    "MULTIPART_CHUNK_SIZE",
]
