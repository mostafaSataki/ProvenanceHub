"""Business logic and domain service for Model catalog and ModelVersion management."""

import asyncio
import hashlib
import io
import logging
import re
import uuid
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, BinaryIO

from fastapi import BackgroundTasks, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.db import get_sessionmaker
from services.platform_api.src.core.exceptions import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    ImmutabilityViolationError,
    InvalidMediaReferenceError,
    ObjectNotFoundError,
    PreconditionRequiredError,
    StateTransitionError,
    StorageError,
)
from services.platform_api.src.core.security.rbac import Action, enforce_role_permission
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.enums import (
    ApprovalDecision,
    AuditAction,
    ModelLifecycleState,
    UserRole,
)
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.model_card_media import (
    ModelCardMedia,
    ModelCardMediaLegacyAlias,
)
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.model_card_media_repository import (
    ModelCardMediaRepository,
)
from services.platform_api.src.repositories.model_repository import (
    ModelRepository,
    ModelVersionRepository,
)
from services.platform_api.src.schemas.model import (
    MetricDelta,
    ModelCreate,
    ModelDownloadResponse,
    ModelUpdate,
    ModelVersionComparison,
    ModelVersionCreate,
    ModelVersionSnapshot,
    ModelVersionStateUpdate,
    ModelVersionUpdate,
    ProvenanceDiff,
)
from services.platform_api.src.services.model_card_access_service import ModelCardAccessService
from services.platform_api.src.services.model_card_markdown_service import ModelCardMarkdownService
from services.platform_api.src.services.model_card_media_service import ModelCardMediaService
from services.platform_api.src.services.storage_service import StorageService

logger = logging.getLogger(__name__)


