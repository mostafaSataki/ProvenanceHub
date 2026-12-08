"""Comprehensive test suite for Role-Based Access Control (RBAC) and Team Isolation.

Covers TEST-RBAC-001 through TEST-RBAC-008 per REQUIREMENTS.md (FR-009) and implementation plan:
- TEST-RBAC-001: Team Isolation (cross-team access denied on models, datasets, runs)
- TEST-RBAC-002: Project & Team Isolation (listing and retrieval isolation)
- TEST-RBAC-003: Admin Superuser Bypass (universal access across teams and projects)
- TEST-RBAC-004: Auditor Read-Only Privilege (cross-team read permitted, all writes rejected)
- TEST-RBAC-005: Viewer Read-Only Privilege (read allowed within team, all writes rejected)
- TEST-RBAC-006: Approver Role Privilege (only approver/admin can decide approvals)
- TEST-RBAC-007: Operator Role Privilege (can promote approved models, cannot create/decide)
- TEST-RBAC-008: Team & Project Management Lifecycle & Instant Access Revocation
"""

import uuid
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
    DatasetLifecycleState,
    EvaluationStatus,
    ModelLifecycleState,
    RunStatus,
    UserRole,
)
from services.platform_api.src.models.evaluation import Evaluation
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User


@pytest_asyncio.fixture
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """In-memory SQLite database with foreign key constraints enabled."""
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
async def rbac_seed_data(test_db: AsyncSession) -> dict[str, Any]:
    """Seed comprehensive hierarchy with two teams, multiple users with distinct roles,

    projects, datasets, models, versions, evaluations, and runs.
    """
    # 1. Teams
    team_alpha = Team(id=uuid.uuid4(), name="Team Alpha", description="NLP Division")
    team_beta = Team(id=uuid.uuid4(), name="Team Beta", description="Computer Vision Division")
    test_db.add_all([team_alpha, team_beta])
    await test_db.flush()

    # 2. Users with each role
    admin_user = User(
        username="admin_sys",
        email="admin@platform.internal",
        full_name="Platform Admin",
        role=UserRole.ADMIN,
    )
    platform_eng = User(
        username="plat_eng",
        email="plateng@platform.internal",
        full_name="Platform Engineer",
        role=UserRole.PLATFORM_ENGINEER,
    )
    mle_alpha = User(
        username="mle_alpha",
        email="mle_alpha@platform.internal",
        full_name="ML Engineer Alpha",
        role=UserRole.ML_ENGINEER,
    )
    mle_beta = User(
        username="mle_beta",
        email="mle_beta@platform.internal",
        full_name="ML Engineer Beta",
        role=UserRole.ML_ENGINEER,
    )
    data_eng_alpha = User(
        username="data_eng_alpha",
        email="dataeng@platform.internal",
        full_name="Data Engineer Alpha",
        role=UserRole.DATA_ENGINEER,
    )
    approver_user = User(
        username="approver_user",
        email="approver@platform.internal",
        full_name="Model Approver",
        role=UserRole.APPROVER,
    )
    operator_user = User(
        username="operator_user",
        email="operator@platform.internal",
        full_name="Model Operator",
        role=UserRole.OPERATOR,
    )
    auditor_user = User(
        username="auditor_user",
        email="auditor@platform.internal",
        full_name="Compliance Auditor",
        role=UserRole.AUDITOR,
    )
    viewer_alpha = User(
        username="viewer_alpha",
        email="viewer@platform.internal",
        full_name="Viewer Alpha",
        role=UserRole.VIEWER,
    )
    test_db.add_all(
        [
            admin_user,
            platform_eng,
            mle_alpha,
            mle_beta,
            data_eng_alpha,
            approver_user,
            operator_user,
            auditor_user,
            viewer_alpha,
        ]
    )
    await test_db.flush()

    # 3. Team Memberships
    # Team Alpha members
    members_alpha = [
        TeamMember(team_id=team_alpha.id, user_id=platform_eng.id, role="OWNER"),
        TeamMember(team_id=team_alpha.id, user_id=mle_alpha.id, role="MEMBER"),
        TeamMember(team_id=team_alpha.id, user_id=data_eng_alpha.id, role="MEMBER"),
        TeamMember(team_id=team_alpha.id, user_id=approver_user.id, role="MEMBER"),
        TeamMember(team_id=team_alpha.id, user_id=operator_user.id, role="MEMBER"),
        TeamMember(team_id=team_alpha.id, user_id=viewer_alpha.id, role="MEMBER"),
    ]
    # Team Beta members
    members_beta = [
        TeamMember(team_id=team_beta.id, user_id=mle_beta.id, role="OWNER"),
    ]
    test_db.add_all(members_alpha + members_beta)
    await test_db.flush()

    # 4. Projects
    project_alpha = Project(
        team_id=team_alpha.id,
        name="project-alpha",
        description="Project Alpha Assets",
        created_by=mle_alpha.id,
    )
    project_beta = Project(
        team_id=team_beta.id,
        name="project-beta",
        description="Project Beta Assets",
        created_by=mle_beta.id,
    )
    test_db.add_all([project_alpha, project_beta])
    await test_db.flush()

    # 5. Datasets & Versions
    dataset_alpha = Dataset(
        project_id=project_alpha.id,
        name="dataset-alpha",
        format="parquet",
        created_by=mle_alpha.id,
    )
    dataset_beta = Dataset(
        project_id=project_beta.id,
        name="dataset-beta",
        format="jsonl",
        created_by=mle_beta.id,
    )
    test_db.add_all([dataset_alpha, dataset_beta])
    await test_db.flush()

    ds_ver_alpha = DatasetVersion(
        dataset_id=dataset_alpha.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/alpha/v1.0.0.parquet",
        checksum_sha256="1" * 64,
        size_bytes=10000,
        lifecycle_state=DatasetLifecycleState.APPROVED,
        created_by=mle_alpha.id,
    )
    ds_ver_beta = DatasetVersion(
        dataset_id=dataset_beta.id,
        version_tag="v1.0.0",
        storage_uri="s3://datasets/beta/v1.0.0.jsonl",
        checksum_sha256="2" * 64,
        size_bytes=20000,
        lifecycle_state=DatasetLifecycleState.APPROVED,
        created_by=mle_beta.id,
    )
    test_db.add_all([ds_ver_alpha, ds_ver_beta])
    await test_db.flush()

    # 6. Models & Versions
    model_alpha = Model(
        project_id=project_alpha.id,
        name="model-alpha",
        framework="PyTorch",
        architecture="Transformer",
        owner_id=mle_alpha.id,
    )
    model_beta = Model(
        project_id=project_beta.id,
        name="model-beta",
        framework="TensorFlow",
        architecture="ResNet",
        owner_id=mle_beta.id,
    )
    test_db.add_all([model_alpha, model_beta])
    await test_db.flush()

    mv_alpha = ModelVersion(
        model_id=model_alpha.id,
        version_tag="v1.0.0",
        storage_uri="s3://models/alpha/v1.0.0.pt",
        weights_checksum_sha256="3" * 64,
        size_bytes=500000,
        lifecycle_state=ModelLifecycleState.EVALUATED,
        created_by=mle_alpha.id,
    )
    mv_beta = ModelVersion(
        model_id=model_beta.id,
        version_tag="v1.0.0",
        storage_uri="s3://models/beta/v1.0.0.bin",
        weights_checksum_sha256="4" * 64,
        size_bytes=600000,
        lifecycle_state=ModelLifecycleState.TRAINED,
        created_by=mle_beta.id,
    )
    test_db.add_all([mv_alpha, mv_beta])
    await test_db.flush()

    # 7. Quality Gate Evaluation (Passed) for mv_alpha
    eval_alpha = Evaluation(
        model_version_id=mv_alpha.id,
        eval_dataset_version_id=ds_ver_alpha.id,
        eval_type="benchmark",
        metrics={"accuracy": 0.95, "loss": 0.1},
        thresholds={"accuracy": 0.90, "loss": 0.2},
        status=EvaluationStatus.PASSED,
        evaluator_id=mle_alpha.id,
    )
    test_db.add(eval_alpha)
    await test_db.flush()

    # 8. Experiments & Runs
    exp_alpha = Experiment(
        project_id=project_alpha.id,
        name="exp-alpha",
        description="Experiment Alpha",
        created_by=mle_alpha.id,
    )
    exp_beta = Experiment(
        project_id=project_beta.id,
        name="exp-beta",
        description="Experiment Beta",
        created_by=mle_beta.id,
    )
    test_db.add_all([exp_alpha, exp_beta])
    await test_db.flush()

    run_alpha = TrainingRun(
        experiment_id=exp_alpha.id,
        run_name="run-alpha-1",
        mlflow_run_id="mlflow-alpha-001",
        git_repo_url="https://git.platform.internal/team-alpha/nlp.git",
        git_commit_hash="a" * 40,
        status=RunStatus.COMPLETED,
        created_by=mle_alpha.id,
    )
    run_beta = TrainingRun(
        experiment_id=exp_beta.id,
        run_name="run-beta-1",
        mlflow_run_id="mlflow-beta-001",
        git_repo_url="https://git.platform.internal/team-beta/vision.git",
        git_commit_hash="b" * 40,
        status=RunStatus.COMPLETED,
        created_by=mle_beta.id,
    )
    test_db.add_all([run_alpha, run_beta])
    await test_db.commit()

    return {
        "team_alpha": team_alpha,
        "team_beta": team_beta,
        "admin_user": admin_user,
        "platform_eng": platform_eng,
        "mle_alpha": mle_alpha,
        "mle_beta": mle_beta,
        "data_eng_alpha": data_eng_alpha,
        "approver_user": approver_user,
        "operator_user": operator_user,
        "auditor_user": auditor_user,
        "viewer_alpha": viewer_alpha,
        "project_alpha": project_alpha,
        "project_beta": project_beta,
        "dataset_alpha": dataset_alpha,
        "dataset_beta": dataset_beta,
        "ds_ver_alpha": ds_ver_alpha,
        "ds_ver_beta": ds_ver_beta,
        "model_alpha": model_alpha,
        "model_beta": model_beta,
        "mv_alpha": mv_alpha,
        "mv_beta": mv_beta,
        "eval_alpha": eval_alpha,
        "exp_alpha": exp_alpha,
        "exp_beta": exp_beta,
        "run_alpha": run_alpha,
        "run_beta": run_beta,
    }


