"""ProvenanceHub Internal SDK for training and lineage tracking."""

import os
import uuid
from pathlib import Path
from typing import Any

from provenance_hub.client import ProvenanceHubClient
from provenance_hub.environment import (
    calculate_file_sha256,
    detect_environment,
    detect_git_info,
    detect_hardware,
)
from provenance_hub.exceptions import (
    ActiveRunError,
    APIConnectionError,
    APIResponseError,
    ArtifactError,
    ConfigurationError,
    ProvenanceHubError,
)
from provenance_hub.run import ActiveRun

__version__ = "0.1.0"

_active_run: ActiveRun | None = None
_default_client: ProvenanceHubClient | None = None


def get_default_client() -> ProvenanceHubClient:
    """Retrieve or create the default singleton ProvenanceHubClient."""
    global _default_client
    if _default_client is None:
        _default_client = ProvenanceHubClient()
    return _default_client


def set_default_client(client: ProvenanceHubClient | None) -> None:
    """Set or reset the default singleton ProvenanceHubClient."""
    global _default_client
    _default_client = client


def get_active_run() -> ActiveRun | None:
    """Retrieve the currently active run session if one exists."""
    global _active_run
    if _active_run is not None and _active_run._ended:
        _active_run = None
    return _active_run


def _require_active_run() -> ActiveRun:
    run = get_active_run()
    if run is None:
        raise ActiveRunError("No active run found. Call provenance_hub.start_run() first.")
    return run


def start_run(
    run_name: str | None = None,
    experiment_id: str | uuid.UUID | None = None,
    project_id: str | uuid.UUID | None = None,
    git_repo_url: str | None = None,
    git_commit_hash: str | None = None,
    git_branch: str | None = None,
    dataset_version_id: str | uuid.UUID | None = None,
    base_model_version_id: str | uuid.UUID | None = None,
    training_config: dict[str, Any] | None = None,
    hyperparameters: dict[str, Any] | None = None,
    hardware_info: dict[str, Any] | None = None,
    environment_info: dict[str, Any] | None = None,
    client: ProvenanceHubClient | None = None,
) -> ActiveRun:
    """Start a new training run and register it with the ProvenanceHub platform."""
    global _active_run

    current = get_active_run()
    if current is not None and not current._ended:
        raise ActiveRunError(
            f"Run '{current.run_name}' ({current.run_id}) is already active. "
            "End it with provenance_hub.end_run() or run.end() before starting a new run."
        )

    cli = client or get_default_client()

    exp_id = str(experiment_id or os.getenv("PROVENANCE_HUB_EXPERIMENT_ID") or "").strip()
    if not exp_id:
        raise ConfigurationError(
            "experiment_id must be provided to start_run() or set via PROVENANCE_HUB_EXPERIMENT_ID."
        )

    resolved_run_name = (run_name or f"run-{uuid.uuid4().hex[:8]}").strip()

    # Provenance auto-detection
    detected_repo, detected_commit, detected_branch = detect_git_info()
    final_repo = git_repo_url or detected_repo
    final_commit = git_commit_hash or detected_commit
    final_branch = git_branch or detected_branch

    final_hardware = hardware_info if hardware_info is not None else detect_hardware()
    final_environment = environment_info if environment_info is not None else detect_environment()

    payload: dict[str, Any] = {
        "experiment_id": exp_id,
        "run_name": resolved_run_name,
        "git_repo_url": final_repo,
        "git_commit_hash": final_commit,
        "git_branch": final_branch,
        "training_config": training_config or {},
        "hyperparameters": hyperparameters or {},
        "hardware_info": final_hardware,
        "environment_info": final_environment,
    }
    if dataset_version_id:
        payload["dataset_version_id"] = str(dataset_version_id)
    if base_model_version_id:
        payload["base_model_version_id"] = str(base_model_version_id)

    resp = cli.create_training_run(payload)
    run_id = resp["id"]
    mlflow_run_id = resp.get("mlflow_run_id")

    active = ActiveRun(
        client=cli,
        run_id=run_id,
        run_name=resolved_run_name,
        experiment_id=exp_id,
        project_id=project_id,
        mlflow_run_id=mlflow_run_id,
        status="RUNNING",
    )
    if hyperparameters:
        active.log_params(hyperparameters)

    _active_run = active
    return active


def end_run(status: str = "COMPLETED", error_message: str | None = None) -> None:
    """Terminate the currently active training run."""
    global _active_run
    run = get_active_run()
    if run is not None:
        run.end(status=status, error_message=error_message)
    _active_run = None


def log_dataset(dataset_version_id: str | uuid.UUID) -> None:
    """Associate a dataset version with the active training run."""
    _require_active_run().log_dataset(dataset_version_id=dataset_version_id)