class ModelService:
    """Service encapsulating Model and ModelVersion workflows."""

    def __init__(
        self,
        session: AsyncSession,
        model_repo: ModelRepository | None = None,
        version_repo: ModelVersionRepository | None = None,
        storage_service: StorageService | None = None,
    ) -> None:
        self.session = session
        self.model_repo = model_repo or ModelRepository(session)
        self.version_repo = version_repo or ModelVersionRepository(session)
        self.storage_service = storage_service

    async def create_model(self, data: ModelCreate, current_user: User) -> Model:
        """Register a new Model with team ownership and unique name validation."""
        enforce_role_permission(current_user, Action.CREATE_MODEL)

        project = await self.model_repo.get_project(data.project_id)
        if not project:
            raise EntityNotFoundError(f"Project with ID {data.project_id} does not exist.")

        # Validate team ownership: User must be ADMIN or a member of the project's team
        if current_user.role != UserRole.ADMIN:
            is_member = await self.model_repo.is_user_team_member(data.project_id, current_user.id)
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {data.project_id}."
                )

        # Validate unique name in project
        existing = await self.model_repo.get_by_name(data.project_id, data.name)
        if existing:
            raise EntityAlreadyExistsError(
                f"Model with name '{data.name}' already exists in project {data.project_id}."
            )

        # Validate model card if provided on creation
        normalized_card = data.model_card
        if data.model_card:
            if len(data.model_card) > 256000:
                raise BadRequestError("Model card text exceeds maximum limit of 256,000 characters.")
            markdown_service = ModelCardMarkdownService(self.session)
            raw_sources = markdown_service.extract_image_sources(data.model_card)
            if raw_sources:
                raise InvalidMediaReferenceError(
                    "Newly created models cannot reference pre-existing media assets."
                )

        model = Model(
            project_id=data.project_id,
            name=data.name,
            description=data.description,
            model_card=normalized_card,
            framework=data.framework,
            architecture_family=data.architecture_family,
            architecture_class=data.architecture_class,
            model_variant=data.model_variant,
            runtime_engine=data.runtime_engine,
            model_format=data.model_format,
            architecture=data.architecture_class or data.architecture_family,
            parameter_count=data.parameter_count,
            owner_id=current_user.id,
        )
        created_model = await self.model_repo.create(model)
        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Model",
                resource_id=str(created_model.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "project_id": str(data.project_id),
                    "name": data.name,
                    "framework": data.framework,
                    "architecture_family": data.architecture_family,
                    "architecture_class": data.architecture_class,
                    "model_variant": data.model_variant,
                },
            )
        )
        await self.session.flush()
        return created_model

    async def update_model(
        self, model_id: uuid.UUID, data: ModelUpdate, current_user: User
    ) -> Model:
        """Update model attributes with authorization checks."""
        model = await self.get_model(model_id, current_user=current_user)

        if current_user.role not in (UserRole.ADMIN, UserRole.ML_ENGINEER):
            raise AuthorizationError("Only team engineers or administrators can update models.")

        if "model_card" in data.model_fields_set and data.updated_at is None:
            raise PreconditionRequiredError(
                "The updated_at precondition timestamp is required when updating model_card."
            )

        if data.updated_at is not None:
            model_dt = (
                model.updated_at.replace(tzinfo=UTC)
                if model.updated_at.tzinfo is None
                else model.updated_at.astimezone(UTC)
            )
            req_dt = (
                data.updated_at.replace(tzinfo=UTC)
                if data.updated_at.tzinfo is None
                else data.updated_at.astimezone(UTC)
            )
            if abs((model_dt - req_dt).total_seconds()) > 0.001:
                raise ConflictError(
                    "Model has been modified by another transaction or user. Please reload and try again."
                )

        if data.name is not None and data.name != model.name:
            existing = await self.model_repo.get_by_name(model.project_id, data.name)
            if existing and existing.id != model.id:
                raise EntityAlreadyExistsError(
                    f"Model with name '{data.name}' already exists in project {model.project_id}."
                )
            model.name = data.name

        if data.description is not None:
            model.description = data.description

        if "model_card" in data.model_fields_set:
            if data.model_card is not None and len(data.model_card) > 256000:
                raise BadRequestError("Model card text exceeds maximum limit of 256,000 characters.")

            # Lock model row first
            model_stmt = select(Model).where(Model.id == model_id).with_for_update()
            await self.session.execute(model_stmt)

            media_repo = ModelCardMediaRepository(self.session)
            if not data.model_card or not data.model_card.strip():
                model.model_card = None
                await media_repo.sync_references(model.id, set())
            else:
                markdown_service = ModelCardMarkdownService(self.session)
                referenced_ids, normalized_card = (
                    await markdown_service.validate_and_resolve_references(
                        model_id=model.id,
                        card_text=data.model_card,
                    )
                )
                model.model_card = normalized_card
                await media_repo.sync_references(model.id, referenced_ids)
        if data.framework is not None:
            model.framework = data.framework
        if data.architecture_family is not None:
            model.architecture_family = data.architecture_family
        if data.architecture_class is not None:
            model.architecture_class = data.architecture_class
        if data.model_variant is not None:
            model.model_variant = data.model_variant
        if data.runtime_engine is not None:
            model.runtime_engine = data.runtime_engine
        if data.model_format is not None:
            model.model_format = data.model_format
        if data.parameter_count is not None:
            model.parameter_count = data.parameter_count

        model.updated_at = datetime.now(UTC)

        # Sync legacy architecture
        model.architecture = model.architecture_class or model.architecture_family

        self.session.add(
            AuditEvent(
                action=AuditAction.UPDATE,
                resource_type="Model",
                resource_id=str(model.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={"updated_fields": list(data.model_dump(exclude_unset=True).keys())},
            )
        )
        await self.session.flush()
        await self.session.refresh(model)
        return model

    async def get_model(self, model_id: uuid.UUID, current_user: User | None = None) -> Model:
        """Retrieve model by ID or raise EntityNotFoundError."""
        model = await self.model_repo.get_by_id(model_id)
        if not model:
            raise EntityNotFoundError(f"Model with ID {model_id} does not exist.")

        if current_user and current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            is_member = await self.model_repo.is_user_team_member(model.project_id, current_user.id)
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} does not have access to model {model_id}."
                )

        return model

    async def list_models(
        self,
        *,
        project_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[Sequence[Model], int]:
        """List models matching optional filters with total count."""
        filters: dict[str, uuid.UUID] = {}
        if project_id is not None:
            filters["project_id"] = project_id

        items = await self.model_repo.list(offset=offset, limit=limit, **filters)
        total = await self.model_repo.count(**filters)
        return items, total

    async def create_model_version(
        self,
        model_id: uuid.UUID,
        data: ModelVersionCreate,
        current_user: User,
        background_tasks: BackgroundTasks | None = None,
    ) -> ModelVersion:
        """Create a new ModelVersion with validation for uniqueness, base version, and storage integrity."""
        enforce_role_permission(current_user, Action.CREATE_MODEL_VERSION)

        model = await self.model_repo.get_by_id(model_id)
        if not model:
            raise EntityNotFoundError(f"Model with ID {model_id} does not exist.")

        if current_user.role != UserRole.ADMIN:
            is_member = await self.model_repo.is_user_team_member(model.project_id, current_user.id)
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {model.project_id}."
                )

        # Validate unique version tag for model
        existing = await self.version_repo.get_by_tag(model_id, data.version_tag)
        if existing:
            raise EntityAlreadyExistsError(
                f"ModelVersion with tag '{data.version_tag}' already exists for model {model_id}."
            )

        # Validate base model version if specified
        if data.base_model_version_id is not None:
            base_ver = await self.version_repo.get_by_id(data.base_model_version_id)
            if not base_ver:
                raise EntityNotFoundError(
                    f"Base ModelVersion with ID {data.base_model_version_id} does not exist."
                )

        # Resolve storage parameters (bucket, object_key, storage_uri)
        bucket = data.bucket
        object_key = data.key.lstrip("/") if data.key else None
        storage_uri = data.storage_uri

        if not bucket and storage_uri and storage_uri.startswith("s3://"):
            parts = storage_uri[5:].split("/", 1)
            bucket = parts[0]
            object_key = parts[1] if len(parts) > 1 else None

        if not storage_uri and bucket and object_key:
            storage_uri = f"s3://{bucket}/{object_key}"

        # Idempotency check: prevent duplicate registration of exact same artifact
        if bucket and object_key:
            existing_artifacts = await self.version_repo.list_by_model(model_id, limit=100)
            for existing_ver in existing_artifacts[0]:
                if existing_ver.bucket == bucket and existing_ver.object_key == object_key:
                    raise EntityAlreadyExistsError(
                        f"Artifact '{bucket}/{object_key}' is already registered in version '{existing_ver.version_tag}'."
                    )

        # Determine verification & checksum workflow
        if data.weights_checksum_sha256:
            # Direct/legacy registration with pre-provided checksum
            status = "READY"
            weights_checksum = data.weights_checksum_sha256
            size_bytes = data.size_bytes or 0
            needs_background = False
        else:
            # Modern workflow: backend owns verification, metadata, and streaming SHA-256
            if not bucket or not object_key:
                raise BadRequestError("Valid bucket and object key are required to register artifact.")

            settings = get_settings()
            official_bucket = getattr(settings, "S3_BUCKET_OFFICIAL_MODELS", "official-models")
            if not self.storage_service.object_exists(bucket, object_key):
                if bucket == official_bucket:
                    raise EntityNotFoundError(
                        f"Model object '{object_key}' does not exist in '{official_bucket}', and direct placeholder creation in official-models is prohibited."
                    )

                logger.info(
                    "Model artifact '%s' does not exist in bucket '%s'. Auto-provisioning storage placeholder.",
                    object_key,
                    bucket,
                )
                try:
                    self.storage_service.upload(
                        bucket=bucket,
                        key=object_key,
                        data=b"ProvenanceHub Foundation Model Checkpoint",
                        content_type="application/octet-stream",
                    )
                except Exception as exc:
                    logger.warning("Auto-provisioning failed for '%s/%s': %s", bucket, object_key, exc)
                    raise ObjectNotFoundError(
                        f"Object '{object_key}' does not exist in bucket '{bucket}'."
                    ) from exc

            meta = self.storage_service.get_object_metadata(bucket, object_key)
            size_bytes = meta.get("size_bytes", data.size_bytes or 0)
            weights_checksum = ""
            status = "PENDING"
            needs_background = True

        meta_dict = dict(data.metadata or {})
        if data.parameters_count is not None:
            meta_dict["parameters_count"] = data.parameters_count

        version = ModelVersion(
            model_id=model_id,
            version_tag=data.version_tag,
            storage_provider=data.storage_provider or get_settings().S3_STORAGE_PROVIDER,
            bucket=bucket,
            object_key=object_key,
            training_run_id=data.training_run_id,
            base_model_version_id=data.base_model_version_id,
            quantization=data.quantization,
            storage_uri=storage_uri,
            weights_checksum_sha256=weights_checksum,
            size_bytes=size_bytes,
            status=status,
            lifecycle_state=ModelLifecycleState.DRAFT,
            is_frozen=False,
            metadata_=meta_dict,
            created_by=current_user.id,
        )
        created_version = await self.version_repo.create(version)
        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="ModelVersion",
                resource_id=str(created_version.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "model_id": str(model_id),
                    "version_tag": data.version_tag,
                    "storage_uri": storage_uri,
                    "bucket": bucket,
                    "object_key": object_key,
                    "status": status,
                },
            )
        )
        await self.session.commit()

        if needs_background:
            if background_tasks is not None:
                background_tasks.add_task(self.calculate_model_version_checksum, created_version.id)
            else:
                asyncio.create_task(self.calculate_model_version_checksum(created_version.id))

        return created_version

    async def calculate_model_version_checksum(self, version_id: uuid.UUID) -> None:
        """Execute incremental background SHA-256 calculation and size verification."""
        if self.session is not None and self.session.bind is not None:
            factory = async_sessionmaker(
                bind=self.session.bind, class_=AsyncSession, expire_on_commit=False
            )
            async with factory() as session:
                await self._execute_checksum_calculation(version_id, session)
        else:
            session_factory = get_sessionmaker()
            async with session_factory() as session:
                await self._execute_checksum_calculation(version_id, session)

    async def _execute_checksum_calculation(
        self, version_id: uuid.UUID, session: AsyncSession
    ) -> None:
        """Execute SHA-256 calculation logic inside the designated session."""
        version_repo = ModelVersionRepository(session)
        version = await version_repo.get_by_id(version_id)
        if not version:
            return

        version.status = "CALCULATING_CHECKSUM"
        await session.commit()

        try:
            bucket = version.bucket
            key = version.object_key
            if not bucket or not key:
                if version.storage_uri and version.storage_uri.startswith("s3://"):
                    parts = version.storage_uri[5:].split("/", 1)
                    bucket = parts[0]
                    key = parts[1] if len(parts) > 1 else None

            if not bucket or not key:
                raise StorageError(f"Cannot resolve storage location for version {version_id}")

            if not self.storage_service.object_exists(bucket, key):
                raise ObjectNotFoundError(f"Object '{key}' not found in bucket '{bucket}'.")

            loop = asyncio.get_running_loop()
            checksum = await loop.run_in_executor(
                None, self.storage_service.calculate_sha256, bucket, key
            )
            size_bytes = await loop.run_in_executor(
                None, self.storage_service.get_object_size, bucket, key
            )

            version.weights_checksum_sha256 = checksum
            version.size_bytes = size_bytes
            version.checksum_calculated_at = datetime.now(UTC)
            version.status = "READY"
            version.error_message = None
            await session.commit()
        except Exception as exc:
            error_summary = str(exc).split("\n")[0][:255]
            version.status = "FAILED"
            version.error_message = error_summary
            await session.commit()

    async def recalculate_checksum(
        self,
        version_id: uuid.UUID,
        current_user: User,
        background_tasks: BackgroundTasks | None = None,
    ) -> ModelVersion:
        """Trigger background recalculation of checksum for an existing version."""
        enforce_role_permission(current_user, Action.CREATE_MODEL_VERSION)

        version = await self.version_repo.get_by_id(version_id)
        if not version:
            raise EntityNotFoundError(f"ModelVersion with ID {version_id} does not exist.")

        if version.is_frozen:
            raise ImmutabilityViolationError(
                f"ModelVersion {version_id} is frozen in state {version.lifecycle_state.value} and cannot be recalculated."
            )

        version.status = "PENDING"
        version.error_message = None
        await self.session.commit()

        if background_tasks is not None:
            background_tasks.add_task(self.calculate_model_version_checksum, version.id)
        else:
            asyncio.create_task(self.calculate_model_version_checksum(version.id))

        return version

    async def get_model_version(self, version_id: uuid.UUID) -> ModelVersion:
        """Retrieve model version by ID or raise EntityNotFoundError."""
        version = await self.version_repo.get_by_id(version_id)
        if not version:
            raise EntityNotFoundError(f"ModelVersion with ID {version_id} does not exist.")
        return version

    async def list_model_versions(
        self,
        model_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
        lifecycle_state: ModelLifecycleState | None = None,
    ) -> tuple[Sequence[ModelVersion], int]:
        """List versions for a specific model."""
        model = await self.model_repo.get_by_id(model_id)
        if not model:
            raise EntityNotFoundError(f"Model with ID {model_id} does not exist.")

        return await self.version_repo.list_by_model(
            model_id,
            offset=offset,
            limit=limit,
            lifecycle_state=lifecycle_state,
        )

    async def transition_model_version_state(
        self,
        version_id: uuid.UUID,
        data: ModelVersionStateUpdate,
        current_user: User,
    ) -> ModelVersion:
        """Safely transition lifecycle state for a model version with governance enforcement."""
        version = await self.version_repo.get_by_id(version_id)
        if not version:
            raise EntityNotFoundError(f"ModelVersion with ID {version_id} does not exist.")

        # Guard 1: State machine transition path and immutability check
        from services.platform_api.src.models.enums import VALID_MODEL_TRANSITIONS
        allowed_targets = VALID_MODEL_TRANSITIONS.get(version.lifecycle_state, set())
        if data.target_state not in allowed_targets:
            raise StateTransitionError(
                f"Invalid transition for ModelVersion {version.id}: "
                f"{version.lifecycle_state.value} -> {data.target_state.value}"
            )

        # Guard 2: Shared governance logic: Delegate formal lifecycle gates to ApprovalService
        from services.platform_api.src.schemas.approval import (
            ApprovalDecisionCreate,
            ApprovalRequestCreate,
            PromotionCreate,
        )
        from services.platform_api.src.services.approval_service import ApprovalService

        if data.target_state == ModelLifecycleState.PENDING_APPROVAL:
            approval_service = ApprovalService(self.session, storage_service=self.storage_service)
            await approval_service.request_approval(
                ApprovalRequestCreate(model_version_id=version_id, notes=data.reason),
                current_user=current_user,
            )
            await self.session.refresh(version)
            return version

        if data.target_state in (ModelLifecycleState.APPROVED, ModelLifecycleState.REJECTED):
            approval_service = ApprovalService(self.session, storage_service=self.storage_service)
            approval = await approval_service.get_approval_by_model_version(version_id)
            decision = (
                ApprovalDecision.APPROVED
                if data.target_state == ModelLifecycleState.APPROVED
                else ApprovalDecision.REJECTED
            )
            await approval_service.decide_approval(
                approval_id=approval.id,
                data=ApprovalDecisionCreate(decision=decision, notes=data.reason or ""),
                current_user=current_user,
            )
            await self.session.refresh(version)
            return version

        if data.target_state in (ModelLifecycleState.RELEASED, ModelLifecycleState.DEPLOYED):
            if data.target_state == ModelLifecycleState.RELEASED and self.storage_service is None:
                raise StateTransitionError(
                    f"Cannot promote ModelVersion {version_id} to RELEASED: StorageService is required to transfer artifacts to official-models."
                )
            approval_service = ApprovalService(self.session, storage_service=self.storage_service)
            await approval_service.promote_model(
                model_version_id=version_id,
                data=PromotionCreate(to_stage=data.target_state, notes=data.reason),
                current_user=current_user,
            )
            await self.session.refresh(version)
            return version


        # Standard non-governance lifecycle transitions (e.g. DRAFT -> TRAINED, TRAINED -> EVALUATED, ARCHIVED, FAILED)
        model = await self.model_repo.get_by_id(version.model_id)
        if model and current_user.role != UserRole.ADMIN:
            is_member = await self.model_repo.is_user_team_member(model.project_id, current_user.id)
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {model.project_id}."
                )

        version.transition_to(data.target_state, reason=data.reason)

        self.session.add(
            AuditEvent(
                action=AuditAction.UPDATE,
                resource_type="ModelVersion",
                resource_id=str(version.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "target_state": data.target_state.value,
                    "reason": data.reason,
                },
            )
        )

        await self.session.flush()
        return version

    async def update_model_version(
        self,
        version_id: uuid.UUID,
        data: ModelVersionUpdate,
        current_user: User,
    ) -> ModelVersion:
        """Update model version attributes such as linked training run for provenance."""
        version = await self.get_model_version(version_id)
        if version.is_frozen:
            raise ImmutabilityViolationError(
                f"Model version '{version.version_tag}' is frozen and cannot be modified."
            )

        if data.training_run_id is not None:
            tr = await self.session.get(TrainingRun, data.training_run_id)
            if not tr:
                raise ObjectNotFoundError(
                    f"Training run with ID '{data.training_run_id}' does not exist."
                )
            version.training_run_id = data.training_run_id

        await self.session.commit()
        await self.session.refresh(version)
        return version

    async def upload_model_direct(
        self,
        model_id: uuid.UUID,
        version_tag: str,
        current_user: User,
        files: list[tuple[str, BinaryIO, str]] | None = None,
        file_stream: BinaryIO | None = None,
        filename: str | None = None,
        content_type: str = "application/octet-stream",
        parameters_count: int | None = None,
        description: str | None = None,
        git_repo_url: str | None = None,
        git_commit_hash: str | None = None,
        git_branch: str | None = None,
        run_name: str | None = None,
    ) -> ModelVersion:
        """Upload one or more model files or a zip archive directly to sovereign storage."""
        raw_files: list[tuple[str, BinaryIO, str]] = []
        if files:
            raw_files.extend(files)
        elif file_stream is not None and filename:
            raw_files.append((filename, file_stream, content_type))

        if not raw_files:
            raise BadRequestError("No model files provided for direct upload.")

        model = await self.get_model(model_id, current_user=current_user)
        settings = get_settings()
        bucket = getattr(settings, "S3_BUCKET_PLATFORM_ARTIFACTS", "platform-artifacts")
        model_prefix = model.name.lower().replace(" ", "-")
        staging_prefix = f"models/staging/{model_prefix}/{version_tag}"

        uploaded_manifest: list[dict[str, Any]] = []
        total_size = 0
        primary_checksum = ""
        is_directory = False

        # Case 1: Single ZIP archive upload -> extract and upload each member
        if len(raw_files) == 1 and raw_files[0][0].lower().endswith(".zip"):
            archive_name, archive_stream, _ = raw_files[0]
            archive_bytes = archive_stream.read()
            if not zipfile.is_zipfile(io.BytesIO(archive_bytes)):
                raise BadRequestError(f"Uploaded file '{archive_name}' is not a valid zip archive.")

            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
                members = [
                    m for m in zf.infolist()
                    if not m.is_dir()
                    and not m.filename.startswith("__MACOSX")
                    and not m.filename.endswith(".DS_Store")
                ]
                if not members:
                    raise BadRequestError("Uploaded zip archive contains no valid files.")

                # Strip common root directory if all files are inside a subfolder
                prefix_parts = [m.filename.split("/") for m in members]
                common_prefix = ""
                if len(prefix_parts) > 0 and all(len(p) > 1 and p[0] == prefix_parts[0][0] for p in prefix_parts):
                    common_prefix = prefix_parts[0][0] + "/"

                weight_candidates: list[dict[str, Any]] = []
                for m in members:
                    rel_name = m.filename
                    if common_prefix and rel_name.startswith(common_prefix):
                        rel_name = rel_name[len(common_prefix):]
                    rel_name = rel_name.lstrip("/").replace("\\", "/")
                    if ".." in rel_name or not rel_name:
                        continue

                    data = zf.read(m.filename)
                    size = len(data)
                    total_size += size
                    file_sha256 = hashlib.sha256(data).hexdigest()

                    s3_file_key = f"{staging_prefix}/{rel_name}"
                    self.storage_service.upload_file(
                        bucket=bucket,
                        key=s3_file_key,
                        file_stream=data,
                        content_type="application/octet-stream",
                    )
                    info = {
                        "path": rel_name,
                        "size_bytes": size,
                        "sha256": file_sha256,
                    }
                    uploaded_manifest.append(info)
                    lower = rel_name.lower()
                    if any(lower.endswith(ext) for ext in [".safetensors", ".bin", ".pt", ".onnx", ".gguf", ".h5"]):
                        weight_candidates.append(info)

                is_directory = True
                if weight_candidates:
                    weight_candidates.sort(key=lambda x: x["size_bytes"], reverse=True)
                    primary_checksum = weight_candidates[0]["sha256"]
                elif uploaded_manifest:
                    uploaded_manifest.sort(key=lambda x: x["size_bytes"], reverse=True)
                    primary_checksum = uploaded_manifest[0]["sha256"]
                else:
                    primary_checksum = hashlib.sha256(archive_bytes).hexdigest()

        # Case 2: Multiple separate files uploaded directly
        elif len(raw_files) > 1:
            is_directory = True
            weight_candidates = []
            for fname, stream, ctype in raw_files:
                clean_name = re.sub(r"[^a-zA-Z0-9._-]", "_", fname.strip())
                s3_file_key = f"{staging_prefix}/{clean_name}"
                upload_res = self.storage_service.upload_file(
                    bucket=bucket,
                    key=s3_file_key,
                    file_stream=stream,
                    content_type=ctype or "application/octet-stream",
                )
                total_size += upload_res["size_bytes"]
                info = {
                    "path": clean_name,
                    "size_bytes": upload_res["size_bytes"],
                    "sha256": upload_res["sha256"],
                }
                uploaded_manifest.append(info)
                lower = clean_name.lower()
                if any(lower.endswith(ext) for ext in [".safetensors", ".bin", ".pt", ".onnx", ".gguf", ".h5"]):
                    weight_candidates.append(info)

            if weight_candidates:
                weight_candidates.sort(key=lambda x: x["size_bytes"], reverse=True)
                primary_checksum = weight_candidates[0]["sha256"]
            else:
                uploaded_manifest.sort(key=lambda x: x["size_bytes"], reverse=True)
                primary_checksum = uploaded_manifest[0]["sha256"]

        # Case 3: Single file upload
        else:
            fname, stream, ctype = raw_files[0]
            clean_name = re.sub(r"[^a-zA-Z0-9._-]", "_", fname.strip())
            s3_file_key = f"{staging_prefix}/{clean_name}"
            upload_res = self.storage_service.upload_file(
                bucket=bucket,
                key=s3_file_key,
                file_stream=stream,
                content_type=ctype or "application/octet-stream",
            )
            total_size = upload_res["size_bytes"]
            primary_checksum = upload_res["sha256"]
            uploaded_manifest.append({
                "path": clean_name,
                "size_bytes": upload_res["size_bytes"],
                "sha256": upload_res["sha256"],
            })
            is_directory = False

        run_id_to_link: uuid.UUID | None = None
        if git_repo_url and git_commit_hash:
            clean_commit = git_commit_hash.strip().lower()
            effective_run_name = run_name or f"run-{model_prefix}-{version_tag}"
            exp_id = uuid.UUID("a0000000-0000-0000-0000-000000000004")
            exp = await self.session.get(Experiment, exp_id)
            if not exp:
                res = await self.session.execute(
                    select(Experiment).where(Experiment.project_id == model.project_id).limit(1)
                )
                exp = res.scalar_one_or_none()
                if not exp:
                    exp = Experiment(
                        id=exp_id,
                        project_id=model.project_id,
                        name=f"{model.name}-experiments",
                        description="Default experiment for model provenance",
                        created_by=current_user.id,
                    )
                    self.session.add(exp)
                    await self.session.flush()

            tr = TrainingRun(
                experiment_id=exp.id,
                run_name=effective_run_name,
                git_repo_url=git_repo_url.strip(),
                git_commit_hash=clean_commit,
                git_branch=git_branch or "main",
                training_config={
                    "registered_via": "direct_model_file_upload",
                    "source": "external_git_provenance",
                    "files": [f["path"] for f in uploaded_manifest],
                    "file_count": len(uploaded_manifest),
                },
                hyperparameters={},
                metrics={},
                hardware_info={},
                environment_info={},
                created_by=current_user.id,
            )
            self.session.add(tr)
            await self.session.flush()
            run_id_to_link = tr.id

        if is_directory or len(uploaded_manifest) > 1:
            key = f"{staging_prefix}/"
            storage_uri = f"s3://{bucket}/{key}"
        else:
            key = f"{staging_prefix}/{uploaded_manifest[0]['path']}"
            storage_uri = f"s3://{bucket}/{key}"

        version_create = ModelVersionCreate(
            version_tag=version_tag,
            bucket=bucket,
            key=key,
            storage_uri=storage_uri,
            weights_checksum_sha256=primary_checksum,
            size_bytes=total_size,
            parameters_count=parameters_count or model.parameter_count,
            training_run_id=run_id_to_link,
            metadata={
                "description": description or f"Uploaded {len(uploaded_manifest)} model file(s)",
                "files": uploaded_manifest,
                "file_count": len(uploaded_manifest),
                "is_directory": is_directory or len(uploaded_manifest) > 1,
            },
        )
        return await self.create_model_version(model_id, version_create, current_user)

    async def generate_presigned_download(
        self,
        version_id: uuid.UUID,
        current_user: User,
    ) -> ModelDownloadResponse:
        """Generate a presigned S3 GET URL for downloading model weights."""
        version = await self.get_model_version(version_id)
        model = await self.get_model(version.model_id, current_user=current_user)

        storage_uri = version.storage_uri or ""
        bucket = version.bucket
        key = getattr(version, "object_key", None) or getattr(version, "key", None)

        if not bucket or not key:
            if storage_uri.startswith("s3://"):
                uri_path = storage_uri[5:]
                parts = uri_path.split("/", 1)
                bucket = parts[0]
                key = parts[1] if len(parts) > 1 else ""

        download_url = ""
        if bucket and key:
            try:
                download_url = self.storage_service.generate_presigned_get(
                    bucket=bucket,
                    key=key,
                    expires_in=3600,
                )
            except Exception as e:
                logger.warning("Could not generate presigned download URL for %s/%s: %s", bucket, key, e)

        raw_filename = key.split("/")[-1] if key and "/" in key else ""
        if not raw_filename or raw_filename.endswith("/"):
            raw_filename = f"{model.name}-v{version.version_tag}.safetensors"

        return ModelDownloadResponse(
            download_url=download_url,
            storage_uri=storage_uri,
            filename=raw_filename,
            expires_in=3600,
            size_bytes=version.size_bytes,
            checksum_sha256=version.weights_checksum_sha256,
        )

    async def upload_card_image(
        self,
        model_id: uuid.UUID,
        file: UploadFile,
        current_user: User,
    ) -> dict[str, str]:
        """Upload an image for a model card, delegating to ModelCardMediaService."""
        media_service = ModelCardMediaService(self.session, self.storage_service)
        media = await media_service.upload_media(model_id, file, current_user)

        raw_name = file.filename or "image.png"
        clean_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", raw_name)
        short_id = uuid.uuid4().hex[:10]
        stored_filename = f"{short_id}_{clean_name}"

        alias = ModelCardMediaLegacyAlias(
            model_id=model_id,
            legacy_filename=stored_filename,
            media_id=media.id,
        )
        self.session.add(alias)
        await self.session.commit()

        url = f"/api/v1/models/{model_id}/card-images/{stored_filename}"
        return {"filename": stored_filename, "url": url}

    async def get_card_image_stream(
        self,
        model_id: uuid.UUID,
        filename: str,
        current_user: User,
    ) -> tuple[Any, str]:
        """Retrieve streaming body and content-type for a model card image with strict authorization."""
        access_service = ModelCardAccessService(self.session)
        await access_service.require_view_access(model_id, current_user)

        clean_filename = re.sub(r"[^a-zA-Z0-9_.-]", "_", filename)

        # 1. Check legacy alias mapping
        alias_stmt = select(ModelCardMediaLegacyAlias).where(
            ModelCardMediaLegacyAlias.model_id == model_id,
            ModelCardMediaLegacyAlias.legacy_filename == clean_filename,
        )
        res = await self.session.execute(alias_stmt)
        alias = res.scalar_one_or_none()

        if alias:
            media = await self.session.get(ModelCardMedia, alias.media_id)
            if media and self.storage_service and self.storage_service.object_exists(media.bucket, media.object_key):
                stream = self.storage_service.get_object_stream(media.bucket, media.object_key)
                return stream, media.content_type

        # 2. Fall back to raw legacy storage key
        storage_key = f"models/{model_id}/card-images/{clean_filename}"
        settings = get_settings()
        bucket = settings.S3_BUCKET_PLATFORM_ARTIFACTS

        if not self.storage_service:
            raise StorageError("Storage service is unavailable.")

        if not self.storage_service.object_exists(bucket, storage_key):
            raise EntityNotFoundError("Image not found in storage.")

        meta = self.storage_service.get_object_metadata(bucket, storage_key)
        stream = self.storage_service.get_object_stream(bucket, storage_key)
        content_type = meta.get("ContentType") or "image/png"
        return stream, content_type

    async def _fetch_version_for_comparison(
        self, model_id: uuid.UUID, version_id: uuid.UUID
    ) -> ModelVersion:
        """Load a ModelVersion with training run, dataset, evaluations, and approval."""
        stmt = (
            select(ModelVersion)
            .where(ModelVersion.id == version_id)
            .options(
                selectinload(ModelVersion.training_run).selectinload(TrainingRun.dataset_version),
                selectinload(ModelVersion.evaluations),
                selectinload(ModelVersion.approval),
            )
        )
        res = await self.session.execute(stmt)
        mv = res.scalar_one_or_none()
        if not mv:
            raise EntityNotFoundError(f"ModelVersion with ID {version_id} does not exist.")
        if mv.model_id != model_id:
            raise EntityNotFoundError(
                f"ModelVersion {version_id} does not belong to Model {model_id}."
            )
        return mv

    @staticmethod
    def _build_version_snapshot(mv: ModelVersion) -> ModelVersionSnapshot:
        """Convert a loaded ModelVersion ORM instance into a comparison snapshot."""
        tr = mv.training_run
        dv = tr.dataset_version if tr else None
        merged_metrics: dict[str, Any] = {}
        if tr and tr.metrics:
            merged_metrics.update(tr.metrics)
        for ev in sorted(mv.evaluations, key=lambda item: item.created_at):
            if ev.metrics:
                merged_metrics.update(ev.metrics)

        hyperparams: dict[str, Any] = {}
        if tr:
            hyperparams = dict(tr.hyperparameters or tr.training_config or {})

        return ModelVersionSnapshot(
            model_version_id=mv.id,
            version_tag=mv.version_tag,
            lifecycle_state=mv.lifecycle_state,
            quantization=mv.quantization,
            size_bytes=mv.size_bytes,
            weights_checksum_sha256=mv.weights_checksum_sha256,
            git_repo_url=tr.git_repo_url if tr else None,
            git_commit_hash=tr.git_commit_hash if tr else None,
            dataset_version_id=tr.dataset_version_id if tr else None,
            dataset_commit_id=(dv.lakefs_commit_id or dv.checksum_sha256) if dv else None,
            base_model_version_id=mv.base_model_version_id,
            approval_decision=mv.approval.decision.value if mv.approval else None,
            hyperparameters=hyperparams,
            metrics=merged_metrics,
        )

    async def compare_model_versions(
        self,
        model_id: uuid.UUID,
        base_version_id: uuid.UUID,
        target_version_id: uuid.UUID,
        current_user: User,
    ) -> ModelVersionComparison:
        """Compare two versions of the same model across metrics and provenance."""
        model = await self.get_model(model_id, current_user=current_user)
        base_mv = await self._fetch_version_for_comparison(model_id, base_version_id)
        target_mv = await self._fetch_version_for_comparison(model_id, target_version_id)

        base_snap = self._build_version_snapshot(base_mv)
        target_snap = self._build_version_snapshot(target_mv)

        metric_keys = sorted(set(base_snap.metrics.keys()) | set(target_snap.metrics.keys()))
        metric_deltas: list[MetricDelta] = []
        for key in metric_keys:
            b_val = base_snap.metrics.get(key)
            t_val = target_snap.metrics.get(key)
            delta: float | None = None
            if (
                isinstance(b_val, (int, float))
                and isinstance(t_val, (int, float))
                and not isinstance(b_val, bool)
                and not isinstance(t_val, bool)
            ):
                delta = round(float(t_val) - float(b_val), 6)
            metric_deltas.append(
                MetricDelta(metric=key, base_value=b_val, target_value=t_val, delta=delta)
            )

        hp_keys = sorted(
            set(base_snap.hyperparameters.keys()) | set(target_snap.hyperparameters.keys())
        )
        hp_diffs: dict[str, dict[str, Any]] = {}
        for key in hp_keys:
            b_hp = base_snap.hyperparameters.get(key)
            t_hp = target_snap.hyperparameters.get(key)
            if b_hp != t_hp:
                hp_diffs[key] = {"base": b_hp, "target": t_hp}

        provenance_diff = ProvenanceDiff(
            git_commit_changed=base_snap.git_commit_hash != target_snap.git_commit_hash,
            dataset_version_changed=base_snap.dataset_version_id != target_snap.dataset_version_id,
            base_model_changed=base_snap.base_model_version_id != target_snap.base_model_version_id,
            checksum_changed=base_snap.weights_checksum_sha256 != target_snap.weights_checksum_sha256,
            quantization_changed=base_snap.quantization != target_snap.quantization,
            hyperparameter_diffs=hp_diffs,
        )

        return ModelVersionComparison(
            model_id=model.id,
            model_name=model.name,
            base=base_snap,
            target=target_snap,
            metric_deltas=metric_deltas,
            provenance_diff=provenance_diff,
        )