# =========================================================================
# TEST-RBAC-001: Team Isolation (Cross-team access denied)
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_001_team_isolation_cross_team_access_denied(
    client: AsyncClient, rbac_seed_data: dict[str, Any]
):
    """User in Team A cannot create, read, or mutate assets in Team B (403 Forbidden)."""
    mle_alpha = rbac_seed_data["mle_alpha"]
    project_beta = rbac_seed_data["project_beta"]
    model_beta = rbac_seed_data["model_beta"]
    dataset_beta = rbac_seed_data["dataset_beta"]
    exp_beta = rbac_seed_data["exp_beta"]
    run_beta = rbac_seed_data["run_beta"]

    headers = {"X-User-ID": str(mle_alpha.id)}

    # 1. Attempt to create model in Team B's project
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(project_beta.id),
            "name": "intruder-model",
            "framework": "PyTorch",
            "architecture": "Transformer",
        },
        headers=headers,
    )
    assert res.status_code == 403
    assert res.json()["status"] == 403

    # 2. Attempt to create dataset in Team B's project
    res = await client.post(
        "/api/v1/datasets",
        json={"project_id": str(project_beta.id), "name": "intruder-dataset", "format": "json"},
        headers=headers,
    )
    assert res.status_code == 403

    # 3. Attempt to create training run in Team B's experiment
    res = await client.post(
        "/api/v1/runs",
        json={
            "experiment_id": str(exp_beta.id),
            "run_name": "intruder-run",
            "mlflow_run_id": "mlflow-intruder-01",
            "git_repo_url": "https://git.platform.internal/intruder.git",
            "git_commit_hash": "c" * 40,
        },
        headers=headers,
    )
    assert res.status_code == 403

    # 4. Attempt to read Team B's model directly
    res = await client.get(f"/api/v1/models/{model_beta.id}", headers=headers)
    assert res.status_code == 403

    # 5. Attempt to read Team B's dataset directly
    res = await client.get(f"/api/v1/datasets/{dataset_beta.id}", headers=headers)
    assert res.status_code == 403

    # 6. Attempt to read Team B's training run directly
    res = await client.get(f"/api/v1/runs/{run_beta.id}", headers=headers)
    assert res.status_code == 403


