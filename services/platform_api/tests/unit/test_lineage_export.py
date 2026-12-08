"""Unit and API tests for portable lineage export (CycloneDX, Mermaid, Bundle)."""

from __future__ import annotations

import hashlib
import json
import uuid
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
from services.platform_api.src.schemas.lineage import LineageExportFormat
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.lineage_service import LineageService


@pytest_asyncio.fixture
async def lineage_export_env() -> AsyncGenerator[tuple[AsyncSession, uuid.UUID, str], None]:
    """Create an in-memory SQLite DB with a complete model version lineage graph."""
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
        team = Team(name="Export Team")
        user = User(
            username="exporter",
            email="exporter@provenancehub.local",
            full_name="Exporter",
            role=UserRole.ML_ENGINEER,
        )
        approver = User(
            username="export_approver",
            email="approver@provenancehub.local",
            full_name="Approver",
            role=UserRole.APPROVER,
        )
        session.add_all([team, user, approver])
        await session.flush()

        session.add(TeamMember(team_id=team.id, user_id=user.id, role="OWNER"))
        project = Project(team_id=team.id, name="export-proj", created_by=user.id)
        session.add(project)
        await session.flush()

        exp = Experiment(project_id=project.id, name="export-exp", created_by=user.id)
        session.add(exp)
        await session.flush()

        ds = Dataset(
            project_id=project.id,
            name="corpus-ds",
            format="parquet",
            created_by=user.id,
        )
        session.add(ds)
        await session.flush()

        dv = DatasetVersion(
            dataset_id=ds.id,
            version_tag="1.0.0",
            storage_uri="s3://datasets/corpus-ds/v1",
            checksum_sha256="d" * 64,
            size_bytes=1024,
            lakefs_repo="corpus-ds",
            lakefs_branch="main",
            lakefs_commit_id="c" * 40,
            lifecycle_state=DatasetLifecycleState.VALIDATED,
            created_by=user.id,
        )
        session.add(dv)
        await session.flush()

        base_model = Model(
            project_id=project.id,
            name="base-llm",
            framework="PyTorch",
            architecture="Llama",
            owner_id=user.id,
        )
        target_model = Model(
            project_id=project.id,
            name="fine-tuned-llm",
            framework="PyTorch",
            architecture="Llama",
            owner_id=user.id,
        )
        session.add_all([base_model, target_model])
        await session.flush()

        base_mv = ModelVersion(
            model_id=base_model.id,
            version_tag="1.0.0",
            storage_uri="s3://models/base/v1",
            weights_checksum_sha256="b" * 64,
            lifecycle_state=ModelLifecycleState.RELEASED,
            created_by=user.id,
        )
        session.add(base_mv)
        await session.flush()

        tr = TrainingRun(
            experiment_id=exp.id,
            run_name="ft-run-1",
            git_repo_url="https://git.internal/repo.git",
            git_commit_hash="e" * 40,
            git_branch="main",
            dataset_version_id=dv.id,
            base_model_version_id=base_mv.id,
            training_config={"epochs": 3, "lr": 2e-5},
            status=RunStatus.COMPLETED,
            created_by=user.id,
        )
        session.add(tr)
        await session.flush()

        mv = ModelVersion(
            model_id=target_model.id,
            version_tag="1.1.0",
            training_run_id=tr.id,
            base_model_version_id=base_mv.id,
            storage_uri="s3://models/ft/v1.1.0",
            weights_checksum_sha256="f" * 64,
            lifecycle_state=ModelLifecycleState.APPROVED,
            created_by=user.id,
        )
        session.add(mv)
        await session.flush()

        ev = Evaluation(
            model_version_id=mv.id,
            eval_dataset_version_id=dv.id,
            eval_type="accuracy",
            metrics={"f1": 0.92, "loss": 0.14},
            thresholds={"f1": 0.85},
            status=EvaluationStatus.PASSED,
            evaluator_id=user.id,
        )
        app_rec = Approval(
            model_version_id=mv.id,
            requested_by=user.id,
            decision=ApprovalDecision.APPROVED,
            approver_id=approver.id,
            decided_at=datetime.now(UTC),
            decision_notes="Ready",
        )
        session.add_all([ev, app_rec])
        await session.commit()

        token = AuthService(session).create_token_for_user(user)
        yield session, mv.id, token

    await engine.dispose()


