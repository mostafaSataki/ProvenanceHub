"""Unit tests for ProvenanceHub Python SDK."""

import uuid
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
import provenance_hub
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
)
from provenance_hub.run import ActiveRun


def test_client_headers_and_config() -> None:
    """Verify client headers and configuration handling."""
    client = ProvenanceHubClient(
        api_url="https://platform.internal/api/",
        user_id="11111111-1111-1111-1111-111111111111",
        auth_token="jwt-token-xyz",
    )
    assert client.api_url == "https://platform.internal/api"
    assert client.user_id == "11111111-1111-1111-1111-111111111111"
    headers = client._headers()
    assert headers["Content-Type"] == "application/json"
    assert headers["X-User-ID"] == "11111111-1111-1111-1111-111111111111"
    assert headers["Authorization"] == "Bearer jwt-token-xyz"
    client.close()


def test_client_api_error_handling() -> None:
    """Verify client converts HTTP error responses into APIResponseError."""
    mock_transport = httpx.MockTransport(
        lambda request: httpx.Response(
            status_code=404,
            json={
                "type": "https://errors.platform.internal/RESOURCE_NOT_FOUND",
                "title": "Resource Not Found",
                "status": 404,
                "detail": "Run not found",
            },
        )
    )
    mock_http = httpx.Client(transport=mock_transport)
    client = ProvenanceHubClient(api_url="http://test", http_client=mock_http)

    with pytest.raises(APIResponseError) as exc_info:
        client.get_run(uuid.uuid4())

    err = exc_info.value
    assert err.status_code == 404
    assert err.title == "Resource Not Found"
    assert "Run not found" in err.detail


