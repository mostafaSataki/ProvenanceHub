"""Comprehensive tests for Append-Only Audit Event Logging and RBAC query inspection.

Covers:
- TEST-AUDIT-001: Immutability enforcement (database listener blocks updates/deletes, no HTTP mutation endpoints)
- TEST-AUDIT-002: RBAC query restrictions (ADMIN and AUDITOR permitted; other roles and anonymous rejected)
- TEST-AUDIT-003: LOGIN audit event recorded on authentication
- TEST-AUDIT-004: CREATE audit events recorded across core domain entities
- TEST-AUDIT-005: APPROVE & REJECT audit events recorded in approval decision flow
- TEST-AUDIT-006: PROMOTE, DEPLOY, & PUBLISH audit events recorded in lifecycle & catalog flows
- TEST-AUDIT-007: PERMISSION_CHANGE audit events recorded on membership add/remove
- TEST-AUDIT-008: Audit query filtering (action, resource, user, timestamps) and pagination
"""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.api.deps import get_mlflow_service
from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.exceptions import ImmutabilityViolationError
from services.platform_api.src.main import app
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    AuditAction,
    ModelLifecycleState,
    UserRole,
)
from services.platform_api.src.models.experiment import Experiment
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.mlflow_service import MLflowService


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database with foreign key support."""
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
    """AsyncClient configured with test database session override and mock external services."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield test_db

    def mock_mlflow_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "run": {
                    "info": {
                        "run_id": "mock_mlflow_run_123",
                        "experiment_id": "0",
                        "status": "RUNNING",
                    }
                }
            },
        )

    mock_mlflow = MLflowService(
        tracking_uri="http://mock-mlflow:5000",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(mock_mlflow_handler)),
    )

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_mlflow_service] = lambda: mock_mlflow
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def audit_env(test_db: AsyncSession) -> dict[str, Any]:
    """Seed test environment with users representing all relevant roles, plus initial team/project."""
    admin_user = User(
        username="audit_admin",
        email="admin@platform.internal",
        full_name="Platform Admin",
        role=UserRole.ADMIN,
        is_active=True,
    )
    auditor_user = User(
        username="compliance_auditor",
        email="auditor@platform.internal",
        full_name="Security Auditor",
        role=UserRole.AUDITOR,
        is_active=True,
    )
    approver_user = User(
        username="model_approver",
        email="approver@platform.internal",
        full_name="Model Approver",
        role=UserRole.APPROVER,
        is_active=True,
    )
    ml_engineer = User(
        username="ml_practitioner",
        email="mle@platform.internal",
        full_name="ML Practitioner",
        role=UserRole.ML_ENGINEER,
        is_active=True,
    )
    viewer_user = User(
        username="read_only_viewer",
        email="viewer@platform.internal",
        full_name="Viewer User",
        role=UserRole.VIEWER,
        is_active=True,
    )
    team = Team(name="NLP Research", description="Core NLP Team")
    test_db.add_all([admin_user, auditor_user, approver_user, ml_engineer, viewer_user, team])
    await test_db.flush()

    members = [
        TeamMember(team_id=team.id, user_id=admin_user.id, role="ADMIN"),
        TeamMember(team_id=team.id, user_id=approver_user.id, role="MEMBER"),
        TeamMember(team_id=team.id, user_id=ml_engineer.id, role="MEMBER"),
    ]
    test_db.add_all(members)
    await test_db.flush()

    project = Project(team_id=team.id, name="Sovereign-LLM", created_by=admin_user.id)
    test_db.add(project)
    await test_db.flush()

    dataset = Dataset(
        project_id=project.id,
        name="persian-instruct",
        format="parquet",
        created_by=admin_user.id,
    )
    test_db.add(dataset)
    await test_db.flush()

    dataset_version = DatasetVersion(
        dataset_id=dataset.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/instruct/v1.0.0/",
        checksum_sha256="c" * 64,
        size_bytes=42000,
        created_by=admin_user.id,
    )
    test_db.add(dataset_version)
    await test_db.flush()

    model = Model(
        project_id=project.id,
        name="llama-persian-7b",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=ml_engineer.id,
    )
    test_db.add(model)
    await test_db.flush()

    model_version = ModelVersion(
        model_id=model.id,
        version_tag="1.0.0",
        storage_uri="s3://platform-artifacts/models/llama/1.0.0/",
        weights_checksum_sha256="d" * 64,
        size_bytes=14000000,
        lifecycle_state=ModelLifecycleState.DRAFT,
        created_by=ml_engineer.id,
    )
    test_db.add(model_version)
    await test_db.commit()

    return {
        "admin": admin_user,
        "auditor": auditor_user,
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
# TEST-AUDIT-001: Immutability Enforcement
# =========================================================================
@pytest.mark.asyncio
async def test_audit_001_immutability_enforced(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify audit records cannot be modified or deleted via DB or HTTP."""
    admin = audit_env["admin"]
    admin_id_str = str(admin.id)

    # 1. Insert an audit record
    event_record = AuditEvent(
        action=AuditAction.CREATE,
        resource_type="TestResource",
        resource_id="res-1",
        user_id=admin.id,
        user_name=admin.username,
        details={"note": "original"},
    )
    test_db.add(event_record)
    await test_db.commit()
    await test_db.refresh(event_record)
    record_id = event_record.id

    # 2. Attempt direct UPDATE on AuditEvent in database -> raises ImmutabilityViolationError
    event_record.resource_id = "tampered-id"
    with pytest.raises(
        ImmutabilityViolationError, match="strictly append-only and cannot be updated"
    ):
        await test_db.flush()
    await test_db.rollback()

    # Re-fetch the clean record
    event_record = await test_db.get(AuditEvent, record_id)
    assert event_record is not None
    assert event_record.resource_id == "res-1"

    # 3. Attempt direct DELETE on AuditEvent in database -> raises ImmutabilityViolationError
    await test_db.delete(event_record)
    with pytest.raises(
        ImmutabilityViolationError, match="strictly append-only and cannot be deleted"
    ):
        await test_db.flush()
    await test_db.rollback()

    # 4. Attempt mutation via HTTP endpoints -> 405 Method Not Allowed
    post_res = await client.post(
        "/api/v1/audit",
        json={"action": "CREATE"},
        headers={"X-User-ID": admin_id_str},
    )
    assert post_res.status_code == 405

    put_res = await client.put(
        f"/api/v1/audit/{record_id}",
        json={"action": "UPDATE"},
        headers={"X-User-ID": admin_id_str},
    )
    assert put_res.status_code == 405

    delete_res = await client.delete(
        f"/api/v1/audit/{record_id}",
        headers={"X-User-ID": admin_id_str},
    )
    assert delete_res.status_code == 405


# =========================================================================
# TEST-AUDIT-002: RBAC Query Restrictions
# =========================================================================
@pytest.mark.asyncio
async def test_audit_002_rbac_query_restrictions(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify only ADMIN and AUDITOR roles can inspect audit trails."""
    admin = audit_env["admin"]
    auditor = audit_env["auditor"]
    viewer = audit_env["viewer"]
    engineer = audit_env["engineer"]

    # Seed an audit record
    ev = AuditEvent(
        action=AuditAction.LOGIN,
        resource_type="User",
        resource_id=str(admin.id),
        user_id=admin.id,
        user_name=admin.username,
    )
    test_db.add(ev)
    await test_db.commit()
    await test_db.refresh(ev)

    # 1. ADMIN access -> 200 OK
    admin_resp = await client.get("/api/v1/audit", headers={"X-User-ID": str(admin.id)})
    assert admin_resp.status_code == 200
    assert admin_resp.json()["total"] >= 1

    admin_detail = await client.get(f"/api/v1/audit/{ev.id}", headers={"X-User-ID": str(admin.id)})
    assert admin_detail.status_code == 200
    assert admin_detail.json()["id"] == ev.id

    # 2. AUDITOR access -> 200 OK
    auditor_resp = await client.get("/api/v1/audit", headers={"X-User-ID": str(auditor.id)})
    assert auditor_resp.status_code == 200
    assert auditor_resp.json()["total"] >= 1

    auditor_detail = await client.get(
        f"/api/v1/audit/{ev.id}", headers={"X-User-ID": str(auditor.id)}
    )
    assert auditor_detail.status_code == 200
    assert auditor_detail.json()["id"] == ev.id

    # 3. VIEWER access -> 403 Forbidden
    viewer_resp = await client.get("/api/v1/audit", headers={"X-User-ID": str(viewer.id)})
    assert viewer_resp.status_code == 403
    assert viewer_resp.json()["type"] == "https://errors.platform.internal/PERMISSION_DENIED"

    viewer_detail = await client.get(
        f"/api/v1/audit/{ev.id}", headers={"X-User-ID": str(viewer.id)}
    )
    assert viewer_detail.status_code == 403
    assert viewer_detail.json()["type"] == "https://errors.platform.internal/PERMISSION_DENIED"

    # 4. ML_ENGINEER access -> 403 Forbidden
    eng_resp = await client.get("/api/v1/audit", headers={"X-User-ID": str(engineer.id)})
    assert eng_resp.status_code == 403
    assert eng_resp.json()["type"] == "https://errors.platform.internal/PERMISSION_DENIED"

    # 5. Unknown / invalid user credentials -> 401 Unauthorized
    anon_resp = await client.get("/api/v1/audit", headers={"X-User-ID": str(uuid.uuid4())})
    assert anon_resp.status_code == 401
    assert anon_resp.json()["type"] == "https://errors.platform.internal/UNAUTHORIZED"


# =========================================================================
# TEST-AUDIT-003: LOGIN Audit Record Generation
# =========================================================================
@pytest.mark.asyncio
async def test_audit_003_login_audit_record_generated(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify user login via /api/v1/auth/token generates a LOGIN audit event."""
    admin = audit_env["admin"]
    engineer = audit_env["engineer"]

    login_resp = await client.post(
        "/api/v1/auth/token",
        json={"username": engineer.username, "password": "any_password"},
    )
    assert login_resp.status_code == 200

    # Query audit logs as admin
    audit_resp = await client.get(
        "/api/v1/audit",
        params={"action": "LOGIN", "user_id": str(engineer.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert audit_resp.status_code == 200
    data = audit_resp.json()
    assert data["total"] >= 1
    login_event = next(e for e in data["items"] if e["action"] == "LOGIN")
    assert login_event["resource_type"] == "User"
    assert login_event["resource_id"] == str(engineer.id)
    assert login_event["user_name"] == engineer.username


# =========================================================================
# TEST-AUDIT-004: CREATE Audit Events Across Domain Entities
# =========================================================================
@pytest.mark.asyncio
async def test_audit_004_create_events_generated(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify asset creations (Team, Project, Model, ModelVersion, Dataset, DatasetVersion, TrainingRun, Evaluation) generate CREATE audit events."""
    admin = audit_env["admin"]

    # 1. Create Team
    team_resp = await client.post(
        "/api/v1/teams",
        json={"name": "GenAI-Core", "description": "Core generative models"},
        headers={"X-User-ID": str(admin.id)},
    )
    assert team_resp.status_code == 201
    new_team_id = team_resp.json()["id"]

    # 2. Create Project
    proj_resp = await client.post(
        "/api/v1/projects",
        json={"team_id": new_team_id, "name": "DeepSeek-Persian"},
        headers={"X-User-ID": str(admin.id)},
    )
    assert proj_resp.status_code == 201
    new_proj_id = proj_resp.json()["id"]

    # 3. Create Model
    model_resp = await client.post(
        "/api/v1/models",
        json={
            "project_id": new_proj_id,
            "name": "deepseek-7b-persian",
            "framework": "PyTorch",
            "architecture": "DeepSeekDecoder",
        },
        headers={"X-User-ID": str(admin.id)},
    )
    assert model_resp.status_code == 201
    new_model_id = model_resp.json()["id"]

    # 4. Create ModelVersion
    mv_resp = await client.post(
        f"/api/v1/models/{new_model_id}/versions",
        json={
            "version_tag": "1.0.0",
            "storage_uri": "s3://models/deepseek/1.0.0/",
            "weights_checksum_sha256": "e" * 64,
            "size_bytes": 12000000,
        },
        headers={"X-User-ID": str(admin.id)},
    )
    assert mv_resp.status_code == 201
    new_mv_id = mv_resp.json()["id"]

    # 5. Create Dataset
    ds_resp = await client.post(
        "/api/v1/datasets",
        json={
            "project_id": new_proj_id,
            "name": "raw-persian-corpus",
            "format": "parquet",
        },
        headers={"X-User-ID": str(admin.id)},
    )
    assert ds_resp.status_code == 201
    new_ds_id = ds_resp.json()["id"]

    # 6. Create DatasetVersion
    dv_resp = await client.post(
        f"/api/v1/datasets/{new_ds_id}/versions",
        json={
            "version_tag": "v1.0.0",
            "storage_uri": "s3://datasets/raw/v1.0.0/",
            "checksum_sha256": "f" * 64,
            "size_bytes": 80000,
        },
        headers={"X-User-ID": str(admin.id)},
    )
    assert dv_resp.status_code == 201
    new_dv_id = dv_resp.json()["id"]

    # 7. Create Experiment and TrainingRun
    exp = Experiment(
        project_id=uuid.UUID(new_proj_id),
        name="llama-sft-exp",
        description="Fine-tuning experiment",
        created_by=admin.id,
    )
    test_db.add(exp)
    await test_db.flush()

    run_resp = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp.id),
            "run_name": "run-persian-sft-01",
            "dataset_version_id": str(new_dv_id),
            "git_repo_url": "https://git.platform.internal/nlp/llama.git",
            "git_commit_hash": "a" * 40,
            "hyperparameters": {"learning_rate": 0.0002, "batch_size": 32},
        },
        headers={"X-User-ID": str(admin.id)},
    )
    assert run_resp.status_code == 201
    new_run_id = run_resp.json()["id"]

    # 8. Create Evaluation
    eval_resp = await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": new_mv_id,
            "eval_dataset_version_id": new_dv_id,
            "eval_type": "benchmark",
            "metrics": {"accuracy": 0.94},
            "thresholds": {"accuracy": 0.90},
        },
        headers={"X-User-ID": str(admin.id)},
    )
    assert eval_resp.status_code == 201
    new_eval_id = eval_resp.json()["id"]

    # Verify audit entries for each created entity
    audit_resp = await client.get(
        "/api/v1/audit",
        params={"action": "CREATE", "limit": 100},
        headers={"X-User-ID": str(admin.id)},
    )
    assert audit_resp.status_code == 200
    created_items = audit_resp.json()["items"]
    created_resources = {(i["resource_type"], i["resource_id"]) for i in created_items}

    assert ("Team", str(new_team_id)) in created_resources
    assert ("Project", str(new_proj_id)) in created_resources
    assert ("Model", str(new_model_id)) in created_resources
    assert ("ModelVersion", str(new_mv_id)) in created_resources
    assert ("Dataset", str(new_ds_id)) in created_resources
    assert ("DatasetVersion", str(new_dv_id)) in created_resources
    assert ("TrainingRun", str(new_run_id)) in created_resources
    assert ("Evaluation", str(new_eval_id)) in created_resources