# =========================================================================
# TEST-RBAC-002: Project & Team Isolation in Catalog and Listing
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_002_project_and_team_isolation_listing(
    client: AsyncClient, rbac_seed_data: dict[str, Any]
):
    """Team members only see their own teams and projects in listings and lookups."""
    mle_alpha = rbac_seed_data["mle_alpha"]
    team_alpha = rbac_seed_data["team_alpha"]
    team_beta = rbac_seed_data["team_beta"]
    project_alpha = rbac_seed_data["project_alpha"]
    project_beta = rbac_seed_data["project_beta"]

    headers = {"X-User-ID": str(mle_alpha.id)}

    # 1. Listing teams only returns Team Alpha
    res = await client.get("/api/v1/teams", headers=headers)
    assert res.status_code == 200
    teams = res.json()["items"]
    team_ids = [t["id"] for t in teams]
    assert str(team_alpha.id) in team_ids
    assert str(team_beta.id) not in team_ids

    # 2. Direct retrieval of Team Beta returns 403
    res = await client.get(f"/api/v1/teams/{team_beta.id}", headers=headers)
    assert res.status_code == 403

    # 3. Listing projects only returns Project Alpha
    res = await client.get("/api/v1/projects", headers=headers)
    assert res.status_code == 200
    projects = res.json()["items"]
    proj_ids = [p["id"] for p in projects]
    assert str(project_alpha.id) in proj_ids
    assert str(project_beta.id) not in proj_ids

    # 4. Direct retrieval of Project Beta returns 403
    res = await client.get(f"/api/v1/projects/{project_beta.id}", headers=headers)
    assert res.status_code == 403

    # 5. Querying projects filtered by Team Beta returns 403
    res = await client.get(f"/api/v1/projects?team_id={team_beta.id}", headers=headers)
    assert res.status_code == 403