def test_client_connection_error_handling() -> None:
    """Verify client converts connection failure into APIConnectionError."""

    def raise_err(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    mock_transport = httpx.MockTransport(raise_err)
    mock_http = httpx.Client(transport=mock_transport)
    client = ProvenanceHubClient(api_url="http://test", http_client=mock_http)

    with pytest.raises(APIConnectionError) as exc_info:
        client.get_run(uuid.uuid4())
    assert "Failed to connect" in str(exc_info.value)


def test_environment_and_hardware_detection() -> None:
    """Verify environment, hardware, and git detection return expected structures."""
    hw = detect_hardware()
    assert "cpu_count" in hw
    assert hw["cpu_count"] >= 1
    assert "cuda_available" in hw
    assert "gpu_count" in hw

    env = detect_environment()
    assert "python_version" in env
    assert "platform" in env
    assert "installed_packages" in env

    repo, commit, branch = detect_git_info()
    assert repo != ""
    assert len(commit) == 40
    assert branch is not None


def test_calculate_file_sha256(tmp_path: Path) -> None:
    """Verify streaming SHA-256 calculation on local files."""
    dummy_file = tmp_path / "data.bin"
    content = b"Hello ProvenanceHub Platform Lineage!"
    dummy_file.write_bytes(content)

    checksum, size = calculate_file_sha256(dummy_file)
    assert len(checksum) == 64
    assert size == len(content)

    # Missing file error
    with pytest.raises(ArtifactError):
        calculate_file_sha256(tmp_path / "nonexistent.bin")


def test_active_run_context_manager_success() -> None:
    """Verify ActiveRun marks run COMPLETED on clean exit."""
    mock_client = MagicMock(spec=ProvenanceHubClient)
    run_id = str(uuid.uuid4())
    exp_id = str(uuid.uuid4())

    run = ActiveRun(
        client=mock_client,
        run_id=run_id,
        run_name="unit-test-run",
        experiment_id=exp_id,
    )

    with run as r:
        r.log_params({"lr": 0.01})
        r.log_metrics({"accuracy": 0.95}, step=1)
        assert r.status == "RUNNING"

    assert run.status == "COMPLETED"
    mock_client.update_run_status.assert_called_once_with(
        run_id=run_id,
        status="COMPLETED",
        error_message=None,
    )


def test_active_run_context_manager_failure() -> None:
    """Verify ActiveRun marks run FAILED on unhandled exception."""
    mock_client = MagicMock(spec=ProvenanceHubClient)
    run_id = str(uuid.uuid4())
    exp_id = str(uuid.uuid4())

    run = ActiveRun(
        client=mock_client,
        run_id=run_id,
        run_name="failing-run",
        experiment_id=exp_id,
    )

    with pytest.raises(ValueError, match="OOM simulated"):
        with run:
            raise ValueError("OOM simulated")

    assert run.status == "FAILED"
    mock_client.update_run_status.assert_called_once_with(
        run_id=run_id,
        status="FAILED",
        error_message="OOM simulated",
    )


def test_active_run_guard_after_end() -> None:
    """Verify ActiveRun raises ActiveRunError on mutations after termination."""
    mock_client = MagicMock(spec=ProvenanceHubClient)
    run = ActiveRun(
        client=mock_client,
        run_id=uuid.uuid4(),
        run_name="ended-run",
        experiment_id=uuid.uuid4(),
    )
    run.end("COMPLETED")

    with pytest.raises(ActiveRunError, match="has already ended"):
        run.log_metrics({"loss": 0.1})


def test_module_level_active_run_delegation(tmp_path: Path) -> None:
    """Verify provenance_hub module-level functions delegate to the active run."""
    mock_client = MagicMock(spec=ProvenanceHubClient)
    mock_client.create_training_run.return_value = {
        "id": str(uuid.uuid4()),
        "mlflow_run_id": "mlflow-123",
    }
    mock_client.log_metrics.return_value = {"status": "ok"}
    mock_client.log_artifact.return_value = {"status": "ok"}
    mock_client.list_models.return_value = {"items": []}
    mock_client.register_model.return_value = {"id": str(uuid.uuid4())}
    mock_client.create_model_version.return_value = {"id": str(uuid.uuid4())}
    mock_client.transition_model_state.return_value = {"status": "ok"}

    # Must raise if no active run
    provenance_hub.end_run()  # Ensure cleared
    with pytest.raises(ActiveRunError, match="No active run found"):
        provenance_hub.log_metrics({"loss": 0.5})

    # Missing experiment_id raises ConfigurationError
    with pytest.raises(ConfigurationError):
        provenance_hub.start_run(client=mock_client)

    # Start run
    exp_id = uuid.uuid4()
    run = provenance_hub.start_run(
        experiment_id=exp_id,
        project_id=uuid.uuid4(),
        run_name="delegation-test",
        client=mock_client,
    )
    assert provenance_hub.get_active_run() is run

    # Starting second run concurrently raises ActiveRunError
    with pytest.raises(ActiveRunError, match="is already active"):
        provenance_hub.start_run(experiment_id=exp_id, client=mock_client)

    # Delegate operations
    provenance_hub.log_params({"batch_size": 32})
    provenance_hub.log_metrics({"loss": 0.25}, step=5)
    provenance_hub.log_dataset(uuid.uuid4())
    provenance_hub.log_code_version("https://git.internal/repo.git", "a" * 40, "main")
    provenance_hub.log_environment()

    dummy_art = tmp_path / "model.bin"
    dummy_art.write_bytes(b"checkpoint")
    provenance_hub.log_artifact(dummy_art, "checkpoints/model.bin")

    provenance_hub.log_model(
        model_name="my-model",
        version_tag="1.0.0",
        storage_uri="s3://models/my-model/1.0.0",
        weights_path=dummy_art,
    )

    mv_id = uuid.uuid4()
    provenance_hub.request_approval(mv_id)
    provenance_hub.promote_model(mv_id, "RELEASED")
    provenance_hub.publish_model(mv_id, notes="Official release")

    # End run
    provenance_hub.end_run()
    assert provenance_hub.get_active_run() is None


def test_client_publish_model_to_released() -> None:
    """Verify ProvenanceHubClient publish_model calls promotion to RELEASED."""
    captured_requests: list[httpx.Request] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        if request.method == "POST" and "/promotions" in request.url.path:
            return httpx.Response(
                201,
                json={
                    "id": "22222222-2222-2222-2222-222222222222",
                    "model_version_id": "11111111-1111-1111-1111-111111111111",
                    "from_stage": "APPROVED",
                    "to_stage": "RELEASED",
                    "promoted_by": "33333333-3333-3333-3333-333333333333",
                    "notes": "Published to official model catalog",
                    "promoted_at": "2026-09-22T12:00:00Z",
                },
            )
        return httpx.Response(404)

    client = ProvenanceHubClient(
        api_url="http://testserver",
        http_client=httpx.Client(transport=httpx.MockTransport(mock_handler)),
    )

    mv_id = "11111111-1111-1111-1111-111111111111"
    pub_res = client.publish_model(model_version_id=mv_id)
    assert pub_res["to_stage"] == "RELEASED"
    assert len(captured_requests) == 1
    assert captured_requests[0].method == "POST"
    assert f"/api/v1/model-versions/{mv_id}/promotions" in captured_requests[0].url.path

    client.close()


def test_client_auth_login_and_get_current_user() -> None:
    """Verify SDK client login updates Authorization header and fetches user profile."""
    captured_requests: list[httpx.Request] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        if request.url.path == "/api/v1/auth/token":
            return httpx.Response(
                status_code=200,
                json={
                    "access_token": "mocked-jwt-token-abc-123",
                    "token_type": "bearer",
                    "expires_in": 3600,
                    "user": {
                        "id": "22222222-2222-2222-2222-222222222222",
                        "username": "ml_alice",
                        "email": "alice@provenancehub.local",
                        "full_name": "Alice ML",
                        "role": "ML_ENGINEER",
                        "is_active": True,
                        "created_at": "2026-09-07T00:00:00Z",
                    },
                },
            )
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(
                status_code=200,
                json={
                    "id": "22222222-2222-2222-2222-222222222222",
                    "username": "ml_alice",
                    "email": "alice@provenancehub.local",
                    "full_name": "Alice ML",
                    "role": "ML_ENGINEER",
                    "is_active": True,
                    "created_at": "2026-09-07T00:00:00Z",
                },
            )
        return httpx.Response(status_code=404, json={"detail": "Not found"})

    client = ProvenanceHubClient(
        api_url="http://testserver",
        http_client=httpx.Client(transport=httpx.MockTransport(mock_handler)),
    )

    # 1. Login
    login_res = client.login("ml_alice", "secret123")
    assert login_res["access_token"] == "mocked-jwt-token-abc-123"
    assert client.auth_token == "mocked-jwt-token-abc-123"
    assert client._headers()["Authorization"] == "Bearer mocked-jwt-token-abc-123"

    # 2. Get current user
    user_res = client.get_current_user()
    assert user_res["username"] == "ml_alice"
    assert user_res["role"] == "ML_ENGINEER"

    client.close()


def test_client_team_and_project_management() -> None:
    """Verify SDK client methods for team and project lifecycle."""
    captured: list[httpx.Request] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        path = request.url.path
        if path == "/api/v1/teams" and request.method == "POST":
            return httpx.Response(201, json={"id": "team-uuid-1", "name": "NLP Team"})
        if path == "/api/v1/teams/team-uuid-1" and request.method == "GET":
            return httpx.Response(200, json={"id": "team-uuid-1", "name": "NLP Team"})
        if path == "/api/v1/teams" and request.method == "GET":
            return httpx.Response(200, json={"items": [{"id": "team-uuid-1"}], "total": 1})
        if path == "/api/v1/teams/team-uuid-1/members" and request.method == "POST":
            return httpx.Response(
                201, json={"team_id": "team-uuid-1", "user_id": "user-uuid-1", "role": "MEMBER"}
            )
        if path == "/api/v1/teams/team-uuid-1/members" and request.method == "GET":
            return httpx.Response(200, json=[{"team_id": "team-uuid-1", "user_id": "user-uuid-1"}])
        if path == "/api/v1/projects" and request.method == "POST":
            return httpx.Response(
                201, json={"id": "proj-uuid-1", "team_id": "team-uuid-1", "name": "NLP Project"}
            )
        if path == "/api/v1/projects/proj-uuid-1" and request.method == "GET":
            return httpx.Response(200, json={"id": "proj-uuid-1", "name": "NLP Project"})
        if path == "/api/v1/projects" and request.method == "GET":
            return httpx.Response(200, json={"items": [{"id": "proj-uuid-1"}], "total": 1})
        return httpx.Response(404, json={"detail": "Not found"})

    client = ProvenanceHubClient(
        api_url="http://testserver",
        http_client=httpx.Client(transport=httpx.MockTransport(mock_handler)),
    )

    t = client.create_team(name="NLP Team", description="NLP")
    assert t["id"] == "team-uuid-1"

    t_get = client.get_team("team-uuid-1")
    assert t_get["name"] == "NLP Team"

    t_list = client.list_teams()
    assert t_list["total"] == 1

    m = client.add_team_member("team-uuid-1", "user-uuid-1", role="MEMBER")
    assert m["user_id"] == "user-uuid-1"

    m_list = client.list_team_members("team-uuid-1")
    assert len(m_list) == 1

    p = client.create_project(team_id="team-uuid-1", name="NLP Project")
    assert p["id"] == "proj-uuid-1"

    p_get = client.get_project("proj-uuid-1")
    assert p_get["name"] == "NLP Project"

    p_list = client.list_projects(team_id="team-uuid-1")
    assert p_list["total"] == 1

    assert len(captured) == 8
    client.close()


def test_client_audit_events() -> None:
    """Verify SDK client list_audit_events and get_audit_event calls."""
    captured: list[httpx.Request] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        path = request.url.path
        if path == "/api/v1/audit" and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 1,
                            "action": "CREATE",
                            "resource_type": "Model",
                            "resource_id": "model-123",
                            "details": {},
                        }
                    ],
                    "total": 1,
                    "offset": 0,
                    "limit": 50,
                },
            )
        if path == "/api/v1/audit/1" and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "id": 1,
                    "action": "CREATE",
                    "resource_type": "Model",
                    "resource_id": "model-123",
                    "details": {},
                },
            )
        return httpx.Response(404, json={"detail": "Not found"})

    client = ProvenanceHubClient(
        api_url="http://testserver",
        http_client=httpx.Client(transport=httpx.MockTransport(mock_handler)),
    )

    res = client.list_audit_events(action="CREATE", resource_type="Model", limit=20, offset=0)
    assert res["total"] == 1
    assert len(res["items"]) == 1
    assert res["items"][0]["action"] == "CREATE"
    assert "action=CREATE" in str(captured[0].url)
    assert "resource_type=Model" in str(captured[0].url)

    event = client.get_audit_event(1)
    assert event["id"] == 1
    assert event["resource_type"] == "Model"
    assert captured[1].url.path == "/api/v1/audit/1"

    client.close()