def log_model(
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
    """Register a model release under the active training run in catalog."""
    return _require_active_run().log_model(
        model_name=model_name,
        version_tag=version_tag,
        storage_uri=storage_uri,
        weights_path=weights_path,
        weights_checksum_sha256=weights_checksum_sha256,
        size_bytes=size_bytes,
        base_model_version_id=base_model_version_id,
        framework=framework,
        architecture=architecture,
        description=description,
        parameter_count=parameter_count,
        project_id=project_id,
        metadata=metadata,
    )


def log_params(params: dict[str, Any]) -> None:
    """Record parameters or hyperparameters on the active run."""
    _require_active_run().log_params(params)


def log_metrics(
    metrics: dict[str, float],
    step: int | None = None,
    timestamp: int | None = None,
) -> dict[str, Any]:
    """Log a batch of numeric metrics on the active run."""
    return _require_active_run().log_metrics(metrics=metrics, step=step, timestamp=timestamp)


def log_environment(env_info: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record runtime software dependencies on the active run."""
    return _require_active_run().log_environment(env_info)


def log_code_version(
    git_repo_url: str,
    git_commit_hash: str,
    git_branch: str | None = None,
) -> None:
    """Record code repository and commit hash on the active run."""
    _require_active_run().log_code_version(
        git_repo_url=git_repo_url,
        git_commit_hash=git_commit_hash,
        git_branch=git_branch,
    )


def log_artifact(
    local_path: str | Path,
    artifact_path: str,
    storage_uri: str | None = None,
) -> dict[str, Any]:
    """Calculate checksum and log an artifact file on the active run."""
    return _require_active_run().log_artifact(
        local_path=local_path,
        artifact_path=artifact_path,
        storage_uri=storage_uri,
    )


def log_evaluation(
    model_version_id: str | uuid.UUID,
    eval_dataset_version_id: str | uuid.UUID,
    eval_type: str,
    metrics: dict[str, Any],
    thresholds: dict[str, Any] | None = None,
    report_artifact_uri: str | None = None,
) -> dict[str, Any]:
    """Record an evaluation run and verify acceptance thresholds."""
    return _require_active_run().log_evaluation(
        model_version_id=model_version_id,
        eval_dataset_version_id=eval_dataset_version_id,
        eval_type=eval_type,
        metrics=metrics,
        thresholds=thresholds,
        report_artifact_uri=report_artifact_uri,
    )


def request_approval(
    model_version_id: str | uuid.UUID,
    notes: str | None = None,
    client: ProvenanceHubClient | None = None,
) -> dict[str, Any]:
    """Request formal governance review for a model version via POST /api/v1/approvals.

    Can be invoked during an active training run or independently after run completion.
    """
    run = get_active_run()
    if run is not None and not run._ended:
        return run.request_approval(model_version_id=model_version_id, notes=notes)
    cli = client or get_default_client()
    return cli.request_approval(model_version_id=model_version_id, notes=notes)


def promote_model(
    model_version_id: str | uuid.UUID,
    to_stage: str,
    reason: str = "",
) -> dict[str, Any]:
    """Promote a model version to a target lifecycle stage."""
    return _require_active_run().promote_model(
        model_version_id=model_version_id,
        to_stage=to_stage,
        reason=reason,
    )


def publish_model(
    model_version_id: str | uuid.UUID,
    notes: str | None = None,
    client: ProvenanceHubClient | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Publish an approved model version to official catalog by promoting to RELEASED stage."""
    c = client or (_active_run.client if _active_run is not None else get_default_client())
    return c.publish_model(
        model_version_id=model_version_id,
        notes=notes,
        **kwargs,
    )


def register_dataset(
    project_id: str | uuid.UUID,
    name: str,
    format: str = "parquet",
    description: str | None = None,
    client: ProvenanceHubClient | None = None,
) -> dict[str, Any]:
    """Register a new dataset catalog entity."""
    c = client or get_default_client()
    return c.register_dataset(project_id=project_id, name=name, format=format, description=description)


def publish_dataset(
    dataset_id: str | uuid.UUID,
    version_tag: str,
    file_path: str,
    record_count: int | None = None,
    source_model_version_id: str | uuid.UUID | None = None,
    generation_run_id: str | uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    client: ProvenanceHubClient | None = None,
) -> dict[str, Any]:
    """Upload a local dataset file and publish a new dataset version."""
    c = client or get_default_client()
    return c.upload_dataset_file(
        dataset_id=dataset_id,
        version_tag=version_tag,
        file_path=file_path,
        record_count=record_count,
        source_model_version_id=source_model_version_id,
        generation_run_id=generation_run_id,
        metadata=metadata,
    )


def download_dataset(
    version_id: str | uuid.UUID,
    destination_path: str,
    client: ProvenanceHubClient | None = None,
) -> str:
    """Download a dataset version file to a local destination."""
    c = client or get_default_client()
    return c.download_dataset_file(version_id=version_id, destination_path=destination_path)


__all__ = [
    "ActiveRun",
    "ActiveRunError",
    "APIConnectionError",
    "APIResponseError",
    "ArtifactError",
    "ConfigurationError",
    "ProvenanceHubClient",
    "ProvenanceHubError",
    "calculate_file_sha256",
    "detect_environment",
    "detect_git_info",
    "detect_hardware",
    "download_dataset",
    "end_run",
    "get_active_run",
    "get_default_client",
    "log_artifact",
    "log_code_version",
    "log_dataset",
    "log_environment",
    "log_evaluation",
    "log_metrics",
    "log_model",
    "log_params",
    "promote_model",
    "publish_dataset",
    "publish_model",
    "register_dataset",
    "request_approval",
    "set_default_client",
    "start_run",
]
