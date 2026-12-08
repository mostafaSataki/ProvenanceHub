"""Comprehensive tests for Evaluation quality gates, Approvals RBAC, and Promotions."""

from collections.abc import AsyncGenerator
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    ModelLifecycleState,
    UserRole,
)
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database with enforced foreign keys."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client with session override."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seeded_env(test_db: AsyncSession) -> dict[str, Any]:
    """Seed users with different roles, project, dataset, and model version."""
    admin_user = User(
        username="admin_lead",
        email="admin@platform.internal",
        full_name="Platform Admin",
        role=UserRole.ADMIN,
    )
    approver_user = User(
        username="lead_approver",
        email="approver@platform.internal",
        full_name="Chief Approver",
        role=UserRole.APPROVER,
    )
    ml_engineer = User(
        username="ml_practitioner",
        email="mle@platform.internal",
        full_name="ML Engineer",
        role=UserRole.ML_ENGINEER,
    )
    viewer_user = User(
        username="viewer_user",
        email="viewer@platform.internal",
        full_name="Guest Viewer",
        role=UserRole.VIEWER,
    )

    team = Team(name="AI Research")
    test_db.add_all([admin_user, approver_user, ml_engineer, viewer_user, team])
    await test_db.flush()

    members = [
        TeamMember(team_id=team.id, user_id=admin_user.id, role="ADMIN"),
        TeamMember(team_id=team.id, user_id=approver_user.id, role="MEMBER"),
        TeamMember(team_id=team.id, user_id=ml_engineer.id, role="MEMBER"),
    ]
    test_db.add_all(members)
    await test_db.flush()

    project = Project(team_id=team.id, name="Qwen-Platform", created_by=admin_user.id)
    test_db.add(project)
    await test_db.flush()

    dataset = Dataset(
        project_id=project.id,
        name="evaluation-benchmark",
        format="parquet",
        created_by=admin_user.id,
    )
    test_db.add(dataset)
    await test_db.flush()

    dataset_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/eval/v1.0.0/",
        checksum_sha256="a" * 64,
        size_bytes=50000,
        created_by=admin_user.id,
    )
    test_db.add(dataset_version)
    await test_db.flush()

    model = Model(
        project_id=project.id,
        name="qwen-persian-base",
        framework="PyTorch",
        architecture="TransformerDecoder",
        owner_id=ml_engineer.id,
    )
    test_db.add(model)
    await test_db.flush()

    model_version = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://platform-artifacts/models/qwen/1.0.0/",
        weights_checksum_sha256="b" * 64,
        size_bytes=10000000,
        lifecycle_state=ModelLifecycleState.TRAINED,
        created_by=ml_engineer.id,
    )
    test_db.add(model_version)
    await test_db.commit()

    return {
        "admin": admin_user,
        "approver": approver_user,
        "engineer": ml_engineer,
        "viewer": viewer_user,
        "team": team,
        "project": project,
        "dataset": dataset,
        "dataset_version": dataset_version,
        "model": model,
        "model_version": model_version,
    }


# =========================================================================
# TEST-EVAL-001: Attach evaluation referencing exact ModelVersion
# =========================================================================