# =========================================================================
# TEST-RBAC-003: Admin Superuser Bypass
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_003_admin_superuser_bypass(client: AsyncClient, rbac_seed_data: dict[str, Any]):
    """Admin role has universal access across all teams and projects."""
    admin_user = rbac_seed_data["admin_user"]
    team_alpha = rbac_seed_data["team_alpha"]
    team_beta = rbac_seed_data["team_beta"]
    project_alpha = rbac_seed_data["project_alpha"]
    project_beta = rbac_seed_data["project_beta"]
    model_beta = rbac_seed_data["model_beta"]
    dataset_beta = rbac_seed_data["dataset_beta"]

    headers = {"X-User-ID": str(admin_user.id)}

    # 1. Admin can list all teams
    res = await client.get("/api/v1/teams", headers=headers)
    assert res.status_code == 200
    team_ids = [t["id"] for t in res.json()["items"]]
    assert str(team_alpha.id) in team_ids
    assert str(team_beta.id) in team_ids

    # 2. Admin can get any team by ID
    res = await client.get(f"/api/v1/teams/{team_alpha.id}", headers=headers)
    assert res.status_code == 200
    res = await client.get(f"/api/v1/teams/{team_beta.id}", headers=headers)
    assert res.status_code == 200

    # 3. Admin can list all projects
    res = await client.get("/api/v1/projects", headers=headers)
    assert res.status_code == 200
    proj_ids = [p["id"] for p in res.json()["items"]]
    assert str(project_alpha.id) in proj_ids
    assert str(project_beta.id) in proj_ids

    # 4. Admin can get any project by ID
    res = await client.get(f"/api/v1/projects/{project_beta.id}", headers=headers)
    assert res.status_code == 200

    # 5. Admin can create model in Team Beta without being an explicit member
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(project_beta.id),
            "name": "admin-model-in-beta",
            "framework": "PyTorch",
            "architecture": "Transformer",
        },
        headers=headers,
    )
    assert res.status_code == 201

    # 6. Admin can create dataset in Team Beta without being an explicit member
    res = await client.post(
        "/api/v1/datasets",
        json={"project_id": str(project_beta.id), "name": "admin-dataset-in-beta", "format": "csv"},
        headers=headers,
    )
    assert res.status_code == 201

    # 7. Admin can read any model and dataset
    res = await client.get(f"/api/v1/models/{model_beta.id}", headers=headers)
    assert res.status_code == 200
    res = await client.get(f"/api/v1/datasets/{dataset_beta.id}", headers=headers)
    assert res.status_code == 200


