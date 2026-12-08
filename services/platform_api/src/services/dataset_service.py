"""Business logic and domain service for Dataset catalog and DatasetVersion management."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import uuid
import zipfile
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, BinaryIO

logger = logging.getLogger(__name__)

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    AuthorizationError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    StorageError,
)
from services.platform_api.src.core.security.rbac import Action, enforce_role_permission
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import AuditAction, DatasetLifecycleState, UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.dataset_repository import (
    DatasetRepository,
    DatasetVersionRepository,
)
from services.platform_api.src.schemas.dataset import (
    DatasetCreate,
    DatasetPreviewResponse,
    DatasetVersionCreate,
    DatasetVersionLakeFSCreate,
    DatasetVersionStateUpdate,
    PresignedDownloadResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
)
from services.platform_api.src.services.storage_service import StorageService

if TYPE_CHECKING:
    from services.platform_api.src.services.lakefs_service import LakeFSService


class DatasetService:
    """Service encapsulating Dataset and DatasetVersion workflows."""

    def __init__(
        self,
        session: AsyncSession,
        dataset_repo: DatasetRepository | None = None,
        version_repo: DatasetVersionRepository | None = None,
        lakefs_service: LakeFSService | None = None,
        storage_service: StorageService | None = None,
    ) -> None:
        self.session = session
        self.dataset_repo = dataset_repo or DatasetRepository(session)
        self.version_repo = version_repo or DatasetVersionRepository(session)
        self.lakefs_service = lakefs_service
        self.storage_service = storage_service or StorageService()

    async def create_dataset(self, data: DatasetCreate, current_user: User) -> Dataset:
        """Register a new Dataset with team ownership and unique name validation."""
        enforce_role_permission(current_user, Action.CREATE_DATASET)

        project = await self.dataset_repo.get_project(data.project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {data.project_id} does not exist.")

        # Validate team ownership: User must be ADMIN or a member of the project's team
        if current_user.role != UserRole.ADMIN:
            is_member = await self.dataset_repo.is_user_team_member(
                data.project_id, current_user.id
            )
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {data.project_id}."
                )

        # Validate unique name in project
        existing = await self.dataset_repo.get_by_name(data.project_id, data.name)
        if existing:
            raise EntityAlreadyExistsError(
                f"Dataset with name '{data.name}' already exists in project {data.project_id}."
            )

        lakefs_repo_val = data.lakefs_repo or re.sub(r"[^a-zA-Z0-9_-]", "-", data.name.lower()).strip("-")
        dataset = Dataset(
            project_id=data.project_id,
            name=data.name,
            description=data.description,
            format=data.format,
            lakefs_repo=lakefs_repo_val,
            created_by=current_user.id,
        )
        created_ds = await self.dataset_repo.create(dataset)

        if lakefs_repo_val:
            try:
                await self.lakefs_service.ensure_repository(lakefs_repo_val)
            except Exception:
                pass

        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Dataset",
                resource_id=str(created_ds.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "project_id": str(data.project_id),
                    "name": data.name,
                    "format": data.format,
                    "lakefs_repo": lakefs_repo_val,
                },
            )
        )
        await self.session.flush()
        return created_ds

    async def get_dataset(self, dataset_id: uuid.UUID, current_user: User | None = None) -> Dataset:
        """Retrieve dataset by ID or raise EntityNotFoundError."""
        dataset = await self.dataset_repo.get_by_id(dataset_id)
        if not dataset:
            raise EntityNotFoundError(f"Dataset with ID {dataset_id} does not exist.")

        if current_user and current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            is_member = await self.dataset_repo.is_user_team_member(
                dataset.project_id, current_user.id
            )
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} does not have access to dataset {dataset_id}."
                )

        return dataset

    async def list_datasets(
        self,
        *,
        project_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 50,
        current_user: User | None = None,
    ) -> tuple[Sequence[Dataset], int]:
        """List datasets matching optional filters with total count."""
        if current_user and current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            return await self.dataset_repo.list_for_user(
                current_user.id,
                project_id=project_id,
                offset=offset,
                limit=limit,
            )

        filters: dict[str, uuid.UUID] = {}
        if project_id is not None:
            filters["project_id"] = project_id

        items = await self.dataset_repo.list(offset=offset, limit=limit, **filters)
        total = await self.dataset_repo.count(**filters)
        return items, total

    async def create_dataset_version(
        self,
        dataset_id: uuid.UUID,
        data: DatasetVersionCreate,
        current_user: User,
    ) -> DatasetVersion:
        """Create a new DatasetVersion with tag uniqueness and duplicate checksum detection."""
        enforce_role_permission(current_user, Action.CREATE_DATASET_VERSION)

        dataset = await self.dataset_repo.get_by_id(dataset_id)
        if not dataset:
            raise EntityNotFoundError(f"Dataset with ID {dataset_id} does not exist.")

        if current_user.role != UserRole.ADMIN:
            is_member = await self.dataset_repo.is_user_team_member(
                dataset.project_id, current_user.id
            )
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {dataset.project_id}."
                )

        # Validate unique version tag for dataset
        existing_tag = await self.version_repo.get_by_tag(dataset_id, data.version_tag)
        if existing_tag:
            raise EntityAlreadyExistsError(
                f"DatasetVersion with tag '{data.version_tag}' already exists for dataset {dataset_id}."
            )

        # Validate unique checksum for dataset
        existing_checksum = await self.version_repo.get_by_checksum(
            dataset_id, data.checksum_sha256
        )
        if existing_checksum:
            raise EntityAlreadyExistsError(
                f"DatasetVersion with checksum '{data.checksum_sha256}' already exists in dataset {dataset_id} (tag: {existing_checksum.version_tag})."
            )

        version = DatasetVersion(
            dataset_id=dataset_id,
            version_tag=data.version_tag,
            storage_uri=data.storage_uri,
            checksum_sha256=data.checksum_sha256,
            size_bytes=data.size_bytes,
            record_count=data.record_count,
            source_model_version_id=data.source_model_version_id,
            generation_run_id=data.generation_run_id,
            lakefs_repo=data.lakefs_repo,
            lakefs_branch=data.lakefs_branch,
            lakefs_commit_id=data.lakefs_commit_id,
            lifecycle_state=DatasetLifecycleState.REGISTERED,
            is_frozen=False,
            metadata_=data.metadata,
            created_by=current_user.id,
        )
        created_ver = await self.version_repo.create(version)
        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="DatasetVersion",
                resource_id=str(created_ver.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "dataset_id": str(dataset_id),
                    "version_tag": data.version_tag,
                    "storage_uri": data.storage_uri,
                    "checksum_sha256": data.checksum_sha256,
                },
            )
        )
        await self.session.flush()
        return created_ver

    async def get_dataset_version(self, version_id: uuid.UUID) -> DatasetVersion:
        """Retrieve dataset version by ID or raise EntityNotFoundError."""
        version = await self.version_repo.get_by_id(version_id)
        if not version:
            raise EntityNotFoundError(f"DatasetVersion with ID {version_id} does not exist.")
        return version

    async def list_dataset_versions(
        self,
        dataset_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
        lifecycle_state: DatasetLifecycleState | None = None,
    ) -> tuple[Sequence[DatasetVersion], int]:
        """List versions for a specific dataset."""
        dataset = await self.dataset_repo.get_by_id(dataset_id)
        if not dataset:
            raise EntityNotFoundError(f"Dataset with ID {dataset_id} does not exist.")

        return await self.version_repo.list_by_dataset(
            dataset_id,
            offset=offset,
            limit=limit,
            lifecycle_state=lifecycle_state,
        )

    async def transition_dataset_version_state(
        self,
        version_id: uuid.UUID,
        data: DatasetVersionStateUpdate,
        current_user: User,
    ) -> DatasetVersion:
        """Safely transition lifecycle state for a dataset version."""
        version = await self.version_repo.get_by_id(version_id)
        if not version:
            raise EntityNotFoundError(f"DatasetVersion with ID {version_id} does not exist.")

        # transition_to enforces valid state machine and handles freeze
        version.transition_to(data.target_state, reason=data.reason)
        await self.session.flush()
        return version

    async def create_version_from_lakefs_commit(
        self,
        dataset_id: uuid.UUID,
        data: DatasetVersionLakeFSCreate,
        current_user: User,
    ) -> DatasetVersion:
        """Create a DatasetVersion linked to an immutable lakeFS commit.

        Validates dataset existence, team membership, version_tag uniqueness,
        and verifies the referenced lakeFS commit before creating an immutable
        DatasetVersion with state VERSIONED and is_frozen=True.
        """
        enforce_role_permission(current_user, Action.CREATE_DATASET_VERSION)

        if self.lakefs_service is None:
            raise RuntimeError("LakeFSService is not configured for DatasetService.")

        # 1. Validate dataset exists
        dataset = await self.dataset_repo.get_by_id(dataset_id)
        if not dataset:
            raise EntityNotFoundError(f"Dataset with ID {dataset_id} does not exist.")

        # 2. Validate team membership authorization
        if current_user.role != UserRole.ADMIN:
            is_member = await self.dataset_repo.is_user_team_member(
                dataset.project_id, current_user.id
            )
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {dataset.project_id}."
                )

        # 3. Validate version_tag uniqueness
        existing_tag = await self.version_repo.get_by_tag(dataset_id, data.version_tag)
        if existing_tag:
            raise EntityAlreadyExistsError(
                f"DatasetVersion with tag '{data.version_tag}' already exists for dataset {dataset_id}."
            )

        # 4. Verify commit exists and is valid in lakeFS
        await self.lakefs_service.validate_commit_immutability(
            data.lakefs_repo, data.lakefs_commit_id
        )

        # 5. Resolve deterministic storage URI and checksum
        storage_uri = f"lakefs://{data.lakefs_repo}/{data.lakefs_commit_id}"
        checksum = data.checksum_sha256 or data.lakefs_commit_id

        # 6. Create frozen DatasetVersion
        version = DatasetVersion(
            dataset_id=dataset_id,
            version_tag=data.version_tag,
            storage_uri=storage_uri,
            checksum_sha256=checksum,
            size_bytes=data.size_bytes,
            record_count=data.record_count,
            source_model_version_id=data.source_model_version_id,
            generation_run_id=data.generation_run_id,
            lakefs_repo=data.lakefs_repo,
            lakefs_branch=data.lakefs_branch,
            lakefs_commit_id=data.lakefs_commit_id,
            lifecycle_state=DatasetLifecycleState.VERSIONED,
            is_frozen=True,
            metadata_=data.metadata,
            created_by=current_user.id,
        )
        return await self.version_repo.create(version)

    async def generate_presigned_upload(
        self,
        dataset_id: uuid.UUID,
        data: PresignedUploadRequest,
        current_user: User,
    ) -> PresignedUploadResponse:
        """Generate a presigned S3 PUT URL for direct dataset file upload."""
        enforce_role_permission(current_user, Action.CREATE_DATASET_VERSION)
        dataset = await self.get_dataset(dataset_id, current_user=current_user)

        bucket = self.storage_service.standard_buckets[1]  # datasets bucket
        clean_name = re.sub(r"[^a-zA-Z0-9._-]", "_", data.filename.strip())
        key = f"{dataset.name}/{data.version_tag}/{clean_name}"

        upload_url = self.storage_service.generate_presigned_put(
            bucket=bucket,
            key=key,
            expires_in=3600,
            content_type=data.content_type,
        )
        return PresignedUploadResponse(
            upload_url=upload_url,
            storage_uri=f"s3://{bucket}/{key}",
            bucket=bucket,
            key=key,
            expires_in=3600,
        )

    async def generate_presigned_download(
        self,
        version_id: uuid.UUID,
        current_user: User,
    ) -> PresignedDownloadResponse:
        """Generate a presigned S3 GET URL for dataset version download."""
        version = await self.get_dataset_version(version_id)
        dataset = await self.get_dataset(version.dataset_id, current_user=current_user)

        storage_uri = version.storage_uri
        if not storage_uri.startswith("s3://"):
            raise StorageError(f"Presigned download only supported for s3:// URIs (found {storage_uri})")

        uri_path = storage_uri[5:]
        parts = uri_path.split("/", 1)
        bucket = parts[0]
        key = parts[1] if len(parts) > 1 else ""

        download_url = self.storage_service.generate_presigned_get(
            bucket=bucket,
            key=key,
            expires_in=3600,
        )
        filename = key.split("/")[-1] if "/" in key else f"{dataset.name}-{version.version_tag}"
        return PresignedDownloadResponse(
            download_url=download_url,
            storage_uri=storage_uri,
            filename=filename,
            expires_in=3600,
        )

    async def upload_file_direct(
        self,
        dataset_id: uuid.UUID,
        version_tag: str,
        file_stream: BinaryIO,
        filename: str,
        current_user: User,
        source_model_version_id: uuid.UUID | None = None,
        generation_run_id: uuid.UUID | None = None,
        record_count: int | None = None,
        metadata: dict[str, Any] | None = None,
        content_type: str = "application/octet-stream",
    ) -> DatasetVersion:
        """Upload dataset file stream directly to storage, compute SHA-256, and register version."""
        enforce_role_permission(current_user, Action.CREATE_DATASET_VERSION)
        dataset = await self.get_dataset(dataset_id, current_user=current_user)

        bucket = self.storage_service.standard_buckets[1]
        clean_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename.strip())
        key = f"{dataset.name}/{version_tag}/{clean_name}"

        upload_result = self.storage_service.upload_file(
            bucket=bucket,
            key=key,
            file_stream=file_stream,
            content_type=content_type,
        )

        # Synchronize into lakeFS for zero-copy branching and version control
        lakefs_repo_name: str | None = None
        lakefs_branch_name: str | None = None
        lakefs_commit_id: str | None = None
        try:
            repo_name = await self.resolve_lakefs_repo_name(dataset)
            await self.lakefs_service.ensure_repository(repo_name)
            file_bytes = self.storage_service.download_file(bucket, key)
            await self.lakefs_service.upload_object(
                repository=repo_name,
                branch="main",
                path=f"data/{clean_name}",
                content=file_bytes,
                content_type=content_type,
            )
            commit_res = await self.lakefs_service.commit(
                repository=repo_name,
                branch="main",
                message=f"Register dataset version {version_tag} ({clean_name})",
                metadata={"version_tag": version_tag, "created_by": str(current_user.id)},
            )
            lakefs_repo_name = repo_name
            lakefs_branch_name = "main"
            lakefs_commit_id = commit_res.get("id")
        except Exception:
            pass

        version_create = DatasetVersionCreate(
            version_tag=version_tag,
            storage_uri=upload_result["uri"],
            checksum_sha256=upload_result["sha256"],
            size_bytes=upload_result["size_bytes"],
            record_count=record_count,
            source_model_version_id=source_model_version_id,
            generation_run_id=generation_run_id,
            lakefs_repo=lakefs_repo_name,
            lakefs_branch=lakefs_branch_name,
            lakefs_commit_id=lakefs_commit_id,
            metadata=metadata or {},
        )
        return await self.create_dataset_version(dataset_id, version_create, current_user)

    async def preview_dataset_records(
        self,
        version_id: uuid.UUID,
        current_user: User,
        limit: int = 10,
    ) -> DatasetPreviewResponse:
        """Read and parse head sample records from dataset storage."""
        version = await self.get_dataset_version(version_id)
        dataset = await self.get_dataset(version.dataset_id, current_user=current_user)

        fmt = dataset.format.lower()
        records: list[dict[str, Any]] = []
        columns: list[str] = []

        if version.storage_uri.startswith("s3://"):
            uri_path = version.storage_uri[5:]
            parts = uri_path.split("/", 1)
            bucket = parts[0]
            key = parts[1] if len(parts) > 1 else ""

            try:
                content = self.storage_service.download_file(bucket, key)

                # 1. Handle zip archives
                if zipfile.is_zipfile(io.BytesIO(content)):
                    try:
                        with zipfile.ZipFile(io.BytesIO(content)) as zf:
                            file_names = zf.namelist()
                            # Search for tabular data files inside the zip
                            target_file = None
                            for fn in file_names:
                                if fn.endswith((".parquet", ".jsonl", ".json", ".csv", ".tsv", ".txt")) and not fn.startswith("__MACOSX"):
                                    target_file = fn
                                    break
                            if target_file:
                                inner_bytes = zf.read(target_file)
                                inner_text = inner_bytes[:256 * 1024].decode("utf-8", errors="ignore")
                                if target_file.endswith(".parquet"):
                                    try:
                                        import pyarrow.parquet as pq
                                        table = pq.read_table(io.BytesIO(inner_bytes))
                                        records = table.to_pylist()[:limit]
                                    except Exception as pe:
                                        logger.warning("Inner parquet parsing error: %s", pe)
                                elif target_file.endswith((".jsonl", ".json")):
                                    lines = [ln.strip() for ln in inner_text.split("\n") if ln.strip()]
                                    for ln in lines[:limit]:
                                        try:
                                            parsed = json.loads(ln)
                                            if isinstance(parsed, dict):
                                                records.append(parsed)
                                        except Exception:
                                            continue
                                elif target_file.endswith((".csv", ".tsv")):
                                    delim = "\t" if target_file.endswith(".tsv") else ","
                                    reader = csv.DictReader(io.StringIO(inner_text), delimiter=delim)
                                    for i, row in enumerate(reader):
                                        if i >= limit:
                                            break
                                        records.append(dict(row))
                                else:
                                    lines = [ln.strip() for ln in inner_text.split("\n") if ln.strip()]
                                    for i, ln in enumerate(lines[:limit]):
                                        records.append({"line": i + 1, "content": ln[:200]})
                            if not records:
                                # Provide manifest list of files in the zip
                                for info in zf.infolist()[:limit]:
                                    if not info.is_dir():
                                        records.append({
                                            "file_name": info.filename,
                                            "size_bytes": info.file_size,
                                            "compressed_size": info.compress_size,
                                        })
                    except Exception as ze:
                        logger.warning("Zip extraction error: %s", ze)
                        records = [{"error": f"Zip archive preview: {ze}"}]

                # 2. Handle standalone parquet files
                elif "parquet" in fmt or key.endswith(".parquet"):
                    try:
                        import pyarrow.parquet as pq
                        table = pq.read_table(io.BytesIO(content))
                        records = table.to_pylist()[:limit]
                    except Exception as pe:
                        logger.warning("Parquet parsing error: %s", pe)

                # 3. Handle json / jsonl files
                if not records and "json" in fmt:
                    text_data = content[:256 * 1024].decode("utf-8", errors="ignore")
                    lines = [ln.strip() for ln in text_data.split("\n") if ln.strip()]
                    for ln in lines[:limit]:
                        try:
                            parsed = json.loads(ln)
                            if isinstance(parsed, dict):
                                records.append(parsed)
                        except Exception:
                            continue

                # 4. Handle csv / tsv files
                elif not records and "csv" in fmt:
                    text_data = content[:256 * 1024].decode("utf-8", errors="ignore")
                    reader = csv.DictReader(io.StringIO(text_data))
                    for i, row in enumerate(reader):
                        if i >= limit:
                            break
                        records.append(dict(row))

                # 5. Default text lines fallback
                elif not records:
                    text_data = content[:256 * 1024].decode("utf-8", errors="ignore")
                    lines = [ln.strip() for ln in text_data.split("\n") if ln.strip()]
                    for i, ln in enumerate(lines[:limit]):
                        records.append({"row": i + 1, "content": ln[:200]})

            except Exception as exc:
                logger.error("Failed to preview dataset storage object: %s", exc)
                records = [{"error": f"Preview parsing failed: {exc}"}]

        if records:
            keys: set[str] = set()
            for r in records:
                keys.update(r.keys())
            columns = sorted(list(keys))

        return DatasetPreviewResponse(
            format=fmt,
            columns=columns,
            row_count_previewed=len(records),
            total_records_previewed=len(records),
            sample_records=records,
            records=records,
        )

    async def resolve_lakefs_repo_name(self, dataset: Dataset) -> str:
        """Resolve or find the associated lakeFS repository name for this dataset."""
        # 0. Check dataset level repository explicitly defined by user
        if getattr(dataset, "lakefs_repo", None):
            return dataset.lakefs_repo

        # 1. Check existing versions via repository
        try:
            versions, _ = await self.version_repo.list_by_dataset(dataset.id, limit=5)
            for v in versions:
                if v.lakefs_repo:
                    return v.lakefs_repo
        except Exception:
            pass

        # 2. Check lakeFS repos matching dataset name
        clean_name = re.sub(r"[^a-zA-Z0-9_-]", "-", dataset.name.lower()).strip("-")
        try:
            repos = await self.lakefs_service.list_repositories()
            repo_ids = [r["id"] for r in repos if "id" in r]
            if clean_name in repo_ids:
                return clean_name
            if f"datasets-{clean_name}" in repo_ids:
                return f"datasets-{clean_name}"
            if repo_ids:
                return repo_ids[0]
        except Exception:
            pass

        return clean_name

    async def commit_lakefs_and_create_version(
        self,
        dataset_id: uuid.UUID,
        branch: str,
        commit_message: str,
        version_tag: str,
        record_count: int | None,
        custom_metadata: dict[str, Any],
        current_user: User,
    ) -> DatasetVersion:
        """Commit staged lakeFS changes and immediately register DatasetVersion."""
        enforce_role_permission(current_user, Action.CREATE_DATASET_VERSION)
        dataset = await self.get_dataset(dataset_id, current_user=current_user)
        repo_name = await self.resolve_lakefs_repo_name(dataset)

        # 1. Commit staged changes in lakeFS
        commit_res = await self.lakefs_service.commit(
            repository=repo_name,
            branch=branch,
            message=commit_message,
            metadata={"created_by": str(current_user.id), "version_tag": version_tag},
        )
        commit_id = commit_res.get("id")
        if not commit_id:
            raise StorageError("lakeFS commit did not return a valid commit ID.")

        # 2. Inspect objects to estimate size
        try:
            objects = await self.lakefs_service.list_objects(repository=repo_name, ref=branch)
            total_size = sum(obj.get("size_bytes", 0) for obj in objects) or 1024
        except Exception:
            objects = []
            total_size = 1024

        # 3. Create version from commit
        from services.platform_api.src.schemas.dataset import DatasetVersionLakeFSCreate

        if len(commit_id) == 64 and all(c in "0123456789abcdefABCDEF" for c in commit_id):
            checksum = commit_id.lower()
        else:
            checksum = hashlib.sha256(commit_id.encode("utf-8")).hexdigest()

        lakefs_payload = DatasetVersionLakeFSCreate(
            version_tag=version_tag,
            lakefs_repo=repo_name,
            lakefs_branch=branch,
            lakefs_commit_id=commit_id,
            size_bytes=total_size,
            record_count=record_count,
            checksum_sha256=checksum,
            metadata={
                **custom_metadata,
                "commit_message": commit_message,
                "files_count": len(objects),
            },
        )
        return await self.create_version_from_lakefs_commit(dataset_id, lakefs_payload, current_user)

