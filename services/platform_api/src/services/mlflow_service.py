"""Async client wrapper for self-hosted MLflow Tracking Server REST API."""

import time
from typing import Any

import httpx

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import StorageError
from services.platform_api.src.models.enums import RunStatus


class MLflowService:
    """Async client service communicating with self-hosted MLflow Tracking REST API."""

    def __init__(
        self,
        tracking_uri: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self.tracking_uri = (tracking_uri or settings.MLFLOW_TRACKING_URI).rstrip("/")
        self.api_base = f"{self.tracking_uri}/api/2.0/mlflow"
        self._external_client = http_client

    async def _request(self, method: str, url: str, json: dict[str, Any]) -> httpx.Response:
        if self._external_client is not None:
            return await self._external_client.request(method, url, json=json)
        async with httpx.AsyncClient(base_url=self.tracking_uri, timeout=10.0) as client:
            return await client.request(method, url, json=json)

    async def create_run(
        self,
        experiment_name: str,
        run_name: str,
        tags: dict[str, str] | None = None,
        start_time: int | None = None,
    ) -> str:
        """Create a new run in MLflow and return generated run_id."""
        start_time = start_time or int(time.time() * 1000)
        formatted_tags = [{"key": k, "value": str(v)} for k, v in (tags or {}).items()]
        formatted_tags.append({"key": "mlflow.runName", "value": run_name})

        payload = {
            "experiment_id": "0",  # Default experiment or mapped
            "run_name": run_name,
            "start_time": start_time,
            "tags": formatted_tags,
        }

        try:
            res = await self._request("POST", f"{self.api_base}/runs/create", json=payload)
            if res.status_code in (200, 201):
                data = res.json()
                run_info = data.get("run", {}).get("info", {})
                run_id = run_info.get("run_id") or run_info.get("run_uuid")
                if run_id:
                    return str(run_id)
            raise StorageError(f"MLflow run creation failed ({res.status_code}): {res.text}")
        except httpx.RequestError as exc:
            raise StorageError(f"MLflow server communication failed: {exc}") from exc

    async def log_param(self, run_id: str, key: str, value: Any) -> None:
        """Log a single parameter to MLflow run."""
        payload = {"run_id": run_id, "key": key, "value": str(value)}
        try:
            res = await self._request("POST", f"{self.api_base}/runs/log-parameter", json=payload)
            if res.status_code not in (200, 201):
                raise StorageError(f"Failed to log parameter to MLflow: {res.text}")
        except httpx.RequestError as exc:
            raise StorageError(f"MLflow server error logging param: {exc}") from exc

    async def log_params(self, run_id: str, params: dict[str, Any]) -> None:
        """Log multiple parameters to MLflow run."""
        for k, v in params.items():
            if isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    await self.log_param(run_id, f"{k}.{sub_k}", sub_v)
            else:
                await self.log_param(run_id, k, v)

    async def log_metric(
        self,
        run_id: str,
        key: str,
        value: float,
        step: int | None = None,
        timestamp: int | None = None,
    ) -> None:
        """Log a single numeric metric to MLflow run."""
        timestamp = timestamp or int(time.time() * 1000)
        payload = {
            "run_id": run_id,
            "key": key,
            "value": float(value),
            "timestamp": timestamp,
            "step": step or 0,
        }
        try:
            res = await self._request("POST", f"{self.api_base}/runs/log-metric", json=payload)
            if res.status_code not in (200, 201):
                raise StorageError(f"Failed to log metric to MLflow: {res.text}")
        except httpx.RequestError as exc:
            raise StorageError(f"MLflow server error logging metric: {exc}") from exc

    async def log_metrics(
        self,
        run_id: str,
        metrics: dict[str, float],
        step: int | None = None,
        timestamp: int | None = None,
    ) -> None:
        """Log multiple metrics to MLflow run."""
        for k, v in metrics.items():
            await self.log_metric(run_id, k, v, step=step, timestamp=timestamp)

    async def set_tag(self, run_id: str, key: str, value: str) -> None:
        """Set a tag on MLflow run."""
        payload = {"run_id": run_id, "key": key, "value": str(value)}
        try:
            res = await self._request("POST", f"{self.api_base}/runs/set-tag", json=payload)
            if res.status_code not in (200, 201):
                raise StorageError(f"Failed to set tag in MLflow: {res.text}")
        except httpx.RequestError as exc:
            raise StorageError(f"MLflow server error setting tag: {exc}") from exc

    async def set_tags(self, run_id: str, tags: dict[str, str]) -> None:
        """Set multiple tags on MLflow run."""
        for k, v in tags.items():
            await self.set_tag(run_id, k, v)

    async def set_terminated(
        self, run_id: str, status: RunStatus, end_time: int | None = None
    ) -> None:
        """Update MLflow run termination status."""
        end_time = end_time or int(time.time() * 1000)
        # Map RunStatus to MLflow run status: FINISHED, FAILED, KILLED
        status_mapping = {
            RunStatus.COMPLETED: "FINISHED",
            RunStatus.FAILED: "FAILED",
            RunStatus.KILLED: "KILLED",
            RunStatus.RUNNING: "RUNNING",
            RunStatus.PENDING: "RUNNING",
        }
        mlflow_status = status_mapping.get(status, "FINISHED")

        payload = {
            "run_id": run_id,
            "status": mlflow_status,
            "end_time": end_time,
        }
        try:
            res = await self._request("POST", f"{self.api_base}/runs/update", json=payload)
            if res.status_code not in (200, 201):
                raise StorageError(f"Failed to update MLflow run status: {res.text}")
        except httpx.RequestError as exc:
            raise StorageError(f"MLflow server error updating status: {exc}") from exc

    async def log_artifact_reference(
        self,
        run_id: str,
        artifact_path: str,
        storage_uri: str,
        checksum: str | None = None,
    ) -> None:
        """Log reference to an object storage artifact as tags in MLflow."""
        tags = {
            f"artifact.{artifact_path}.uri": storage_uri,
        }
        if checksum:
            tags[f"artifact.{artifact_path}.sha256"] = checksum
        await self.set_tags(run_id, tags)
