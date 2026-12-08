"""Business logic and domain service for TrainingRun management and MLflow synchronization."""

import math
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import (
    AuthorizationError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    StateTransitionError,
)
from services.platform_api.src.core.metrics import record_training_registration
from services.platform_api.src.core.security.rbac import Action, enforce_role_permission
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    AuditAction,
    ModelLifecycleState,
    RunStatus,
    UserRole,
)
from services.platform_api.src.models.experiment import TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.user import User
from services.platform_api.src.repositories.dataset_repository import DatasetVersionRepository
from services.platform_api.src.repositories.experiment_repository import (
    ExperimentRepository,
    TrainingRunRepository,
)
from services.platform_api.src.repositories.model_repository import ModelVersionRepository
from services.platform_api.src.schemas.run import (
    RunArtifactLog,
    RunMetricLog,
    RunStatusUpdate,
    TrainingRunCreate,
)
from services.platform_api.src.services.mlflow_service import MLflowService

TERMINAL_STATUSES = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.KILLED}


class TrainingRunService:
    """Service encapsulating TrainingRun orchestration and MLflow tracking synchronization."""

    def __init__(
        self,
        session: AsyncSession,
        mlflow_service: MLflowService,
        run_repo: TrainingRunRepository | None = None,
        experiment_repo: ExperimentRepository | None = None,
        dataset_version_repo: DatasetVersionRepository | None = None,
        model_version_repo: ModelVersionRepository | None = None,
    ) -> None:
        self.session = session
        self.mlflow_service = mlflow_service
        self.run_repo = run_repo or TrainingRunRepository(session)
        self.experiment_repo = experiment_repo or ExperimentRepository(session)
        self.dataset_version_repo = dataset_version_repo or DatasetVersionRepository(session)
        self.model_version_repo = model_version_repo or ModelVersionRepository(session)

    async def _check_project_authorization(self, project_id: uuid.UUID, current_user: User) -> None:
        """Verify user has access to project (admin or team member)."""
        if current_user.role != UserRole.ADMIN:
            is_member = await self.experiment_repo.is_user_team_member(project_id, current_user.id)
            if not is_member:
                raise AuthorizationError(
                    f"User {current_user.id} is not a member of the team owning project {project_id}."
                )

    async def create_run(self, data: TrainingRunCreate, current_user: User) -> TrainingRun:
        """Register a new TrainingRun, map or generate MLflow run_id, and sync parameters."""
        enforce_role_permission(current_user, Action.CREATE_RUN)

        experiment = await self.experiment_repo.get_by_id(data.experiment_id)
        if not experiment:
            raise EntityNotFoundError(f"Experiment with ID {data.experiment_id} does not exist.")

        await self._check_project_authorization(experiment.project_id, current_user)

        if data.dataset_version_id is not None:
            dataset_version = await self.dataset_version_repo.get_by_id(data.dataset_version_id)
            if not dataset_version:
                raise EntityNotFoundError(
                    f"DatasetVersion with ID {data.dataset_version_id} does not exist."
                )

        if data.base_model_version_id is not None:
            model_version = await self.model_version_repo.get_by_id(data.base_model_version_id)
            if not model_version:
                raise EntityNotFoundError(
                    f"ModelVersion with ID {data.base_model_version_id} does not exist."
                )

        mlflow_run_id: str
        if data.mlflow_run_id:
            existing = await self.run_repo.get_by_mlflow_run_id(data.mlflow_run_id)
            if existing:
                raise EntityAlreadyExistsError(
                    f"TrainingRun with MLflow run ID '{data.mlflow_run_id}' already exists."
                )
            mlflow_run_id = data.mlflow_run_id
        else:
            tags: dict[str, str] = {
                "project_id": str(experiment.project_id),
                "experiment_id": str(experiment.id),
                "created_by": str(current_user.id),
                "git_repo_url": data.git_repo_url,
                "git_commit_hash": data.git_commit_hash,
            }
            if data.git_branch:
                tags["git_branch"] = data.git_branch
            if data.dataset_version_id:
                tags["dataset_version_id"] = str(data.dataset_version_id)
            if data.base_model_version_id:
                tags["base_model_version_id"] = str(data.base_model_version_id)

            mlflow_run_id = await self.mlflow_service.create_run(
                experiment_name=experiment.name,
                run_name=data.run_name,
                tags=tags,
            )

        if data.hyperparameters:
            await self.mlflow_service.log_params(mlflow_run_id, data.hyperparameters)

        if data.training_config:
            config_params = {f"config.{k}": v for k, v in data.training_config.items()}
            await self.mlflow_service.log_params(mlflow_run_id, config_params)

        run = TrainingRun(
            experiment_id=data.experiment_id,
            run_name=data.run_name,
            mlflow_run_id=mlflow_run_id,
            dataset_version_id=data.dataset_version_id,
            base_model_version_id=data.base_model_version_id,
            git_repo_url=data.git_repo_url,
            git_commit_hash=data.git_commit_hash,
            git_branch=data.git_branch,
            training_config=data.training_config,
            hyperparameters=data.hyperparameters,
            metrics={},
            hardware_info=data.hardware_info,
            environment_info=data.environment_info,
            status=RunStatus.PENDING,
            created_by=current_user.id,
        )
        created_run = await self.run_repo.create(run)
        record_training_registration(
            project_id=str(experiment.project_id),
            status=created_run.status.value,
        )
        self.session.add(
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="TrainingRun",
                resource_id=str(created_run.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "experiment_id": str(data.experiment_id),
                    "run_name": data.run_name,
                    "mlflow_run_id": mlflow_run_id,
                },
            )
        )
        await self.session.flush()
        return created_run

    async def get_run(self, run_id: uuid.UUID, current_user: User | None = None) -> TrainingRun:
        """Fetch a TrainingRun by primary key or raise EntityNotFoundError."""
        run = await self.run_repo.get_by_id(run_id)
        if not run:
            raise EntityNotFoundError(f"TrainingRun with ID {run_id} does not exist.")

        if current_user and current_user.role not in (UserRole.ADMIN, UserRole.AUDITOR):
            experiment = await self.experiment_repo.get_by_id(run.experiment_id)
            if experiment:
                is_member = await self.experiment_repo.is_user_team_member(
                    experiment.project_id, current_user.id
                )
                if not is_member:
                    raise AuthorizationError(
                        f"User {current_user.id} does not have access to training run {run_id}."
                    )

        return run

    async def list_runs(
        self,
        experiment_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
        status: RunStatus | None = None,
    ) -> tuple[Sequence[TrainingRun], int]:
        """Fetch paginated training runs for an experiment."""
        return await self.run_repo.list_by_experiment(
            experiment_id, offset=offset, limit=limit, status=status
        )

    async def list_all_runs(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        status: RunStatus | None = None,
    ) -> tuple[Sequence[TrainingRun], int]:
        """Fetch paginated training runs across all experiments."""
        return await self.run_repo.list_all(offset=offset, limit=limit, status=status)


    async def log_metrics(
        self, run_id: uuid.UUID, data: RunMetricLog, current_user: User
    ) -> TrainingRun:
        """Log numeric metrics to MLflow and update stored metrics on the TrainingRun."""
        run = await self.get_run(run_id)
        experiment = await self.experiment_repo.get_by_id(run.experiment_id)
        if experiment:
            await self._check_project_authorization(experiment.project_id, current_user)

        if run.status in TERMINAL_STATUSES:
            raise StateTransitionError(
                f"Cannot log metrics to run {run_id} in terminal status {run.status.value}."
            )

        if run.status == RunStatus.PENDING:
            run.status = RunStatus.RUNNING
            run.started_at = datetime.now(UTC)

        if run.mlflow_run_id:
            await self.mlflow_service.log_metrics(
                run.mlflow_run_id,
                metrics=data.metrics,
                step=data.step,
                timestamp=data.timestamp,
            )

        updated_metrics = dict(run.metrics or {})
        updated_metrics.update(data.metrics)

        # Update specific high-level metrics for dashboard telemetry
        if data.step is not None:
            updated_metrics["current_step"] = data.step

        if "loss" in data.metrics:
            loss_val = float(data.metrics["loss"])
            updated_metrics["current_loss"] = loss_val
            current_best_loss = updated_metrics.get("best_loss")
            if current_best_loss is None or loss_val < float(current_best_loss):
                updated_metrics["best_loss"] = loss_val

        if "accuracy" in data.metrics:
            acc_val = float(data.metrics["accuracy"])
            updated_metrics["current_accuracy"] = acc_val
            current_best_acc = updated_metrics.get("best_accuracy")
            if current_best_acc is None or acc_val > float(current_best_acc):
                updated_metrics["best_accuracy"] = acc_val

        if "val_loss" in data.metrics:
            updated_metrics["val_loss"] = float(data.metrics["val_loss"])

        if "val_accuracy" in data.metrics:
            updated_metrics["val_accuracy"] = float(data.metrics["val_accuracy"])

        # Maintain chronologically ordered step history for plotting
        history = list(updated_metrics.get("history") or [])
        step_val = (
            data.step
            if data.step is not None
            else (history[-1]["step"] + 1 if history and "step" in history[-1] else 0)
        )
        point: dict[str, Any] = {"step": step_val, **data.metrics}
        if data.timestamp:
            point["timestamp"] = data.timestamp
        history.append(point)
        updated_metrics["history"] = history

        run.metrics = updated_metrics

        await self.session.flush()
        return run

    async def log_artifact(
        self, run_id: uuid.UUID, data: RunArtifactLog, current_user: User
    ) -> TrainingRun:
        """Log storage artifact reference to MLflow and record on the TrainingRun."""
        run = await self.get_run(run_id)
        experiment = await self.experiment_repo.get_by_id(run.experiment_id)
        if experiment:
            await self._check_project_authorization(experiment.project_id, current_user)

        if run.mlflow_run_id:
            await self.mlflow_service.log_artifact_reference(
                run_id=run.mlflow_run_id,
                artifact_path=data.artifact_path,
                storage_uri=data.storage_uri,
                checksum=data.checksum_sha256,
            )

        logged_artifacts = list(run.training_config.get("logged_artifacts", []))
        logged_artifacts.append(
            {
                "artifact_path": data.artifact_path,
                "storage_uri": data.storage_uri,
                "checksum_sha256": data.checksum_sha256,
                "size_bytes": data.size_bytes,
                "logged_at": datetime.now(UTC).isoformat(),
            }
        )
        updated_config = dict(run.training_config)
        updated_config["logged_artifacts"] = logged_artifacts
        run.training_config = updated_config

        await self.session.flush()
        return run

    async def update_run_status(
        self, run_id: uuid.UUID, data: RunStatusUpdate, current_user: User
    ) -> TrainingRun:
        """Update run status, record lifecycle timestamps, and propagate to MLflow."""
        run = await self.get_run(run_id)
        experiment = await self.experiment_repo.get_by_id(run.experiment_id)
        if experiment:
            await self._check_project_authorization(experiment.project_id, current_user)

        if run.status in TERMINAL_STATUSES:
            raise StateTransitionError(
                f"Cannot alter status of run {run_id} already in terminal state {run.status.value}."
            )

        now = datetime.now(UTC)
        if data.status == RunStatus.RUNNING:
            if not run.started_at:
                run.started_at = now
            run.status = RunStatus.RUNNING
        elif data.status in TERMINAL_STATUSES:
            if not run.started_at:
                run.started_at = now
            run.ended_at = now
            run.status = data.status
            if data.error_message:
                updated_env = dict(run.environment_info or {})
                updated_env["error_message"] = data.error_message
                run.environment_info = updated_env

        if run.mlflow_run_id:
            await self.mlflow_service.set_terminated(run_id=run.mlflow_run_id, status=data.status)

        self.session.add(
            AuditEvent(
                action=AuditAction.UPDATE,
                resource_type="TrainingRun",
                resource_id=str(run.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "status": run.status.value,
                    "error_message": data.error_message,
                },
            )
        )

        await self.session.flush()
        return run

    async def seed_mock_data(
        self,
        run_id: uuid.UUID,
        current_user: User,
        status: RunStatus = RunStatus.RUNNING,
        reset_empty: bool = False,
    ) -> TrainingRun:
        """Seed realistic simulated training curve telemetry or reset to empty."""
        run = await self.get_run(run_id)
        experiment = await self.experiment_repo.get_by_id(run.experiment_id)
        if experiment:
            await self._check_project_authorization(experiment.project_id, current_user)

        if reset_empty:
            run.status = RunStatus.PENDING
            run.started_at = None
            run.ended_at = None
            run.metrics = {}
            cfg = dict(run.training_config or {})
            cfg.pop("base_model_name", None)
            cfg.pop("logged_artifacts", None)
            run.training_config = cfg
            # Delete any candidate model versions created by mock runs
            stmt_del = select(ModelVersion).where(ModelVersion.training_run_id == run.id)
            for mv in (await self.session.execute(stmt_del)).scalars().all():
                await self.session.delete(mv)
            await self.session.flush()
            return run

        now = datetime.now(UTC)
        total_steps = 2500
        current_step = 2500 if status == RunStatus.COMPLETED else 2000

        # Ensure upstream dataset is linked for full lineage provenance
        config = dict(run.training_config or {})

        if not run.dataset_version_id:
            stmt_dv = (
                select(DatasetVersion.id, DatasetVersion.version_tag, Dataset.name)
                .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
                .order_by(DatasetVersion.created_at.desc())
                .limit(1)
            )
            dv_row = (await self.session.execute(stmt_dv)).first()
            if dv_row:
                dv_id, dv_tag, d_name = dv_row
                run.dataset_version_id = dv_id
                config["dataset_name"] = d_name
                config["dataset_version_tag"] = dv_tag
        elif "dataset_name" not in config:
            stmt_dv = (
                select(DatasetVersion.version_tag, Dataset.name)
                .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
                .where(DatasetVersion.id == run.dataset_version_id)
            )
            dv_row = (await self.session.execute(stmt_dv)).first()
            if dv_row:
                config["dataset_version_tag"] = dv_row[0]
                config["dataset_name"] = dv_row[1]

        steps = [
            100, 200, 300, 400, 500, 600, 700, 800, 900, 1000,
            1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800, 1900, 2000,
        ]
        if status == RunStatus.COMPLETED:
            steps.extend([2100, 2200, 2300, 2400, 2500])

        base_time = int((now.timestamp() - len(steps) * 180) * 1000)
        history: list[dict[str, Any]] = []

        for i, s in enumerate(steps):
            ratio = s / total_steps
            t_loss = round(0.28 + 3.1 * math.exp(-2.6 * ratio) + 0.015 * math.sin(i * 1.7), 4)
            v_loss = round(t_loss * 1.12 + 0.02 + 0.01 * math.cos(i * 1.3), 4)
            t_acc = round(min(0.94, 0.12 + 0.82 * (1.0 - math.exp(-2.8 * ratio)) + 0.008 * math.sin(i * 1.2)), 4)
            v_acc = round(max(0.10, t_acc - 0.025 - 0.005 * math.cos(i)), 4)
            v_perp = round(math.exp(min(v_loss, 3.0)), 2)
            lr = round(0.0002 * (0.5 * (1 + math.cos(math.pi * ratio))), 7)
            t_speed = int(3800 + 120 * math.sin(i))

            pt = {
                "step": s,
                "loss": t_loss,
                "val_loss": v_loss,
                "accuracy": t_acc,
                "val_accuracy": v_acc,
                "val_perplexity": v_perp,
                "learning_rate": lr,
                "tokens_per_sec": t_speed,
                "timestamp": base_time + i * 180000,
            }
            history.append(pt)

        latest = history[-1]
        best_l = min(h["loss"] for h in history)
        best_a = max(h["accuracy"] for h in history)

        run.status = status
        run.started_at = datetime.fromtimestamp(base_time / 1000, tz=UTC)
        if status == RunStatus.COMPLETED:
            run.ended_at = now
            # Automatically create and link candidate model version in catalog
            stmt_mv = select(ModelVersion).where(ModelVersion.training_run_id == run.id)
            existing_mv = (await self.session.execute(stmt_mv)).scalar_one_or_none()
            if not existing_mv:
                stmt_m = (
                    select(Model.id, Model.name)
                    .where(Model.name.ilike("%ocr%") | Model.name.ilike("%vision%"))
                    .limit(1)
                )
                m_row = (await self.session.execute(stmt_m)).first()
                if not m_row:
                    stmt_m = select(Model.id, Model.name).order_by(Model.created_at.asc()).limit(1)
                    m_row = (await self.session.execute(stmt_m)).first()
                if m_row:
                    model_id, model_name = m_row
                    candidate_tag = "1.1.0-checkpoint"
                    storage_uri = f"s3://official-models/{model_name.lower()}/{candidate_tag}/model.safetensors"
                    new_mv = ModelVersion(
                        model_id=model_id,
                        version_tag=candidate_tag,
                        training_run_id=run.id,
                        lifecycle_state=ModelLifecycleState.TRAINED,
                        storage_provider=get_settings().S3_STORAGE_PROVIDER,
                        storage_uri=storage_uri,
                        weights_checksum_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                        size_bytes=4823449600,
                        status="READY",
                        created_by=current_user.id,
                    )
                    self.session.add(new_mv)
                    config["base_model_name"] = model_name
            else:
                stmt_m = select(Model.name).where(Model.id == existing_mv.model_id)
                m_name = (await self.session.execute(stmt_m)).scalar_one_or_none()
                if m_name:
                    config["base_model_name"] = m_name

            # Add checkpoint artifact to training_config
            logged_artifacts = list(config.get("logged_artifacts", []))
            if not any(a.get("artifact_path") == "checkpoints/best_model.safetensors" for a in logged_artifacts):
                logged_artifacts.append({
                    "artifact_path": "checkpoints/best_model.safetensors",
                    "storage_uri": f"s3://official-models/{run.run_name}/best_model.safetensors",
                    "checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                    "size_bytes": 4823449600,
                    "logged_at": now.isoformat(),
                })
                config["logged_artifacts"] = logged_artifacts
        else:
            run.ended_at = None

        run.training_config = config

        run.metrics = {
            "current_step": current_step,
            "total_steps": total_steps,
            "loss": latest["loss"],
            "current_loss": latest["loss"],
            "best_loss": best_l,
            "val_loss": latest["val_loss"],
            "accuracy": latest["accuracy"],
            "current_accuracy": latest["accuracy"],
            "best_accuracy": best_a,
            "val_accuracy": latest["val_accuracy"],
            "tokens_per_sec": latest["tokens_per_sec"],
            "val_perplexity": latest["val_perplexity"],
            "history": history,
        }

        hw = dict(run.hardware_info or {})
        hw.setdefault("gpu_type", "Nvidia 5090 24G")
        hw.setdefault("gpu_count", 1)
        hw.setdefault("cluster_name", "h200-sharif")
        hw.setdefault("node_count", 1)
        hw.setdefault("gpu_utilization_pct", 96.5)
        hw.setdefault("vram_used_gb", 21.8)
        hw.setdefault("vram_total_gb", 24.0)
        hw.setdefault("power_watts", 465)
        hw.setdefault("temperature_c", 66)
        run.hardware_info = hw

        env = dict(run.environment_info or {})
        env.setdefault("framework", "PyTorch 2.4.0 + CUDA 12.4")
        env.setdefault("deepspeed", "ZeRO-Stage 3")
        env.setdefault("flash_attention", "v2.6.3")
        env.setdefault("python_version", "3.11.9")
        env.setdefault("os", "Ubuntu 22.04 LTS (Kernel 6.5.0)")
        run.environment_info = env

        self.session.add(
            AuditEvent(
                action=AuditAction.UPDATE,
                resource_type="TrainingRun",
                resource_id=str(run.id),
                user_id=current_user.id,
                user_name=current_user.username,
                details={
                    "status": run.status.value,
                    "action": "seed_mock_data",
                },
            )
        )

        await self.session.flush()
        return run

