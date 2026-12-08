"""Active training run representation and lifecycle manager."""

import os
import secrets
import uuid
from pathlib import Path
from typing import Any

from provenance_hub.client import ProvenanceHubClient
from provenance_hub.environment import (
    calculate_file_sha256,
    detect_environment,
)
from provenance_hub.exceptions import ActiveRunError, ConfigurationError


class ActiveRun:
    """Manages an active training run session with the ProvenanceHub platform."""

    def __init__(
        self,
        client: ProvenanceHubClient,
        run_id: str | uuid.UUID,
        run_name: str,
        experiment_id: str | uuid.UUID,
        project_id: str | uuid.UUID | None = None,
        mlflow_run_id: str | None = None,
        status: str = "RUNNING",
    ) -> None:
        self.client = client
        self.run_id = str(run_id)
        self.run_name = run_name
        self.experiment_id = str(experiment_id)
        self.project_id = str(project_id) if project_id else None
        self.mlflow_run_id = mlflow_run_id
        self.status = status
        self._ended = False
        self._params: dict[str, Any] = {}
        self.trace_id = secrets.token_hex(16)
        self._metadata: dict[str, Any] = {"trace_id": self.trace_id}

    def _ensure_active(self) -> None:
        if self._ended:
            raise ActiveRunError(
                f"Run '{self.run_name}' ({self.run_id}) has already ended with status '{self.status}'."
            )

    def log_params(self, params: dict[str, Any]) -> None:
        """Record hyperparameter or configuration key-value pairs."""
        self._ensure_active()
        self._params.update(params)

    def log_metrics(
        self,
        metrics: dict[str, float],
        step: int | None = None,
        timestamp: int | None = None,
    ) -> dict[str, Any]:
        """Log a batch of numeric metrics at an optional training step."""
        self._ensure_active()
        clean_metrics = {k: float(v) for k, v in metrics.items()}
        return self.client.log_metrics(
            run_id=self.run_id,
            metrics=clean_metrics,
            step=step,
            timestamp=timestamp,
        )

    def log_metric(
        self,
        key: str,
        value: float,
        step: int | None = None,
        timestamp: int | None = None,
    ) -> dict[str, Any]:
        """Convenience method to log a single numeric metric."""
        return self.log_metrics({key: value}, step=step, timestamp=timestamp)


    def log_dataset(self, dataset_version_id: str | uuid.UUID) -> None:
        """Associate an immutable dataset version with this training run."""
        self._ensure_active()
        self._metadata["dataset_version_id"] = str(dataset_version_id)

    def log_code_version(
        self,
        git_repo_url: str,
        git_commit_hash: str,
        git_branch: str | None = None,
    ) -> None:
        """Record code repository and commit hash for provenance."""
        self._ensure_active()
        self._metadata["git_repo_url"] = git_repo_url
        self._metadata["git_commit_hash"] = git_commit_hash
        self._metadata["git_branch"] = git_branch

    def log_environment(self, env_info: dict[str, Any] | None = None) -> dict[str, Any]:
        """Record software environment packages and platform details."""
        self._ensure_active()
        info = env_info or detect_environment()
        self._metadata["environment_info"] = info
        return info

    def log_artifact(
        self,
        local_path: str | Path,
        artifact_path: str,
        storage_uri: str | None = None,
    ) -> dict[str, Any]:
        """Compute artifact hash, resolve storage location, and log reference."""
        self._ensure_active()
        checksum_sha256, size_bytes = calculate_file_sha256(local_path)
        resolved_uri = (
            storage_uri or f"s3://platform-artifacts/runs/{self.run_id}/{artifact_path.lstrip('/')}"
        )

        return self.client.log_artifact(
            run_id=self.run_id,
            artifact_path=artifact_path,
            storage_uri=resolved_uri,
            checksum_sha256=checksum_sha256,
            size_bytes=size_bytes,
        )

    def log_model(
        self,
        model_name: str,
        version_tag: str,
        storage_uri: str,
        weights_path: str | Path | None = None,
        weights_checksum_sha256: str | None = None,
        size_bytes: int | None = None,
        base_model_version_id: str | uuid.UUID | None = None,
        framework: str = "PyTorch",
        architecture: str = "Custom",
        description: str | None = None,
        parameter_count: int | None = None,
        project_id: str | uuid.UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Register model checkpoint and version in the catalog linked to this run."""
        self._ensure_active()

        target_project_id = project_id or self.project_id or os.getenv("PROVENANCE_HUB_PROJECT_ID")
        if not target_project_id:
            raise ConfigurationError(
                "Cannot register model without a project_id. "
                "Specify project_id in log_model(), start_run(), or PROVENANCE_HUB_PROJECT_ID env var."
            )

        # Calculate checksum from file if weights_path provided
        if weights_path:
            calc_hash, calc_size = calculate_file_sha256(weights_path)
            weights_checksum_sha256 = weights_checksum_sha256 or calc_hash
            size_bytes = size_bytes if size_bytes is not None else calc_size

        if not weights_checksum_sha256:
            raise ConfigurationError(
                "Either weights_path or weights_checksum_sha256 must be provided to log_model."
            )
        if size_bytes is None:
            size_bytes = 0

        # Find or create model
        model_id: str | None = None
        models_resp = self.client.list_models(project_id=target_project_id)
        for m in models_resp.get("items", []):
            if m.get("name") == model_name:
                model_id = str(m.get("id"))
                break

        if not model_id:
            new_model = self.client.register_model(
                project_id=target_project_id,
                name=model_name,
                framework=framework,
                architecture=architecture,
                description=description,
                parameter_count=parameter_count,
            )
            model_id = str(new_model["id"])

        meta = metadata or {}
        if self._params:
            meta["hyperparameters"] = self._params

        return self.client.create_model_version(
            model_id=model_id,
            version_tag=version_tag,
            storage_uri=storage_uri,
            weights_checksum_sha256=weights_checksum_sha256,
            size_bytes=size_bytes,
            training_run_id=self.run_id,
            base_model_version_id=str(base_model_version_id) if base_model_version_id else None,
            metadata=meta,
        )

    def log_evaluation(
        self,
        model_version_id: str | uuid.UUID,
        eval_dataset_version_id: str | uuid.UUID,
        eval_type: str,
        metrics: dict[str, Any],
        thresholds: dict[str, Any] | None = None,
        report_artifact_uri: str | None = None,
    ) -> dict[str, Any]:
        """Record an evaluation run and verify acceptance thresholds."""
        self._ensure_active()
        return self.client.create_evaluation(
            model_version_id=model_version_id,
            eval_dataset_version_id=eval_dataset_version_id,
            eval_type=eval_type,
            metrics=metrics,
            thresholds=thresholds,
            report_artifact_uri=report_artifact_uri,
        )

    def request_approval(
        self,
        model_version_id: str | uuid.UUID,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Request formal governance review for a model version via POST /api/v1/approvals."""
        self._ensure_active()
        return self.client.request_approval(
            model_version_id=model_version_id,
            notes=notes or "Training run completed, requesting formal quality gate approval.",
        )

    def promote_model(
        self,
        model_version_id: str | uuid.UUID,
        to_stage: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """Promote a model version across lifecycle stages."""
        self._ensure_active()
        return self.client.transition_model_state(
            model_version_id=model_version_id,
            target_state=to_stage,
            reason=reason,
        )

    def publish_model(
        self,
        model_version_id: str | uuid.UUID,
        notes: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Publish an approved model version to official catalog."""
        self._ensure_active()
        return self.client.publish_model(
            model_version_id=model_version_id,
            notes=notes,
            **kwargs,
        )

    def end(self, status: str = "COMPLETED", error_message: str | None = None) -> None:
        """Terminate the training run and finalize status in Platform API."""
        if not self._ended:
            try:
                self.client.update_run_status(
                    run_id=self.run_id,
                    status=status,
                    error_message=error_message,
                )
            except Exception:
                pass
            self._ended = True
            self.status = status

    def __enter__(self) -> "ActiveRun":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            self.end(status="FAILED", error_message=str(exc_val))
        elif not self._ended:
            self.end(status="COMPLETED")