# =========================================================================
# TEST-RBAC-004: Auditor Read-Only Privilege
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_004_auditor_read_only_privilege(
    client: AsyncClient, rbac_seed_data: dict[str, Any]
):
    """Auditor role can read across teams, but all write/creation operations are forbidden."""
    auditor_user = rbac_seed_data["auditor_user"]
    team_alpha = rbac_seed_data["team_alpha"]
    team_beta = rbac_seed_data["team_beta"]
    project_alpha = rbac_seed_data["project_alpha"]
    project_beta = rbac_seed_data["project_beta"]
    model_alpha = rbac_seed_data["model_alpha"]
    dataset_beta = rbac_seed_data["dataset_beta"]

    headers = {"X-User-ID": str(auditor_user.id)}

    # 1. Auditor can read teams across the organization
    res = await client.get("/api/v1/teams", headers=headers)
    assert res.status_code == 200
    assert len(res.json()["items"]) >= 2

    res = await client.get(f"/api/v1/teams/{team_alpha.id}", headers=headers)
    assert res.status_code == 200
    res = await client.get(f"/api/v1/teams/{team_beta.id}", headers=headers)
    assert res.status_code == 200

    # 2. Auditor can read projects across the organization
    res = await client.get("/api/v1/projects", headers=headers)
    assert res.status_code == 200
    assert len(res.json()["items"]) >= 2

    res = await client.get(f"/api/v1/projects/{project_alpha.id}", headers=headers)
    assert res.status_code == 200
    res = await client.get(f"/api/v1/projects/{project_beta.id}", headers=headers)
    assert res.status_code == 200

    # 3. Auditor can read models and datasets across teams
    res = await client.get(f"/api/v1/models/{model_alpha.id}", headers=headers)
    assert res.status_code == 200
    res = await client.get(f"/api/v1/datasets/{dataset_beta.id}", headers=headers)
    assert res.status_code == 200

    # 4. Auditor CANNOT create team (403 Forbidden)
    res = await client.post(
        "/api/v1/teams",
        json={"name": "auditor-team"},
        headers=headers,
    )
    assert res.status_code == 403

    # 5. Auditor CANNOT create project (403 Forbidden)
    res = await client.post(
        "/api/v1/projects",
        json={"team_id": str(team_alpha.id), "name": "auditor-proj"},
        headers=headers,
    )
    assert res.status_code == 403

    # 6. Auditor CANNOT create model (403 Forbidden)
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(project_alpha.id),
            "name": "auditor-model",
            "framework": "PyTorch",
            "architecture": "Transformer",
        },
        headers=headers,
    )
    assert res.status_code == 403

    # 7. Auditor CANNOT create dataset (403 Forbidden)
    res = await client.post(
        "/api/v1/datasets",
        json={"project_id": str(project_alpha.id), "name": "auditor-dataset", "format": "json"},
        headers=headers,
    )
    assert res.status_code == 403