@pytest.mark.asyncio
async def test_eval_001_attach_evaluation(client: AsyncClient, seeded_env: dict[str, Any]):
    """Verify evaluation attaches to exact ModelVersion and checks thresholds."""
    engineer = seeded_env["engineer"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]
    model = seeded_env["model"]

    payload = {
        "model_version_id": str(mv.id),
        "eval_dataset_version_id": str(dv.id),
        "eval_type": "benchmark_accuracy",
        "metrics": {"exact_match": 0.94, "loss": 0.12},
        "thresholds": {"exact_match": 0.90, "loss": 0.20},
        "report_artifact_uri": "s3://evaluations/reports/run_01.json",
    }

    resp = await client.post(
        "/api/v1/evaluations",
        json=payload,
        headers={"X-User-ID": str(engineer.id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["model_version_id"] == str(mv.id)
    assert data["eval_dataset_version_id"] == str(dv.id)
    assert data["evaluator_id"] == str(engineer.id)
    assert data["status"] == "PASSED"

    eval_id = data["id"]

    # Verify fetching details
    get_res = await client.get(f"/api/v1/evaluations/{eval_id}")
    assert get_res.status_code == 200
    assert get_res.json()["eval_type"] == "benchmark_accuracy"

    # Verify listing by model version
    list_res = await client.get(
        f"/api/v1/models/{model.id}/versions/{mv.id}/evaluations",
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    # Verify model version was transitioned from TRAINED to EVALUATED
    mv_res = await client.get(f"/api/v1/model-versions/{mv.id}")
    assert mv_res.status_code == 200
    assert mv_res.json()["lifecycle_state"] == "EVALUATED"


# =========================================================================
# TEST-EVAL-002: Failed evaluation prevents entering APPROVED state
# =========================================================================


@pytest.mark.asyncio
async def test_eval_002_failed_evaluation_blocks_approval(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """Verify failed evaluation prevents model entering APPROVED state."""
    engineer = seeded_env["engineer"]
    approver = seeded_env["approver"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    # Post an evaluation that fails the threshold (accuracy 0.75 < 0.90)
    fail_payload = {
        "model_version_id": str(mv.id),
        "eval_dataset_version_id": str(dv.id),
        "eval_type": "safety_benchmark",
        "metrics": {"exact_match": 0.75},
        "thresholds": {"exact_match": 0.90},
    }
    eval_resp = await client.post(
        "/api/v1/evaluations",
        json=fail_payload,
        headers={"X-User-ID": str(engineer.id)},
    )
    assert eval_resp.status_code == 201
    assert eval_resp.json()["status"] == "FAILED"

    # Attempting to request approval MUST fail
    appr_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id), "notes": "Please approve"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert appr_resp.status_code == 400
    assert "evaluations have failed" in appr_resp.json()["detail"]

    bypass_resp = await client.patch(
        f"/api/v1/model-versions/{mv.id}/state",
        json={"target_state": "APPROVED", "reason": "Bypassing checks"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert bypass_resp.status_code == 400
    assert "invalid transition" in bypass_resp.json()["detail"].lower()


# =========================================================================
# Negative Test: Skip Evaluation -> Attempt Approval -> FAIL
# =========================================================================


@pytest.mark.asyncio
async def test_skip_evaluation_blocks_approval(client: AsyncClient, seeded_env: dict[str, Any]):
    """Verify attempting to request approval without any evaluations fails."""
    engineer = seeded_env["engineer"]
    mv = seeded_env["model_version"]

    resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id)},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert resp.status_code == 400
    assert "No evaluations found" in resp.json()["detail"]


# =========================================================================
# TEST-APPROVAL-001: Authorized user approves model
# =========================================================================


@pytest.mark.asyncio
async def test_approval_001_authorized_user_approves(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """Authorized approver approves model version; model enters APPROVED & frozen."""
    engineer = seeded_env["engineer"]
    approver = seeded_env["approver"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]
    model = seeded_env["model"]

    # 1. Successful evaluation
    eval_resp = await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"score": 0.98},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )
    assert eval_resp.status_code == 201

    # 2. Request approval
    req_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id), "notes": "Production candidate"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert req_resp.status_code == 201
    approval = req_resp.json()
    assert approval["decision"] == "PENDING"
    approval_id = approval["id"]

    # 3. Authorized decision by APPROVER
    decide_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "APPROVED", "notes": "Model exceeds benchmark targets"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert decide_resp.status_code == 200
    decided = decide_resp.json()
    assert decided["decision"] == "APPROVED"
    assert decided["approver_id"] == str(approver.id)

    # 4. Check model version state and immutability freeze
    mv_check = await client.get(f"/api/v1/model-versions/{mv.id}")
    assert mv_check.status_code == 200
    assert mv_check.json()["lifecycle_state"] == "APPROVED"
    assert mv_check.json()["is_frozen"] is True

    # 5. Check model approval endpoint
    model_appr = await client.get(f"/api/v1/models/{model.id}/versions/{mv.id}/approval")
    assert model_appr.status_code == 200
    assert model_appr.json()["decision"] == "APPROVED"


# =========================================================================
# TEST-APPROVAL-002: Unauthorized user attempts approval -> 403 Forbidden
# =========================================================================


@pytest.mark.asyncio
async def test_approval_002_unauthorized_user_forbidden(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """Non-approver role receives RFC 7807 403 Forbidden on approval attempt."""
    engineer = seeded_env["engineer"]
    viewer = seeded_env["viewer"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    # 1. Successful evaluation
    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"score": 0.95},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )

    # 2. Request approval
    req_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id)},
        headers={"X-User-ID": str(engineer.id)},
    )
    approval_id = req_resp.json()["id"]

    # 3. ML Engineer attempts approval decision -> 403 Forbidden
    eng_decide = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "APPROVED", "notes": "Self approval attempt"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert eng_decide.status_code == 403
    assert eng_decide.json()["title"] == "Permission Denied"

    # 4. Viewer attempts approval decision -> 403 Forbidden
    viewer_decide = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "APPROVED", "notes": "Viewer attempt"},
        headers={"X-User-ID": str(viewer.id)},
    )
    assert viewer_decide.status_code == 403
    assert viewer_decide.json()["title"] == "Permission Denied"