@pytest.mark.asyncio
async def test_export_lineage_formats_and_digest(
    lineage_export_env: tuple[AsyncSession, uuid.UUID, str],
) -> None:
    """Verify CycloneDX 1.5, Mermaid, and Bundle exports plus deterministic digests."""
    session, mv_id, _ = lineage_export_env
    service = LineageService(session)

    # 1. CycloneDX 1.5 ML-BOM
    cdx = await service.export_model_version_lineage(mv_id, LineageExportFormat.CYCLONEDX)
    assert cdx.format == LineageExportFormat.CYCLONEDX
    assert cdx.content_type == "application/vnd.cyclonedx+json"
    assert isinstance(cdx.content, dict)
    assert cdx.content["bomFormat"] == "CycloneDX"
    assert cdx.content["specVersion"] == "1.5"
    assert cdx.content["metadata"]["component"]["name"] == "fine-tuned-llm"
    assert cdx.content["metadata"]["component"]["version"] == "1.1.0"
    assert cdx.content["metadata"]["component"]["hashes"][0]["content"] == "f" * 64
    assert len(cdx.content["components"]) >= 3
    assert len(cdx.content["dependencies"]) >= 1

    # 2. Mermaid flowchart
    mmd = await service.export_model_version_lineage(mv_id, LineageExportFormat.MERMAID)
    assert mmd.format == LineageExportFormat.MERMAID
    assert mmd.content_type == "text/vnd.mermaid"
    assert isinstance(mmd.content, str)
    assert mmd.content.startswith("flowchart LR\n")
    assert "PRODUCED_MODEL" in mmd.content
    assert "CONSUMED_DATASET" in mmd.content

    expected_mmd_digest = hashlib.sha256(mmd.content.encode("utf-8")).hexdigest()
    assert mmd.digest_sha256 == expected_mmd_digest

    # 3. Deterministic Bundle
    b1 = await service.export_model_version_lineage(mv_id, LineageExportFormat.BUNDLE)
    b2 = await service.export_model_version_lineage(mv_id, LineageExportFormat.BUNDLE)
    assert b1.digest_sha256 == b2.digest_sha256
    assert isinstance(b1.content, dict)
    assert b1.content["reproducibility"]["is_reproducible"] is True
    raw_b1 = json.dumps(b1.content, sort_keys=True, separators=(",", ":"), default=str).encode()
    assert b1.digest_sha256 == hashlib.sha256(raw_b1).hexdigest()


@pytest.mark.asyncio
async def test_export_lineage_api_endpoint(
    lineage_export_env: tuple[AsyncSession, uuid.UUID, str],
) -> None:
    """Verify GET /api/v1/lineage/export/{model_version_id} HTTP endpoint."""
    session, mv_id, token = lineage_export_env

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            headers = {"Authorization": f"Bearer {token}"}
            resp_cdx = await client.get(
                f"/api/v1/lineage/export/{mv_id}?format=cyclonedx", headers=headers
            )
            assert resp_cdx.status_code == 200
            body_cdx = resp_cdx.json()
            assert body_cdx["format"] == "cyclonedx"
            assert body_cdx["content"]["bomFormat"] == "CycloneDX"

            resp_mmd = await client.get(
                f"/api/v1/lineage/export/{mv_id}?format=mermaid", headers=headers
            )
            assert resp_mmd.status_code == 200
            assert "flowchart LR" in resp_mmd.json()["content"]
    finally:
        app.dependency_overrides.clear()