# =========================================================================
# TEST-RBAC-005: Viewer Read-Only Privilege
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_005_viewer_read_only_privilege(
    client: AsyncClient, rbac_seed_data: dict[str, Any]
):
    """Viewer role can read assets within their team, but cannot create or mutate assets."""
    viewer_alpha = rbac_seed_data["viewer_alpha"]
    team_alpha = rbac_seed_data["team_alpha"]
    project_alpha = rbac_seed_data["project_alpha"]
    model_alpha = rbac_seed_data["model_alpha"]
    mv_alpha = rbac_seed_data["mv_alpha"]
    dataset_alpha = rbac_seed_data["dataset_alpha"]
    ds_ver_alpha = rbac_seed_data["ds_ver_alpha"]

    headers = {"X-User-ID": str(viewer_alpha.id)}

    # 1. Viewer can read team assets
    res = await client.get(f"/api/v1/projects/{project_alpha.id}", headers=headers)
    assert res.status_code == 200

    res = await client.get(f"/api/v1/models/{model_alpha.id}", headers=headers)
    assert res.status_code == 200

    res = await client.get(f"/api/v1/datasets/{dataset_alpha.id}", headers=headers)
    assert res.status_code == 200

    # 2. Viewer CANNOT create model in their project (403 Forbidden)
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(project_alpha.id),
            "name": "viewer-model",
            "framework": "PyTorch",
            "architecture": "Transformer",
        },
        headers=headers,
    )
    assert res.status_code == 403

    # 3. Viewer CANNOT create dataset in their project (403 Forbidden)
    res = await client.post(
        "/api/v1/datasets",
        json={"project_id": str(project_alpha.id), "name": "viewer-dataset", "format": "csv"},
        headers=headers,
    )
    assert res.status_code == 403

    # 4. Viewer CANNOT create project in their team (403 Forbidden)
    res = await client.post(
        "/api/v1/projects",
        json={"team_id": str(team_alpha.id), "name": "viewer-proj"},
        headers=headers,
    )
    assert res.status_code == 403

    # 5. Viewer CANNOT create evaluation (403 Forbidden)
    res = await client.post(
        "/api/v1/evaluations",
        json={
            "model_version_id": str(mv_alpha.id),
            "eval_dataset_version_id": str(ds_ver_alpha.id),
            "eval_type": "viewer-eval",
            "metrics": {"acc": 0.9},
        },
        headers=headers,
    )
    assert res.status_code == 403


# =========================================================================
# TEST-RBAC-006: Approver Role Privilege
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_006_approver_privilege(client: AsyncClient, rbac_seed_data: dict[str, Any]):
    """Only APPROVER and ADMIN roles can decide model approvals."""
    mle_alpha = rbac_seed_data["mle_alpha"]
    viewer_alpha = rbac_seed_data["viewer_alpha"]
    approver_user = rbac_seed_data["approver_user"]
    mv_alpha = rbac_seed_data["mv_alpha"]

    # 1. ML Engineer requests approval (permitted)
    req_res = await client.post(
        "/api/v1/approvals",
        json={"model_version_id": str(mv_alpha.id), "notes": "Ready for production review"},
        headers={"X-User-ID": str(mle_alpha.id)},
    )
    assert req_res.status_code == 201
    approval_id = req_res.json()["id"]

    # 2. ML Engineer attempts to decide approval (403 Forbidden)
    decide_payload = {"decision": "APPROVED", "notes": "Self-approval attempt"}
    res = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json=decide_payload,
        headers={"X-User-ID": str(mle_alpha.id)},
    )
    assert res.status_code == 403

    # 3. Viewer attempts to decide approval (403 Forbidden)
    res = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json=decide_payload,
        headers={"X-User-ID": str(viewer_alpha.id)},
    )
    assert res.status_code == 403

    # 4. Approver successfully decides approval (200 OK)
    res = await client.post(
        f"/api/v1/approvals/{approval_id}/decide",
        json={"decision": "APPROVED", "notes": "Approved for release"},
        headers={"X-User-ID": str(approver_user.id)},
    )
    assert res.status_code == 200
    assert res.json()["decision"] == "APPROVED"


