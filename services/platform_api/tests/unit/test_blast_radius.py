"""Unit and API tests for transitive blast-radius / lineage impact analysis."""

from __future__ import annotations

from collections.abc import AsyncGenerator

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
    ModelLifecycleState,
    RunStatus,
    UserRole,
)
from services.platform_api.src.models.experiment import Experiment, TrainingRun
from services.platform_api.src.models.model import Model, ModelVersion
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService


@pytest_asyncio.fixture
async def blast_radius_env() -> AsyncGenerator[dict[str, object], None]:
    """Build a multi-hop lineage graph across two teams:

    Team A: raw_dv -> tr1 -> mv1 (RELEASED)
    Team A: mv1 -> synth_dv -> tr2 -> mv2 (APPROVED)
    Team B: mv1 (as base_model) -> mv3 (DRAFT)
    """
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
        team_a = Team(name="Foundation Team")
        team_b = Team(name="Downstream App Team")
        user = User(
            username="impact_eng",
            email="impact@provenancehub.local",
            full_name="Impact Engineer",
            role=UserRole.ML_ENGINEER,
        )
        session.add_all([team_a, team_b, user])
        await session.flush()

        session.add(TeamMember(team_id=team_a.id, user_id=user.id, role="OWNER"))
        proj_a = Project(team_id=team_a.id, name="proj-a", created_by=user.id)
        proj_b = Project(team_id=team_b.id, name="proj-b", created_by=user.id)
        session.add_all([proj_a, proj_b])
        await session.flush()

        exp_a = Experiment(project_id=proj_a.id, name="exp-a", created_by=user.id)
        raw_ds = Dataset(project_id=proj_a.id, name="raw-ds", format="parquet", created_by=user.id)
        synth_ds = Dataset(
            project_id=proj_a.id, name="synth-ds", format="jsonl", created_by=user.id
        )
        session.add_all([exp_a, raw_ds, synth_ds])
        await session.flush()

        raw_dv = DatasetVersion(
            dataset_id=raw_ds.id,
            version_tag="1.0.0",
            storage_uri="s3://datasets/raw/v1",
            checksum_sha256="1" * 64,
            size_bytes=1024,
            lifecycle_state=DatasetLifecycleState.VALIDATED,
            created_by=user.id,
        )
        session.add(raw_dv)
        await session.flush()

        m1 = Model(
            project_id=proj_a.id,
            name="teacher-llm",
            framework="PyTorch",
            architecture="Llama",
            owner_id=user.id,
        )
        m2 = Model(
            project_id=proj_a.id,
            name="distilled-llm",
            framework="PyTorch",
            architecture="Llama",
            owner_id=user.id,
        )
        m3 = Model(
            project_id=proj_b.id,
            name="app-adapter",
            framework="PyTorch",
            architecture="Llama",
            owner_id=user.id,
        )
        session.add_all([m1, m2, m3])
        await session.flush()

        tr1 = TrainingRun(
            experiment_id=exp_a.id,
            run_name="run-teacher",
            git_repo_url="https://git.internal/llm.git",
            git_commit_hash="a" * 40,
            dataset_version_id=raw_dv.id,
            status=RunStatus.COMPLETED,
            created_by=user.id,
        )
        session.add(tr1)
        await session.flush()

        mv1 = ModelVersion(
            model_id=m1.id,
            version_tag="1.0.0",
            training_run_id=tr1.id,
            storage_uri="s3://models/m1/v1",
            weights_checksum_sha256="b" * 64,
            lifecycle_state=ModelLifecycleState.RELEASED,
            created_by=user.id,
        )
        session.add(mv1)
        await session.flush()

        synth_dv = DatasetVersion(
            dataset_id=synth_ds.id,
            version_tag="1.0.0",
            storage_uri="s3://datasets/synth/v1",
            checksum_sha256="2" * 64,
            size_bytes=512,
            source_model_version_id=mv1.id,
            lifecycle_state=DatasetLifecycleState.VALIDATED,
            created_by=user.id,
        )
        session.add(synth_dv)
        await session.flush()

        tr2 = TrainingRun(
            experiment_id=exp_a.id,
            run_name="run-distill",
            git_repo_url="https://git.internal/llm.git",
            git_commit_hash="c" * 40,
            dataset_version_id=synth_dv.id,
            status=RunStatus.COMPLETED,
            created_by=user.id,
        )
        session.add(tr2)
        await session.flush()

        mv2 = ModelVersion(
            model_id=m2.id,
            version_tag="1.0.0",
            training_run_id=tr2.id,
            storage_uri="s3://models/m2/v1",
            weights_checksum_sha256="d" * 64,
            lifecycle_state=ModelLifecycleState.APPROVED,
            created_by=user.id,
        )
        mv3 = ModelVersion(
            model_id=m3.id,
            version_tag="0.1.0",
            base_model_version_id=mv1.id,
            storage_uri="s3://models/m3/v0.1",
            weights_checksum_sha256="e" * 64,
            lifecycle_state=ModelLifecycleState.DRAFT,
            created_by=user.id,
        )
        session.add_all([mv2, mv3])
        await session.commit()

        token = AuthService(session).create_token_for_user(user)
        yield {
            "session": session,
            "raw_dv_id": raw_dv.id,
            "mv1_id": mv1.id,
            "mv2_id": mv2.id,
            "token": token,
        }

    await engine.dispose()


@pytest.mark.asyncio
async def test_blast_radius_dataset_and_model_endpoints(
    blast_radius_env: dict[str, object],
) -> None:
    """Verify multi-hop dataset and model blast radius calculations."""
    session = blast_radius_env["session"]
    raw_dv_id = blast_radius_env["raw_dv_id"]
    mv1_id = blast_radius_env["mv1_id"]
    mv2_id = blast_radius_env["mv2_id"]
    token = blast_radius_env["token"]

    assert isinstance(session, AsyncSession)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            headers = {"Authorization": f"Bearer {token}"}

            # 1. Dataset blast radius reaches mv1 (depth 1), mv2 via synth_dv (depth 2), and mv3 (depth 2)
            ds_resp = await client.get(
                f"/api/v1/lineage/impact/dataset-version/{raw_dv_id}",
                headers=headers,
            )
            assert ds_resp.status_code == 200
            ds_data = ds_resp.json()
            assert ds_data["total_downstream_models"] == 3
            assert ds_data["production_critical_count"] == 2
            assert ds_data["affected_training_runs"] == 2
            assert ds_data["affected_datasets"] == 1
            assert len(ds_data["affected_team_ids"]) == 2
            assert ds_data["risk_level"] == "MEDIUM"

            # 2. Model mv1 blast radius reaches mv2 (via synth_dv) and mv3 (via base_model)
            mv_resp = await client.get(
                f"/api/v1/lineage/impact/model-version/{mv1_id}",
                headers=headers,
            )
            assert mv_resp.status_code == 200
            mv_data = mv_resp.json()
            assert mv_data["total_downstream_models"] == 2
            assert mv_data["production_critical_count"] == 1
            assert mv_data["risk_level"] == "MEDIUM"

            # 3. Leaf model mv2 has zero downstream models -> risk_level NONE
            leaf_resp = await client.get(
                f"/api/v1/lineage/impact/model-version/{mv2_id}",
                headers=headers,
            )
            assert leaf_resp.status_code == 200
            assert leaf_resp.json()["risk_level"] == "NONE"
            assert leaf_resp.json()["total_downstream_models"] == 0
    finally:
        app.dependency_overrides.clear()