# =========================================================================
# TEST-APPROVAL-003: Reject model -> becomes REJECTED
# =========================================================================


@pytest.mark.asyncio
async def test_approval_003_reject_model(client: AsyncClient, seeded_env: dict[str, Any]):
    """Approver rejects model; model becomes REJECTED."""
    engineer = seeded_env["engineer"]
    approver = seeded_env["approver"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"score": 0.95},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )

    req_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id)},
        headers={"X-User-ID": str(engineer.id)},
    )
    approval_id = req_resp.json()["id"]

    reject_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "REJECTED", "notes": "Hallucination risks detected in manual audit"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["decision"] == "REJECTED"

    # Model version becomes REJECTED
    mv_check = await client.get(f"/api/v1/model-versions/{mv.id}")
    assert mv_check.status_code == 200
    assert mv_check.json()["lifecycle_state"] == "REJECTED"


# =========================================================================
# TEST-APPROVAL-004: Rejected model attempts promotion -> operation rejected
# =========================================================================


@pytest.mark.asyncio
async def test_approval_004_rejected_model_cannot_be_promoted(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """Promotion of rejected model is strictly rejected."""
    engineer = seeded_env["engineer"]
    approver = seeded_env["approver"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    # Setup model in REJECTED state
    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"score": 0.95},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )
    req_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id)},
        headers={"X-User-ID": str(engineer.id)},
    )
    await client.post(
        f"/api/v1/approvals/{req_resp.json()['id']}/decide",
        json={"decision": "REJECTED", "notes": "Rejected by governance"},
        headers={"X-User-ID": str(approver.id)},
    )

    # 1. Attempt promotion endpoint -> 400 Bad Request
    prom_resp = await client.post(
        f"/api/v1/model-versions/{mv.id}/promotions",
        json={"to_stage": "RELEASED", "notes": "Sneak into release"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert prom_resp.status_code == 400
    assert "REJECTED state and cannot be promoted" in prom_resp.json()["detail"]

    # 2. Attempt direct state transition -> 400 Bad Request
    direct_resp = await client.patch(
        f"/api/v1/model-versions/{mv.id}/state",
        json={"target_state": "RELEASED", "reason": "Direct jump"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert direct_resp.status_code == 400
    assert "invalid transition" in direct_resp.json()["detail"].lower()
    assert "rejected" in direct_resp.json()["detail"].lower()


# =========================================================================
# Promotion of Approved Model to RELEASED
# =========================================================================


@pytest.mark.asyncio
async def test_promotion_of_approved_model_success(client: AsyncClient, seeded_env: dict[str, Any]):
    """Approved model successfully promoted to RELEASED with audit event."""
    engineer = seeded_env["engineer"]
    approver = seeded_env["approver"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    # 1. Evaluation
    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"score": 0.96},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )

    # 2. Approval Request
    req_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id)},
        headers={"X-User-ID": str(engineer.id)},
    )

    # 3. Decision by APPROVER
    await client.post(
        f"/api/v1/approvals/{req_resp.json()['id']}/decide",
        json={"decision": "APPROVED", "notes": "Approved for release"},
        headers={"X-User-ID": str(approver.id)},
    )

    # 4. Promotion to RELEASED
    prom_resp = await client.post(
        f"/api/v1/model-versions/{mv.id}/promotions",
        json={"to_stage": "RELEASED", "notes": "Promoted to public registry"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert prom_resp.status_code == 201
    prom_data = prom_resp.json()
    assert prom_data["from_stage"] == "APPROVED"
    assert prom_data["to_stage"] == "RELEASED"

    # 5. List promotions
    list_prom = await client.get(f"/api/v1/model-versions/{mv.id}/promotions")
    assert list_prom.status_code == 200
    assert list_prom.json()["total"] == 1
    assert list_prom.json()["items"][0]["to_stage"] == "RELEASED"


# =========================================================================
# TEST: Idempotency: Duplicate approval request returns existing record without overwrite
# =========================================================================


@pytest.mark.asyncio
async def test_approval_request_idempotent_returns_existing_without_overwriting(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """Calling POST /approvals repeatedly returns the existing open request without overwriting notes or requester."""
    engineer = seeded_env["engineer"]
    admin = seeded_env["admin"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    # 1. Pass evaluation
    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality_benchmark",
            "metrics": {"acc": 0.97},
            "thresholds": {"acc": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )

    # 2. First submission
    resp1 = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id), "notes": "Initial request from ML Engineer"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert resp1.status_code in (200, 201)
    data1 = resp1.json()
    assert data1["decision"] == "PENDING"
    assert data1["decision_notes"] == "Initial request from ML Engineer"
    assert data1["requested_by"] == str(engineer.id)

    # 3. Second submission (e.g. from Admin or retry)
    resp2 = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id), "notes": "Second request from Admin"},
        headers={"X-User-ID": str(admin.id)},
    )
    assert resp2.status_code in (200, 201)
    data2 = resp2.json()
    # Must be identical open approval without overwriting original requester and notes
    assert data2["id"] == data1["id"]
    assert data2["requested_by"] == str(engineer.id)
    assert data2["decision_notes"] == "Initial request from ML Engineer"
    assert data2["decision"] == "PENDING"