def test_standalone_request_approval_without_active_run() -> None:
    """Verify provenance_hub.request_approval works standalone when no run is active."""
    captured: list[httpx.Request] = []
    target_mv_id = str(uuid.uuid4())

    def mock_handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        if request.url.path == "/api/v1/approvals" and request.method == "POST":
            return httpx.Response(
                201,
                json={
                    "id": str(uuid.uuid4()),
                    "model_version_id": target_mv_id,
                    "requested_by": str(uuid.uuid4()),
                    "decision": "PENDING",
                    "lifecycle_state": "PENDING_APPROVAL",
                    "decision_notes": "Quality gate passed",
                    "created_at": "2026-09-21T12:00:00Z",
                },
            )
        return httpx.Response(404, json={"detail": "Not found"})

    client = ProvenanceHubClient(
        api_url="http://testserver",
        http_client=httpx.Client(transport=httpx.MockTransport(mock_handler)),
    )

    # Ensure no active run
    assert provenance_hub.get_active_run() is None

    # Call top-level request_approval providing client
    resp = provenance_hub.request_approval(
        model_version_id=target_mv_id,
        notes="Quality gate passed",
        client=client,
    )
    assert resp["decision"] == "PENDING"
    assert resp["lifecycle_state"] == "PENDING_APPROVAL"
    assert resp["model_version_id"] == target_mv_id
    assert len(captured) == 1
    assert captured[0].url.path == "/api/v1/approvals"

    client.close()