# =========================================================================
# TEST-RBAC-007: Operator Role Privilege
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_007_operator_privilege(
    client: AsyncClient, rbac_seed_data: dict[str, Any], test_db: AsyncSession
):
    """Operator can promote approved models to RELEASED, but cannot create or approve models."""
    operator_user = rbac_seed_data["operator_user"]
    project_alpha = rbac_seed_data["project_alpha"]
    mv_alpha = rbac_seed_data["mv_alpha"]

    headers = {"X-User-ID": str(operator_user.id)}

    # 1. Operator cannot create a model (403 Forbidden)
    res = await client.post(
        "/api/v1/models",
        json={
            "project_id": str(project_alpha.id),
            "name": "operator-model",
            "framework": "PyTorch",
            "architecture": "Transformer",
        },
        headers=headers,
    )
    assert res.status_code == 403

    # 2. Operator cannot decide approvals (403 Forbidden)
    fake_approval_id = uuid.uuid4()
    res = await client.post(
        f"/api/v1/approvals/{fake_approval_id}/decide",
        json={"decision": "APPROVED", "notes": "Operator approval"},
        headers=headers,
    )
    assert res.status_code == 403

    # 3. Set mv_alpha to APPROVED state so it is eligible for promotion
    mv_alpha.lifecycle_state = ModelLifecycleState.APPROVED
    await test_db.commit()

    # 4. Operator CAN promote the approved model version to RELEASED
    res = await client.post(
        f"/api/v1/model-versions/{mv_alpha.id}/promotions",
        json={
            "to_stage": "RELEASED",
            "notes": "Deployment candidate verified",
        },
        headers=headers,
    )
    assert res.status_code == 201
    assert res.json()["to_stage"] == "RELEASED"


# =========================================================================
# TEST-RBAC-008: Team & Project Lifecycle and Instant Access Revocation
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_008_team_and_project_lifecycle_and_revocation(
    client: AsyncClient, rbac_seed_data: dict[str, Any], test_db: AsyncSession
):
    """Verifies team creation, project addition, membership grant, and instant access revocation."""
    platform_eng = rbac_seed_data["platform_eng"]
    mle_alpha = rbac_seed_data["mle_alpha"]

    # 1. Regular ML Engineer cannot create team (403 Forbidden)
    res = await client.post(
        "/api/v1/teams",
        json={"name": "unauthorized-team", "description": "Should fail"},
        headers={"X-User-ID": str(mle_alpha.id)},
    )
    assert res.status_code == 403

    # 2. Platform Engineer creates a new Team
    res = await client.post(
        "/api/v1/teams",
        json={"name": "Platform Infrastructure", "description": "Core infra team"},
        headers={"X-User-ID": str(platform_eng.id)},
    )
    assert res.status_code == 201
    new_team = res.json()
    new_team_id = new_team["id"]

    # 3. Platform Engineer creates a Project under the new Team
    res = await client.post(
        "/api/v1/projects",
        json={
            "team_id": new_team_id,
            "name": "infra-tooling",
            "description": "Internal developer tooling",
        },
        headers={"X-User-ID": str(platform_eng.id)},
    )
    assert res.status_code == 201
    new_project_id = res.json()["id"]

    # 4. Create a fresh test user
    fresh_user = User(
        username="temp_developer",
        email="tempdev@platform.internal",
        full_name="Temporary Developer",
        role=UserRole.ML_ENGINEER,
    )
    test_db.add(fresh_user)
    await test_db.commit()

    fresh_headers = {"X-User-ID": str(fresh_user.id)}

    # Fresh user currently has no access to the new project (403 Forbidden)
    res = await client.get(f"/api/v1/projects/{new_project_id}", headers=fresh_headers)
    assert res.status_code == 403

    # 5. Team OWNER (Platform Engineer) adds fresh_user to the team
    res = await client.post(
        f"/api/v1/teams/{new_team_id}/members",
        json={"user_id": str(fresh_user.id), "role": "MEMBER"},
        headers={"X-User-ID": str(platform_eng.id)},
    )
    assert res.status_code == 201

    # 6. Fresh user immediately has access to the project
    res = await client.get(f"/api/v1/projects/{new_project_id}", headers=fresh_headers)
    assert res.status_code == 200
    assert res.json()["name"] == "infra-tooling"

    # 7. Team OWNER removes fresh_user from the team
    res = await client.delete(
        f"/api/v1/teams/{new_team_id}/members/{fresh_user.id}",
        headers={"X-User-ID": str(platform_eng.id)},
    )
    assert res.status_code == 204

    # 8. Instant Access Revocation: Access is immediately denied (403 Forbidden)
    res = await client.get(f"/api/v1/projects/{new_project_id}", headers=fresh_headers)
    assert res.status_code == 403


