"""Unit and API tests for declarative governance policy evaluation."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.approval import Approval
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    ApprovalDecision,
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
from services.platform_api.src.services.auth_service import AuthService


@pytest_asyncio.fixture
async def policy_env() -> AsyncGenerator[dict[str, object], None]:
    """Seed compliant and non-compliant model versions for policy evaluation."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        team = Team(name="Policy Team")
        user = User(
            username="policy_eng",
            email="policy_eng@provenancehub.local",
            full_name="Policy Engineer",
            role=UserRole.ML_ENGINEER,
        )
        outsider = User(
            username="policy_outsider",
            email="outsider@provenancehub.local",
            full_name="Outsider",
            role=UserRole.ML_ENGINEER,
        )
        approver = User(
            username="policy_approver",
            email="approver@provenancehub.local",
            full_name="Approver",
            role=UserRole.APPROVER,
        )
        session.add_all([team, user, outsider, approver])
        await session.flush()

        session.add(TeamMember(team_id=team.id, user_id=user.id, role="OWNER"))
        project = Project(team_id=team.id, name="policy-proj", created_by=user.id)
        session.add(project)
        await session.flush()

        exp = Experiment(project_id=project.id, name="policy-exp", created_by=user.id)
        ds = Dataset(project_id=project.id, name="policy-ds", format="parquet", created_by=user.id)
        session.add_all([exp, ds])
        await session.flush()

        dv = DatasetVersion(
            dataset_id=ds.id,
            version_tag="1.0.0",
            storage_uri="s3://datasets/policy/v1",
            checksum_sha256="d" * 64,
            size_bytes=512,
            lakefs_commit_id="c" * 40,
            lifecycle_state=DatasetLifecycleState.VALIDATED,
            created_by=user.id,
        )
        session.add(dv)
        await session.flush()

        model = Model(
            project_id=project.id,
            name="governed-llm",
            framework="PyTorch",
            architecture="Llama",
            model_card="# Governed LLM\n\n## Intended Use\nEnterprise RAG.\n\n## Limitations\nInternal only.\n",
            owner_id=user.id,
        )
        session.add(model)
        await session.flush()

        base_mv = ModelVersion(
            model_id=model.id,
            version_tag="1.0.0",
            storage_uri="s3://models/gov/v1",
            weights_checksum_sha256="a" * 64,
            lifecycle_state=ModelLifecycleState.RELEASED,
            created_by=user.id,
        )
        session.add(base_mv)
        await session.flush()

        tr = TrainingRun(
            experiment_id=exp.id,
            run_name="gov-run",
            git_repo_url="https://git.internal/gov.git",
            git_commit_hash="e" * 40,
            dataset_version_id=dv.id,
            base_model_version_id=base_mv.id,
            training_config={"epochs": 2},
            status=RunStatus.COMPLETED,
            created_by=user.id,
        )
        session.add(tr)
        await session.flush()

        compliant_mv = ModelVersion(
            model_id=model.id,
            version_tag="1.1.0",
            training_run_id=tr.id,
            base_model_version_id=base_mv.id,
            quantization="FP8",
            storage_uri="s3://models/gov/v1.1",
            weights_checksum_sha256="f" * 64,
            lifecycle_state=ModelLifecycleState.APPROVED,
            created_by=user.id,
        )
        non_compliant_mv = ModelVersion(
            model_id=model.id,
            version_tag="1.2.0",
            storage_uri="s3://models/gov/v1.2",
            weights_checksum_sha256=None,
            lifecycle_state=ModelLifecycleState.REJECTED,
            created_by=user.id,
        )
        session.add_all([compliant_mv, non_compliant_mv])
        await session.flush()

        ev_acc = Evaluation(
            model_version_id=compliant_mv.id,
            eval_dataset_version_id=dv.id,
            eval_type="accuracy",
            metrics={"f1": 0.91},
            thresholds={"f1": 0.85},
            status=EvaluationStatus.PASSED,
            evaluator_id=user.id,
        )
        ev_sec = Evaluation(
            model_version_id=compliant_mv.id,
            eval_dataset_version_id=dv.id,
            eval_type="safety",
            metrics={"toxicity": 0.01},
            thresholds={"toxicity": 0.05},
            status=EvaluationStatus.PASSED,
            evaluator_id=user.id,
        )
        app_ok = Approval(
            model_version_id=compliant_mv.id,
            requested_by=user.id,
            decision=ApprovalDecision.APPROVED,
            approver_id=approver.id,
            decided_at=datetime.now(UTC),
        )
        session.add_all([ev_acc, ev_sec, app_ok])
        await session.commit()

        auth = AuthService(session)
        yield {
            "session": session,
            "compliant_id": compliant_mv.id,
            "non_compliant_id": non_compliant_mv.id,
            "user_token": auth.create_token_for_user(user),
            "outsider_token": auth.create_token_for_user(outsider),
        }

    await engine.dispose()


