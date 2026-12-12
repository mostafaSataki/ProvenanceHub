"""Synchronous REST client for ProvenanceHub Platform API."""

import os
import secrets
import uuid
from typing import Any

import httpx

from provenance_hub.exceptions import APIConnectionError, APIResponseError


class ProvenanceHubClient:
    """HTTP client communicating with ProvenanceHub Platform API."""

    def __init__(
        self,
        api_url: str | None = None,
        user_id: str | uuid.UUID | None = None,
        auth_token: str | None = None,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_url = (
            api_url or os.getenv("PROVENANCE_HUB_API_URL") or "http://localhost:8336"
        ).rstrip("/")
        self.user_id = str(user_id or os.getenv("PROVENANCE_HUB_USER_ID") or "").strip() or None
        self.auth_token = (
            str(auth_token or os.getenv("PROVENANCE_HUB_AUTH_TOKEN") or "").strip() or None
        )
        self.timeout = timeout

        if http_client is not None:
            self._client = http_client
            self._should_close = False
        else:
            self._client = httpx.Client(timeout=self.timeout)
            self._should_close = True

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Request-ID": str(uuid.uuid4()),
            "traceparent": f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01",
        }
        if self.user_id:
            headers["X-User-ID"] = self.user_id
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def report_failure(self, error_class: str, endpoint: str, detail: str | None = None) -> None:
        """Best-effort report of client-side SDK error or connection failure."""
        if "telemetry" in endpoint:
            return
        try:
            self._client.post(
                self._url("api/v1/telemetry/sdk-failure"),
                json={
                    "error_class": error_class,
                    "endpoint": endpoint,
                    "method": "POST",
                    "detail": detail[:500] if detail else None,
                    "client_version": "0.1.0",
                },
                headers=self._headers(),
                timeout=2.0,
            )
        except Exception:
            # Best-effort fire-and-forget
            pass

    def _url(self, path: str) -> str:
        clean_path = path.lstrip("/")
        return f"{self.api_url}/{clean_path}"

    def _request(
        self,
        method: str,
        path: str,
        json: Any | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute HTTP request with error parsing and mapping."""
        url = self._url(path)
        try:
            resp = self._client.request(
                method=method,
                url=url,
                json=json,
                params=params,
                headers=self._headers(),
            )
        except httpx.RequestError as err:
            self.report_failure("APIConnectionError", path, str(err))
            raise APIConnectionError(
                f"Failed to connect to ProvenanceHub Platform API at {url}: {err}"
            ) from err

        return self._parse_response(resp, path)

    def _parse_response(self, resp: httpx.Response, path: str) -> dict[str, Any]:
        """Parse HTTP response, handle errors with APIResponseError, and return deserialized dict."""
        if resp.is_error:
            status_code = resp.status_code
            try:
                err_data = resp.json()
                title = err_data.get("title", f"HTTP {status_code} Error")
                detail = err_data.get("detail", resp.text)
                ptype = err_data.get("type")
                invalid_params = err_data.get("invalid_params", [])
            except Exception:
                title = f"HTTP {status_code} Error"
                detail = resp.text
                ptype = None
                invalid_params = []

            if status_code >= 500:
                self.report_failure(f"HTTP_{status_code}", path, detail)

            raise APIResponseError(
                message=f"API request failed [{status_code}]: {detail}",
                status_code=status_code,
                title=title,
                detail=detail,
                problem_type=ptype,
                invalid_params=invalid_params,
            )

        if resp.status_code == 204:
            return {}
        try:
            data = resp.json()
            if isinstance(data, dict):
                return data
            return {"items": data}
        except Exception:
            return {"raw": resp.text}

    def close(self) -> None:
        """Close underlying HTTP client if owned."""
        if self._should_close:
            self._client.close()

    def __enter__(self) -> "ProvenanceHubClient":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    # --- Training Run Endpoints ---

    def create_training_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create a new training run via POST /api/v1/runs."""
        return self._request("POST", "/api/v1/runs", json=payload)

    def log_metrics(
        self,
        run_id: str | uuid.UUID,
        metrics: dict[str, float],
        step: int | None = None,
        timestamp: int | None = None,
    ) -> dict[str, Any]:
        """Log numeric metrics for a run via POST /api/v1/runs/{id}/metrics."""
        payload: dict[str, Any] = {"metrics": metrics}
        if step is not None:
            payload["step"] = step
        if timestamp is not None:
            payload["timestamp"] = timestamp
        return self._request("POST", f"/api/v1/runs/{run_id}/metrics", json=payload)

    def log_artifact(
        self,
        run_id: str | uuid.UUID,
        artifact_path: str,
        storage_uri: str,
        checksum_sha256: str | None = None,
        size_bytes: int | None = None,
    ) -> dict[str, Any]:
        """Log an artifact reference for a run via POST /api/v1/runs/{id}/artifacts."""
        payload: dict[str, Any] = {
            "artifact_path": artifact_path,
            "storage_uri": storage_uri,
        }
        if checksum_sha256:
            payload["checksum_sha256"] = checksum_sha256
        if size_bytes is not None:
            payload["size_bytes"] = size_bytes
        return self._request("POST", f"/api/v1/runs/{run_id}/artifacts", json=payload)

    def update_run_status(
        self,
        run_id: str | uuid.UUID,
        status: str,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        """Update run status via PATCH /api/v1/runs/{id}/status."""
        payload: dict[str, Any] = {"status": status}
        if error_message:
            payload["error_message"] = error_message
        return self._request("PATCH", f"/api/v1/runs/{run_id}/status", json=payload)

    def get_run(self, run_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve training run details via GET /api/v1/runs/{id}."""
        return self._request("GET", f"/api/v1/runs/{run_id}")

    # --- Dataset & DatasetVersion Endpoints ---

    def register_dataset(
        self,
        project_id: str | uuid.UUID,
        name: str,
        format: str = "parquet",
        description: str | None = None,
    ) -> dict[str, Any]:
        """Register a new dataset catalog entity via POST /api/v1/datasets."""
        payload: dict[str, Any] = {
            "project_id": str(project_id),
            "name": name,
            "format": format,
            "description": description,
        }
        return self._request("POST", "/api/v1/datasets", json=payload)

    def get_dataset(self, dataset_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve dataset details via GET /api/v1/datasets/{id}."""
        return self._request("GET", f"/api/v1/datasets/{dataset_id}")

    def list_datasets(
        self,
        project_id: str | uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List catalog datasets via GET /api/v1/datasets."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if project_id:
            params["project_id"] = str(project_id)
        return self._request("GET", "/api/v1/datasets", params=params)

    def create_dataset_version(
        self,
        dataset_id: str | uuid.UUID,
        version_tag: str,
        storage_uri: str,
        checksum_sha256: str,
        size_bytes: int,
        record_count: int | None = None,
        source_model_version_id: str | uuid.UUID | None = None,
        generation_run_id: str | uuid.UUID | None = None,
        lakefs_repo: str | None = None,
        lakefs_branch: str | None = None,
        lakefs_commit_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a new dataset version record via POST /api/v1/datasets/{id}/versions."""
        payload: dict[str, Any] = {
            "version_tag": version_tag,
            "storage_uri": storage_uri,
            "checksum_sha256": checksum_sha256,
            "size_bytes": size_bytes,
            "record_count": record_count,
            "lakefs_repo": lakefs_repo,
            "lakefs_branch": lakefs_branch,
            "lakefs_commit_id": lakefs_commit_id,
            "metadata": metadata or {},
        }
        if source_model_version_id:
            payload["source_model_version_id"] = str(source_model_version_id)
        if generation_run_id:
            payload["generation_run_id"] = str(generation_run_id)
        return self._request("POST", f"/api/v1/datasets/{dataset_id}/versions", json=payload)

    def get_dataset_version(self, version_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve dataset version details via GET /api/v1/dataset-versions/{id}."""
        return self._request("GET", f"/api/v1/dataset-versions/{version_id}")

    def list_dataset_versions(
        self,
        dataset_id: str | uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List versions of a dataset via GET /api/v1/datasets/{id}/versions."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        return self._request("GET", f"/api/v1/datasets/{dataset_id}/versions", params=params)

    def get_dataset_upload_url(
        self,
        dataset_id: str | uuid.UUID,
        version_tag: str,
        filename: str,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        """Request presigned PUT upload URL via POST /api/v1/datasets/{id}/versions/upload-url."""
        payload = {
            "filename": filename,
            "version_tag": version_tag,
            "content_type": content_type,
        }
        return self._request("POST", f"/api/v1/datasets/{dataset_id}/versions/upload-url", json=payload)

    def get_dataset_download_url(self, version_id: str | uuid.UUID) -> dict[str, Any]:
        """Request presigned GET download URL via GET /api/v1/dataset-versions/{id}/download-url."""
        return self._request("GET", f"/api/v1/dataset-versions/{version_id}/download-url")

    def get_dataset_preview(self, version_id: str | uuid.UUID, limit: int = 10) -> dict[str, Any]:
        """Preview dataset sample rows via GET /api/v1/dataset-versions/{id}/preview."""
        return self._request("GET", f"/api/v1/dataset-versions/{version_id}/preview", params={"limit": limit})

    def upload_dataset_file(
        self,
        dataset_id: str | uuid.UUID,
        version_tag: str,
        file_path: str,
        record_count: int | None = None,
        source_model_version_id: str | uuid.UUID | None = None,
        generation_run_id: str | uuid.UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Upload a local dataset file directly via multipart form endpoint."""
        url = self._url(f"/api/v1/datasets/{dataset_id}/versions/upload")
        data: dict[str, Any] = {"version_tag": version_tag}
        if record_count is not None:
            data["record_count"] = str(record_count)
        if source_model_version_id is not None:
            data["source_model_version_id"] = str(source_model_version_id)
        if generation_run_id is not None:
            data["generation_run_id"] = str(generation_run_id)

        headers = self._headers()
        headers.pop("Content-Type", None)

        filename = os.path.basename(file_path)
        with open(file_path, "rb") as f:
            files = {"file": (filename, f, "application/octet-stream")}
            try:
                resp = self._client.post(url, data=data, files=files, headers=headers)
            except httpx.RequestError as err:
                self.report_failure("APIConnectionError", f"/api/v1/datasets/{dataset_id}/versions/upload", str(err))
                raise APIConnectionError(
                    f"Failed to connect to ProvenanceHub Platform API at {url}: {err}"
                ) from err
        return self._parse_response(resp, f"/api/v1/datasets/{dataset_id}/versions/upload")

    def download_dataset_file(
        self,
        version_id: str | uuid.UUID,
        destination_path: str,
    ) -> str:
        """Download dataset version payload to local path."""
        download_info = self.get_dataset_download_url(version_id)
        download_url = download_info.get("download_url")
        if not download_url:
            raise APIResponseError(
                message="No download_url returned by platform API",
                status_code=500,
            )

        resp = httpx.get(download_url, timeout=self.timeout)
        resp.raise_for_status()
        with open(destination_path, "wb") as f:
            f.write(resp.content)
        return destination_path

    # --- Model & ModelVersion Endpoints ---

    def register_model(
        self,
        project_id: str | uuid.UUID,
        name: str,
        framework: str = "PyTorch",
        architecture: str = "Custom",
        description: str | None = None,
        parameter_count: int | None = None,
    ) -> dict[str, Any]:
        """Register a new model entity via POST /api/v1/models."""
        payload: dict[str, Any] = {
            "project_id": str(project_id),
            "name": name,
            "framework": framework,
            "architecture": architecture,
            "description": description,
            "parameter_count": parameter_count,
        }
        return self._request("POST", "/api/v1/models", json=payload)

    def get_model(self, model_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve model details via GET /api/v1/models/{id}."""
        return self._request("GET", f"/api/v1/models/{model_id}")

    def get_model_version(self, version_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve model version details via GET /api/v1/model-versions/{id}."""
        return self._request("GET", f"/api/v1/model-versions/{version_id}")

    def list_models(
        self,
        project_id: str | uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List models via GET /api/v1/models."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if project_id:
            params["project_id"] = str(project_id)
        return self._request("GET", "/api/v1/models", params=params)

    def create_model_version(
        self,
        model_id: str | uuid.UUID,
        version_tag: str,
        storage_uri: str,
        weights_checksum_sha256: str,
        size_bytes: int,
        training_run_id: str | uuid.UUID | None = None,
        base_model_version_id: str | uuid.UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a new model version via POST /api/v1/models/{id}/versions."""
        payload: dict[str, Any] = {
            "version_tag": version_tag,
            "storage_uri": storage_uri,
            "weights_checksum_sha256": weights_checksum_sha256,
            "size_bytes": size_bytes,
        }
        if training_run_id:
            payload["training_run_id"] = str(training_run_id)
        if base_model_version_id:
            payload["base_model_version_id"] = str(base_model_version_id)
        if metadata:
            payload["metadata"] = metadata
        return self._request("POST", f"/api/v1/models/{model_id}/versions", json=payload)

    def transition_model_state(
        self,
        model_version_id: str | uuid.UUID,
        target_state: str,
        reason: str = "",
    ) -> dict[str, Any]:
        """Transition model version state via PATCH /api/v1/model-versions/{id}/state."""
        payload: dict[str, Any] = {
            "target_state": target_state,
            "reason": reason,
        }
        return self._request(
            "PATCH", f"/api/v1/model-versions/{model_version_id}/state", json=payload
        )

    # --- Lineage Endpoints ---

    def get_model_lineage(
        self,
        model_id: str | uuid.UUID,
        version_id: str | uuid.UUID,
    ) -> dict[str, Any]:
        """Retrieve backward lineage graph via GET /api/v1/models/{id}/versions/{id}/lineage."""
        return self._request("GET", f"/api/v1/models/{model_id}/versions/{version_id}/lineage")

    def get_lineage_trace_backward(self, model_version_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve backward lineage graph via GET /api/v1/lineage/trace-backward/{id}."""
        return self._request("GET", f"/api/v1/lineage/trace-backward/{model_version_id}")

    def get_lineage_trace_forward(self, dataset_version_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve forward lineage graph via GET /api/v1/lineage/trace-forward/{id}."""
        return self._request("GET", f"/api/v1/lineage/trace-forward/{dataset_version_id}")

    def get_blast_radius(
        self,
        target_type: str,
        target_id: str | uuid.UUID,
    ) -> dict[str, Any]:
        """Analyze downstream blast radius for 'dataset_version' or 'model_version'."""
        normalized = target_type.strip().lower()
        if normalized == "dataset_version":
            return self._request("GET", f"/api/v1/lineage/impact/dataset-version/{target_id}")
        if normalized == "model_version":
            return self._request("GET", f"/api/v1/lineage/impact/model-version/{target_id}")
        raise ValueError("target_type must be 'dataset_version' or 'model_version'")

    # --- Governance: Evaluations, Approvals & Promotions ---

    def create_evaluation(
        self,
        model_version_id: str | uuid.UUID,
        eval_dataset_version_id: str | uuid.UUID,
        eval_type: str,
        metrics: dict[str, Any],
        thresholds: dict[str, Any] | None = None,
        report_artifact_uri: str | None = None,
    ) -> dict[str, Any]:
        """Register and execute an evaluation run via POST /api/v1/evaluations."""
        payload: dict[str, Any] = {
            "model_version_id": str(model_version_id),
            "eval_dataset_version_id": str(eval_dataset_version_id),
            "eval_type": eval_type,
            "metrics": metrics,
            "thresholds": thresholds or {},
        }
        if report_artifact_uri:
            payload["report_artifact_uri"] = report_artifact_uri
        return self._request("POST", "/api/v1/evaluations", json=payload)

    def get_evaluation(self, evaluation_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve evaluation details via GET /api/v1/evaluations/{id}."""
        return self._request("GET", f"/api/v1/evaluations/{evaluation_id}")

    def request_approval(
        self,
        model_version_id: str | uuid.UUID,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Submit model version for formal approval via POST /api/v1/approvals."""
        payload: dict[str, Any] = {
            "model_version_id": str(model_version_id),
        }
        if notes:
            payload["notes"] = notes
        return self._request("POST", "/api/v1/approvals", json=payload)

    def get_approval(self, approval_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve approval details via GET /api/v1/approvals/{id}."""
        return self._request("GET", f"/api/v1/approvals/{approval_id}")

    def decide_approval(
        self,
        approval_id: str | uuid.UUID,
        decision: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Record formal approval decision via POST /api/v1/approvals/{id}/decide."""
        payload: dict[str, Any] = {
            "decision": decision,
            "notes": notes,
        }
        return self._request("POST", f"/api/v1/approvals/{approval_id}/decide", json=payload)

    def promote_model(
        self,
        model_version_id: str | uuid.UUID,
        to_stage: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Promote an approved model version via POST /api/v1/model-versions/{id}/promotions."""
        payload: dict[str, Any] = {
            "to_stage": to_stage,
            "notes": notes,
        }
        return self._request(
            "POST", f"/api/v1/model-versions/{model_version_id}/promotions", json=payload
        )

    def publish_model(
        self,
        model_version_id: str | uuid.UUID,
        notes: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Publish an approved model version to official catalog by promoting to RELEASED stage."""
        return self.promote_model(
            model_version_id=model_version_id,
            to_stage="RELEASED",
            notes=notes or "Published to official model catalog",
        )

    def login(self, username: str, password: str) -> dict[str, Any]:
        """Authenticate credentials via POST /api/v1/auth/token and store issued JWT token."""
        payload = {
            "username": username,
            "password": password,
            "grant_type": "password",
        }
        res = self._request("POST", "/api/v1/auth/token", json=payload)
        access_token = res.get("access_token")
        if access_token:
            self.auth_token = access_token
        return res

    def get_current_user(self) -> dict[str, Any]:
        """Retrieve profile of currently authenticated user via GET /api/v1/auth/me."""
        return self._request("GET", "/api/v1/auth/me")

    def create_team(
        self,
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Create a new organizational team via POST /api/v1/teams."""
        payload: dict[str, Any] = {"name": name}
        if description is not None:
            payload["description"] = description
        return self._request("POST", "/api/v1/teams", json=payload)

    def get_team(self, team_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve team by ID via GET /api/v1/teams/{id}."""
        return self._request("GET", f"/api/v1/teams/{team_id}")

    def list_teams(self, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        """List accessible teams via GET /api/v1/teams."""
        return self._request("GET", "/api/v1/teams", params={"limit": limit, "offset": offset})

    def add_team_member(
        self,
        team_id: str | uuid.UUID,
        user_id: str | uuid.UUID,
        role: str = "MEMBER",
    ) -> dict[str, Any]:
        """Add user to team via POST /api/v1/teams/{id}/members."""
        payload = {"user_id": str(user_id), "role": role}
        return self._request("POST", f"/api/v1/teams/{team_id}/members", json=payload)

    def list_team_members(self, team_id: str | uuid.UUID) -> list[dict[str, Any]]:
        """List team members via GET /api/v1/teams/{id}/members."""
        res = self._request("GET", f"/api/v1/teams/{team_id}/members")
        items = res.get("items")
        if isinstance(items, list):
            return items
        return [res] if res else []

    def create_project(
        self,
        team_id: str | uuid.UUID,
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        """Create a project under a team via POST /api/v1/projects."""
        payload: dict[str, Any] = {"team_id": str(team_id), "name": name}
        if description is not None:
            payload["description"] = description
        return self._request("POST", "/api/v1/projects", json=payload)

    def get_project(self, project_id: str | uuid.UUID) -> dict[str, Any]:
        """Retrieve project by ID via GET /api/v1/projects/{id}."""
        return self._request("GET", f"/api/v1/projects/{project_id}")

    def list_projects(
        self,
        team_id: str | uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List accessible projects via GET /api/v1/projects."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if team_id is not None:
            params["team_id"] = str(team_id)
        return self._request("GET", "/api/v1/projects", params=params)

    def list_audit_events(
        self,
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        user_id: str | uuid.UUID | None = None,
        team_id: str | uuid.UUID | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List and filter immutable audit trail events via GET /api/v1/audit."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if action is not None:
            params["action"] = action
        if resource_type is not None:
            params["resource_type"] = resource_type
        if resource_id is not None:
            params["resource_id"] = str(resource_id)
        if user_id is not None:
            params["user_id"] = str(user_id)
        if team_id is not None:
            params["team_id"] = str(team_id)
        if start_time is not None:
            params["start_time"] = start_time
        if end_time is not None:
            params["end_time"] = end_time
        return self._request("GET", "/api/v1/audit", params=params)

    def get_audit_event(self, event_id: int) -> dict[str, Any]:
        """Retrieve a specific audit event by ID via GET /api/v1/audit/{id}."""
        return self._request("GET", f"/api/v1/audit/{event_id}")

    def verify_audit_chain(self) -> dict[str, Any]:
        """Verify cryptographic audit hash chain via GET /api/v1/audit/verify-chain."""
        return self._request("GET", "/api/v1/audit/verify-chain")

    def evaluate_policy(
        self,
        model_version_id: str | uuid.UUID,
        policy: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Evaluate a model version against a governance policy via POST /api/v1/policies/evaluate/{id}."""
        return self._request(
            "POST",
            f"/api/v1/policies/evaluate/{model_version_id}",
            json=policy or {},
        )

    # --- Additional Read / MCP Convenience Methods ---

    def list_runs(
        self,
        experiment_id: str | uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List training runs globally or for an experiment."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if status is not None:
            params["status"] = status
        if experiment_id is not None:
            return self._request("GET", f"/api/v1/experiments/{experiment_id}/runs", params=params)
        return self._request("GET", "/api/v1/runs", params=params)

    def list_model_versions(
        self,
        model_id: str | uuid.UUID,
        state: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List versions of a model via GET /api/v1/models/{id}/versions."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if state is not None:
            params["state"] = state
        return self._request("GET", f"/api/v1/models/{model_id}/versions", params=params)

    def list_model_evaluations(
        self,
        model_id: str | uuid.UUID,
        version_id: str | uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List evaluations for a model version."""
        return self._request(
            "GET",
            f"/api/v1/models/{model_id}/versions/{version_id}/evaluations",
            params={"limit": limit, "offset": offset},
        )

    def list_approvals(self, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        """List approval requests via GET /api/v1/approvals."""
        return self._request("GET", "/api/v1/approvals", params={"limit": limit, "offset": offset})

    def get_model_version_approval(
        self, model_id: str | uuid.UUID, version_id: str | uuid.UUID
    ) -> dict[str, Any]:
        """Retrieve approval attached to a model version."""
        return self._request(
            "GET", f"/api/v1/models/{model_id}/versions/{version_id}/approval"
        )

    def get_model_download_url(self, version_id: str | uuid.UUID) -> dict[str, Any]:
        """Request presigned GET download URL for a model version."""
        return self._request("GET", f"/api/v1/model-versions/{version_id}/download-url")

    def update_model_card(
        self,
        model_id: str | uuid.UUID,
        model_card: str,
        updated_at: str,
    ) -> dict[str, Any]:
        """Update model card markdown with optimistic concurrency precondition."""
        return self._request(
            "PATCH",
            f"/api/v1/models/{model_id}",
            json={"model_card": model_card, "updated_at": updated_at},
        )

    def export_lineage(
        self,
        model_version_id: str | uuid.UUID,
        export_format: str = "bundle",
    ) -> dict[str, Any]:
        """Export backward lineage as cyclonedx, mermaid, or bundle."""
        return self._request(
            "GET",
            f"/api/v1/lineage/export/{model_version_id}",
            params={"format": export_format},
        )

    def compare_model_versions(
        self,
        model_id: str | uuid.UUID,
        base_version_id: str | uuid.UUID,
        target_version_id: str | uuid.UUID,
    ) -> dict[str, Any]:
        """Compare two versions of a model via GET /api/v1/models/{id}/compare."""
        return self._request(
            "GET",
            f"/api/v1/models/{model_id}/compare",
            params={
                "base_version_id": str(base_version_id),
                "target_version_id": str(target_version_id),
            },
        )