# =========================================================================
# TEST-AUDIT-005: APPROVE & REJECT Audit Events
# =========================================================================
@pytest.mark.asyncio
async def test_audit_005_approval_and_rejection_audit_events(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify model approval decisions generate APPROVE or REJECT audit records."""
    admin = audit_env["admin"]
    approver = audit_env["approver"]
    engineer = audit_env["engineer"]
    mv = audit_env["model_version"]
    mv.lifecycle_state = ModelLifecycleState.EVALUATED
    await test_db.commit()
    dv = audit_env["dataset_version"]

    # 1. Run passing evaluation
    eval_resp = await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"bleu": 42.5},
            "thresholds": {"bleu": 35.0},
        },
        headers={"X-User-ID": str(engineer.id)},
    )
    assert eval_resp.status_code == 201

    # 2. Submit approval request
    appr_req = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv.id)},
        headers={"X-User-ID": str(engineer.id)},
    )
    assert appr_req.status_code == 201
    approval_id = appr_req.json()["id"]

    # 3. Decide APPROVED -> records APPROVE audit event
    decide_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "APPROVED", "notes": "Approved for production rollout"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert decide_resp.status_code == 200

    approve_audit = await client.get(
        "/api/v1/audit",
        params={"action": "APPROVE", "resource_id": str(mv.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert approve_audit.status_code == 200
    approve_data = approve_audit.json()
    assert approve_data["total"] >= 1
    assert approve_data["items"][0]["action"] == "APPROVE"
    assert approve_data["items"][0]["resource_type"] == "ModelVersion"
    assert approve_data["items"][0]["user_name"] == approver.username

    # 4. Test REJECT flow with a second model version
    model = audit_env["model"]
    mv2 = ModelVersion(
        model_id=model.id,
        version_tag="2.0.0",
        storage_uri="s3://models/llama/2.0.0/",
        weights_checksum_sha256="1" * 64,
        size_bytes=14000000,
        lifecycle_state=ModelLifecycleState.EVALUATED,
        created_by=engineer.id,
    )
    test_db.add(mv2)
    await test_db.commit()

    # Passing eval for mv2
    await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv2.id),
            "eval_dataset_version_id": str(dv.id),
            "eval_type": "quality",
            "metrics": {"bleu": 40.0},
            "thresholds": {"bleu": 35.0},
        },
        headers={"X-User-ID": str(engineer.id)},
    )
    appr2_req = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv2.id)},
        headers={"X-User-ID": str(engineer.id)},
    )
    appr2_id = appr2_req.json()["id"]

    # Decide REJECTED -> records REJECT audit event
    reject_resp = await client.post(
        f"/api/v1/approvals/{appr2_id}/decide",
        json={"decision": "REJECTED", "notes": "Safety test failed"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert reject_resp.status_code == 200

    reject_audit = await client.get(
        "/api/v1/audit",
        params={"action": "REJECT", "resource_id": str(mv2.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert reject_audit.status_code == 200
    reject_data = reject_audit.json()
    assert reject_data["total"] >= 1
    assert reject_data["items"][0]["action"] == "REJECT"
    assert reject_data["items"][0]["resource_type"] == "ModelVersion"
    assert reject_data["items"][0]["user_name"] == approver.username


# =========================================================================
# TEST-AUDIT-006: PROMOTE, DEPLOY, and PUBLISH Audit Events
# =========================================================================
@pytest.mark.asyncio
async def test_audit_006_promote_deploy_publish_events(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify PROMOTE, DEPLOY, and PUBLISH actions create immutable audit trail records."""
    admin = audit_env["admin"]
    approver = audit_env["approver"]
    mv = audit_env["model_version"]
    mv.lifecycle_state = ModelLifecycleState.APPROVED
    await test_db.commit()

    # 1. Promote model to RELEASED -> records PROMOTE event
    prom_resp = await client.post(
        f"/api/v1/model-versions/{mv.id}/promotions",
        json={"to_stage": "RELEASED", "notes": "Promoted to public release"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert prom_resp.status_code == 201

    prom_audit = await client.get(
        "/api/v1/audit",
        params={"action": "PROMOTE", "resource_id": str(mv.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert prom_audit.status_code == 200
    assert prom_audit.json()["total"] >= 1
    assert prom_audit.json()["items"][0]["action"] == "PROMOTE"

    # 2. Verify PUBLISH audit event was recorded during release promotion
    pub_audit = await client.get(
        "/api/v1/audit",
        params={"action": "PUBLISH", "resource_id": str(mv.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert pub_audit.status_code == 200
    assert pub_audit.json()["total"] >= 1
    assert pub_audit.json()["items"][0]["action"] == "PUBLISH"

    # 3. Promote model to DEPLOYED -> records DEPLOY event
    deploy_resp = await client.post(
        f"/api/v1/model-versions/{mv.id}/promotions",
        json={"to_stage": "DEPLOYED", "notes": "Deployed to production cluster"},
        headers={"X-User-ID": str(approver.id)},
    )
    assert deploy_resp.status_code == 201

    deploy_audit = await client.get(
        "/api/v1/audit",
        params={"action": "DEPLOY", "resource_id": str(mv.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert deploy_audit.status_code == 200
    assert deploy_audit.json()["total"] >= 1
    assert deploy_audit.json()["items"][0]["action"] == "DEPLOY"


# =========================================================================
# TEST-AUDIT-007: PERMISSION_CHANGE Audit Events
# =========================================================================
@pytest.mark.asyncio
async def test_audit_007_permission_change_events(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify adding and removing team members generates PERMISSION_CHANGE audit events."""
    admin = audit_env["admin"]
    team = audit_env["team"]
    viewer = audit_env["viewer"]

    # 1. Add team member -> records PERMISSION_CHANGE
    add_resp = await client.post(
        f"/api/v1/teams/{team.id}/members",
        json={"user_id": str(viewer.id), "role": "MEMBER"},
        headers={"X-User-ID": str(admin.id)},
    )
    assert add_resp.status_code == 201

    add_audit = await client.get(
        "/api/v1/audit",
        params={"action": "PERMISSION_CHANGE", "team_id": str(team.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert add_audit.status_code == 200
    assert add_audit.json()["total"] >= 1
    first_ev = add_audit.json()["items"][0]
    assert first_ev["action"] == "PERMISSION_CHANGE"
    assert first_ev["resource_type"] == "TeamMember"
    assert first_ev["details"]["operation"] == "add_member"

    # 2. Remove team member -> records PERMISSION_CHANGE
    del_resp = await client.delete(
        f"/api/v1/teams/{team.id}/members/{viewer.id}",
        headers={"X-User-ID": str(admin.id)},
    )
    assert del_resp.status_code == 204

    del_audit = await client.get(
        "/api/v1/audit",
        params={"action": "PERMISSION_CHANGE", "team_id": str(team.id)},
        headers={"X-User-ID": str(admin.id)},
    )
    assert del_audit.status_code == 200
    assert del_audit.json()["total"] >= 2
    rem_ev = next(
        e for e in del_audit.json()["items"] if e["details"].get("operation") == "remove_member"
    )
    assert rem_ev["action"] == "PERMISSION_CHANGE"


# =========================================================================
# TEST-AUDIT-008: Audit Query Filtering and Pagination
# =========================================================================
@pytest.mark.asyncio
async def test_audit_008_query_filtering_and_pagination(
    client: AsyncClient,
    test_db: AsyncSession,
    audit_env: dict[str, Any],
) -> None:
    """Verify audit log query filtering by action, resource, user, timestamps, and pagination."""
    admin = audit_env["admin"]
    auditor = audit_env["auditor"]
    engineer = audit_env["engineer"]

    base_time = datetime(2026, 9, 1, 12, 0, 0, tzinfo=UTC)

    # Insert 6 diverse audit events
    events_to_seed = [
        AuditEvent(
            event_timestamp=base_time + timedelta(hours=1),
            action=AuditAction.CREATE,
            resource_type="Model",
            resource_id="m-1",
            user_id=engineer.id,
            user_name=engineer.username,
            details={"step": 1},
        ),
        AuditEvent(
            event_timestamp=base_time + timedelta(hours=2),
            action=AuditAction.CREATE,
            resource_type="Dataset",
            resource_id="d-1",
            user_id=engineer.id,
            user_name=engineer.username,
            details={"step": 2},
        ),
        AuditEvent(
            event_timestamp=base_time + timedelta(hours=3),
            action=AuditAction.UPDATE,
            resource_type="Model",
            resource_id="m-1",
            user_id=admin.id,
            user_name=admin.username,
            details={"step": 3},
        ),
        AuditEvent(
            event_timestamp=base_time + timedelta(hours=4),
            action=AuditAction.APPROVE,
            resource_type="Approval",
            resource_id="a-1",
            user_id=admin.id,
            user_name=admin.username,
            details={"step": 4},
        ),
        AuditEvent(
            event_timestamp=base_time + timedelta(hours=5),
            action=AuditAction.PROMOTE,
            resource_type="ModelVersion",
            resource_id="mv-1",
            user_id=admin.id,
            user_name=admin.username,
            details={"step": 5},
        ),
        AuditEvent(
            event_timestamp=base_time + timedelta(hours=6),
            action=AuditAction.LOGIN,
            resource_type="User",
            resource_id=str(engineer.id),
            user_id=engineer.id,
            user_name=engineer.username,
            details={"step": 6},
        ),
    ]
    test_db.add_all(events_to_seed)
    await test_db.commit()

    # 1. Filter by action
    res_action = await client.get(
        "/api/v1/audit",
        params={"action": "CREATE"},
        headers={"X-User-ID": str(auditor.id)},
    )
    assert res_action.status_code == 200
    action_data = res_action.json()
    assert all(item["action"] == "CREATE" for item in action_data["items"])
    assert action_data["total"] == 2

    # 2. Filter by resource_type
    res_resource = await client.get(
        "/api/v1/audit",
        params={"resource_type": "Model"},
        headers={"X-User-ID": str(auditor.id)},
    )
    assert res_resource.status_code == 200
    res_data = res_resource.json()
    assert all(item["resource_type"] == "Model" for item in res_data["items"])
    assert res_data["total"] == 2

    # 3. Filter by user_id
    res_user = await client.get(
        "/api/v1/audit",
        params={"user_id": str(engineer.id)},
        headers={"X-User-ID": str(auditor.id)},
    )
    assert res_user.status_code == 200
    user_data = res_user.json()
    assert all(item["user_id"] == str(engineer.id) for item in user_data["items"])
    assert user_data["total"] == 3

    # 4. Filter by timestamp range
    start_iso = (base_time + timedelta(hours=2, minutes=30)).isoformat()
    end_iso = (base_time + timedelta(hours=5, minutes=30)).isoformat()
    res_time = await client.get(
        "/api/v1/audit",
        params={"start_time": start_iso, "end_time": end_iso},
        headers={"X-User-ID": str(auditor.id)},
    )
    assert res_time.status_code == 200
    time_data = res_time.json()
    assert time_data["total"] == 3

    # 5. Pagination (limit and offset)
    page_1 = await client.get(
        "/api/v1/audit",
        params={"limit": 2, "offset": 0},
        headers={"X-User-ID": str(auditor.id)},
    )
    assert page_1.status_code == 200
    d1 = page_1.json()
    assert len(d1["items"]) == 2
    assert d1["total"] >= 6
    assert d1["limit"] == 2
    assert d1["offset"] == 0

    page_2 = await client.get(
        "/api/v1/audit",
        params={"limit": 2, "offset": 2},
        headers={"X-User-ID": str(auditor.id)},
    )
    assert page_2.status_code == 200
    d2 = page_2.json()
    assert len(d2["items"]) == 2
    assert d2["offset"] == 2
    # Ensure page 1 and page 2 items are distinct
    p1_ids = {i["id"] for i in d1["items"]}
    p2_ids = {i["id"] for i in d2["items"]}
    assert p1_ids.isdisjoint(p2_ids)

    # 6. Fetch specific audit event by ID
    target_id = events_to_seed[0].id
    single_res = await client.get(
        f"/api/v1/audit/{target_id}",
        headers={"X-User-ID": str(auditor.id)},
    )
    assert single_res.status_code == 200
    single_data = single_res.json()
    assert single_data["id"] == target_id
    assert single_data["action"] == "CREATE"
    assert single_data["resource_type"] == "Model"
    assert single_data["details"]["step"] == 1

    # 7. Fetch non-existent ID -> 404 Not Found
    non_existent = await client.get(
        "/api/v1/audit/999999",
        headers={"X-User-ID": str(auditor.id)},
    )
    assert non_existent.status_code == 404
    assert non_existent.json()["type"] == "https://errors.platform.internal/RESOURCE_NOT_FOUND"