# =========================================================================
# TEST: Decided approval cannot be resubmitted to Pending
# =========================================================================


@pytest.mark.asyncio
async def test_approval_request_resubmission_of_decided_model_fails(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """An approved or rejected model version cannot be resubmitted for approval."""
    engineer = seeded_env["engineer"]
    approver = seeded_env["approver"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"score": 0.96},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )

    req_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id), "notes": "Candidate"},
        headers={"X-User-ID": str(engineer.id)},
    )
    approval_id = req_resp.json()["id"]

    # Decide: REJECTED
    await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "REJECTED", "notes": "Failed security criteria"},
        headers={"X-User-ID": str(approver.id)},
    )

    # Attempt re-submitting for review -> MUST FAIL with 400
    resubmit_resp = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id), "notes": "Trying again"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert resubmit_resp.status_code == 400
    assert "already been finalized" in resubmit_resp.json()["detail"].lower()


# =========================================================================
# TEST: State transition to PENDING_APPROVAL enforces evaluation gates
# =========================================================================


@pytest.mark.asyncio
async def test_state_transition_pending_approval_delegates_to_approval_service(
    client: AsyncClient, seeded_env: dict[str, Any]
):
    """PATCH /state with target_state=PENDING_APPROVAL cannot bypass evaluations."""
    engineer = seeded_env["engineer"]
    mv = seeded_env["model_version"]
    dv = seeded_env["dataset_version"]

    # In TRAINED state without evaluation, PATCH /state to PENDING_APPROVAL is an invalid jump (400)
    resp_uneval = await client.patch(
        f"/api/v1/model-versions/{mv.id}/state",
        json={"target_state": "PENDING_APPROVAL", "reason": "Bypassing eval"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert resp_uneval.status_code == 400
    assert "invalid transition" in resp_uneval.json()["detail"].lower()

    # Pass evaluation -> model becomes EVALUATED
    eval_resp = await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "accuracy",
            "metrics": {"score": 0.95},
            "thresholds": {"score": 0.90},
        },
        headers={"X-User-ID": str(engineer.id)},
    )
    assert eval_resp.status_code == 201

    # Now transition via PATCH /state to PENDING_APPROVAL succeeds and creates formal Approval
    patch_resp = await client.patch(
        f"/api/v1/model-versions/{mv.id}/state",
        json={"target_state": "PENDING_APPROVAL", "reason": "Formal request via state API"},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["lifecycle_state"] == "PENDING_APPROVAL"

    # Verify formal approval record exists
    appr_resp = await client.get(f"/api/v1/models/{mv.model_id}/versions/{mv.id}/approval")
    assert appr_resp.status_code == 200
    assert appr_resp.json()["decision"] == "PENDING"
    assert appr_resp.json()["decision_notes"] == "Formal request via state API"