@pytest.mark.asyncio
async def test_policy_evaluation_api_pass_fail_and_rbac(
    policy_env: dict[str, object],
) -> None:
    """Verify /policies/default, /policies/evaluate/{id}, custom rules, and RBAC."""
    session = policy_env["session"]
    compliant_id = policy_env["compliant_id"]
    non_compliant_id = policy_env["non_compliant_id"]
    user_token = policy_env["user_token"]
    outsider_token = policy_env["outsider_token"]

    assert isinstance(session, AsyncSession)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            headers = {"Authorization": f"Bearer {user_token}"}
            outsider_headers = {"Authorization": f"Bearer {outsider_token}"}

            # 1. Default policy endpoint
            def_resp = await client.get("/api/v1/policies/default", headers=headers)
            assert def_resp.status_code == 200
            assert def_resp.json()["policy_name"] == "enterprise-default"

            # 2. Strict custom policy passes on compliant_mv
            strict_policy = {
                "policy_name": "prod-release-gate",
                "require_checksum": True,
                "require_approval": True,
                "require_reproducibility": True,
                "min_passed_evaluations": 2,
                "required_eval_types": ["accuracy", "safety"],
                "required_model_card_sections": ["Intended Use", "Limitations"],
                "allowed_quantizations": ["none", "FP8"],
            }
            pass_resp = await client.post(
                f"/api/v1/policies/evaluate/{compliant_id}",
                json=strict_policy,
                headers=headers,
            )
            assert pass_resp.status_code == 200
            pass_data = pass_resp.json()
            assert pass_data["passed"] is True
            assert pass_data["score"] == 1.0
            assert pass_data["failed_rules"] == 0

            # 3. Missing Model Card section causes policy failure
            missing_sec_policy = {
                **strict_policy,
                "required_model_card_sections": ["Intended Use", "Training Carbon Footprint"],
            }
            sec_fail = await client.post(
                f"/api/v1/policies/evaluate/{compliant_id}",
                json=missing_sec_policy,
                headers=headers,
            )
            assert sec_fail.status_code == 200
            sec_data = sec_fail.json()
            assert sec_data["passed"] is False
            failed_ids = {r["rule_id"] for r in sec_data["results"] if not r["passed"]}
            assert failed_ids == {"model_card_required_sections"}

            # 4. Non-compliant version fails multiple rules
            fail_resp = await client.post(
                f"/api/v1/policies/evaluate/{non_compliant_id}",
                json=strict_policy,
                headers=headers,
            )
            assert fail_resp.status_code == 200
            fail_data = fail_resp.json()
            assert fail_data["passed"] is False
            assert fail_data["failed_rules"] >= 4

            # 5. Outsider from another team is blocked (403)
            forbidden = await client.post(
                f"/api/v1/policies/evaluate/{compliant_id}",
                json={},
                headers=outsider_headers,
            )
            assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.clear()