# =========================================================================
# TEST-RBAC-009: Team Update and Safe Deletion
# =========================================================================


@pytest.mark.asyncio
async def test_rbac_009_team_update_and_deletion(
    client: AsyncClient, rbac_seed_data: dict[str, Any]
):
    """Team OWNER or Admin can update team, and delete team only when no active projects exist."""
    admin = rbac_seed_data["admin_user"]
    mle_alpha = rbac_seed_data["mle_alpha"]

    admin_headers = {"X-User-ID": str(admin.id)}
    mle_headers = {"X-User-ID": str(mle_alpha.id)}

    # 1. Create a test team
    res = await client.post(
        "/api/v1/teams",
        json={"name": "Disposable Lab", "description": "Temporary team for deletion test"},
        headers=admin_headers,
    )
    assert res.status_code == 201
    team_id = res.json()["id"]

    # 2. Update team name and description
    res = await client.patch(
        f"/api/v1/teams/{team_id}",
        json={"name": "Renamed Lab", "description": "Updated description"},
        headers=admin_headers,
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Renamed Lab"
    assert res.json()["description"] == "Updated description"

    # 3. Non-owner / unauthorized user cannot update
    res = await client.patch(
        f"/api/v1/teams/{team_id}",
        json={"name": "Hacked Name"},
        headers=mle_headers,
    )
    assert res.status_code == 403

    # 4. Delete team without projects -> 204 No Content
    res = await client.delete(f"/api/v1/teams/{team_id}", headers=admin_headers)
    assert res.status_code == 204

    # 5. Confirm team is deleted -> 404
    res = await client.get(f"/api/v1/teams/{team_id}", headers=admin_headers)
    assert res.status_code == 404

    # 6. Create team with active project to verify safety check
    res = await client.post(
        "/api/v1/teams",
        json={"name": "Protected Lab", "description": "Team with projects"},
        headers=admin_headers,
    )
    assert res.status_code == 201
    protected_team_id = res.json()["id"]

    res = await client.post(
        "/api/v1/projects",
        json={"team_id": protected_team_id, "name": "active-core-proj"},
        headers=admin_headers,
    )
    assert res.status_code == 201

    # 7. Attempt to delete team with active project -> 400 Bad Request
    res = await client.delete(f"/api/v1/teams/{protected_team_id}", headers=admin_headers)
    assert res.status_code == 400
    assert "active project" in res.json()["detail"].lower()

