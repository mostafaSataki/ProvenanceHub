#!/usr/bin/env python3
"""Seed synthetic mock data: 2 items per platform section.

Creates 2 entries for:
1. Models (with ModelVersion)
2. Datasets (with DatasetVersion)
3. Training Runs
4. Governance Approvals
5. Platform Users
"""

import asyncio
import logging
import os
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src import models  # noqa: F401
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.models.approval import Approval
from services.platform_api.src.models.dataset import Dataset, DatasetVersion
from services.platform_api.src.models.enums import (
    ApprovalDecision,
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

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sovereign.seed_mock")

DEFAULT_ADMIN_ID = uuid.UUID("a0000000-0000-0000-0000-000000000001")
DEFAULT_TEAM_ID = uuid.UUID("a0000000-0000-0000-0000-000000000002")
DEFAULT_PROJECT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000003")
DEFAULT_EXPERIMENT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000004")


async def seed_data() -> None:
    settings = get_settings()
    db_url = os.environ.get("DATABASE_URL", settings.DATABASE_URL)

    connect_args = {}
    if db_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_async_engine(db_url, connect_args=connect_args, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with session_factory() as session:
        # 1. Fetch baseline entities
        admin_res = await session.execute(select(User).where(User.username == "admin"))
        admin = admin_res.scalar_one_or_none()
        if not admin:
            raise RuntimeError("Default admin user not found. Please run ./scripts/dev/reset_db.sh first.")

        proj_res = await session.execute(select(Project).limit(1))
        project = proj_res.scalar_one_or_none()
        if not project:
            raise RuntimeError("Default project not found. Please run ./scripts/dev/reset_db.sh first.")

        team_res = await session.execute(select(Team).limit(1))
        team = team_res.scalar_one_or_none()

        exp_res = await session.execute(select(Experiment).limit(1))
        experiment = exp_res.scalar_one_or_none()
        if not experiment:
            experiment = Experiment(
                id=DEFAULT_EXPERIMENT_ID,
                project_id=project.id,
                name="Default-Foundation-Experiment",
                description="Default experiment tracking sovereign foundational runs",
                created_by=admin.id,
            )
            session.add(experiment)
            await session.flush()

        now = datetime.now(UTC)

        # ---------------------------------------------------------------------
        # Section 1: User Management (2 new users)
        # ---------------------------------------------------------------------
        logger.info("→ Seeding 2 Platform Users...")
        user1_id = uuid.UUID("b0000000-0000-0000-0000-000000000001")
        user2_id = uuid.UUID("b0000000-0000-0000-0000-000000000002")

        user1 = User(
            id=user1_id,
            username="reza.ahmadi",
            email="reza.ahmadi@provenancehub.local",
            full_name="Reza Ahmadi",
            role=UserRole.ML_ENGINEER,
            is_active=True,
            status="ACTIVE",
            auth_provider="LOCAL",
            password_hash=AuthService.hash_password("Password123!"),
        )
        user2 = User(
            id=user2_id,
            username="zahra.moradi",
            email="zahra.moradi@provenancehub.local",
            full_name="Zahra Moradi",
            role=UserRole.DATA_ENGINEER,
            is_active=True,
            status="ACTIVE",
            auth_provider="LOCAL",
            password_hash=AuthService.hash_password("Password123!"),
        )
        session.add_all([user1, user2])
        if team:
            session.add(TeamMember(team_id=team.id, user_id=user1_id, role="MEMBER"))
            session.add(TeamMember(team_id=team.id, user_id=user2_id, role="MEMBER"))
        await session.flush()

        # ---------------------------------------------------------------------
        # Section 2: Models & Versions (2 models)
        # ---------------------------------------------------------------------
        logger.info("→ Seeding 2 Models and Versions...")
        model1_id = uuid.UUID("c0000000-0000-0000-0000-000000000001")
        model2_id = uuid.UUID("c0000000-0000-0000-0000-000000000002")
        mv1_id = uuid.UUID("c0000000-0000-0000-0001-000000000001")
        mv2_id = uuid.UUID("c0000000-0000-0000-0001-000000000002")

        model1 = Model(
            id=model1_id,
            project_id=project.id,
            name="Sovereign-Persian-LLaMA-8B",
            description="High-performance sovereign Persian foundation model for instruction and reasoning",
            framework="PyTorch",
            architecture="Transformer / Decoder-Only",
            parameter_count=8000000000,
            owner_id=admin.id,
        )
        mv1 = ModelVersion(
            id=mv1_id,
            model_id=model1_id,
            version_tag="v1.0.0",
            storage_uri="s3://sovereign-models/llama8b-v1.0.0.safetensors",
            weights_checksum_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            size_bytes=16106127360,
            lifecycle_state=ModelLifecycleState.RELEASED,
            is_frozen=True,
            metadata_={"context_window": 8192, "tokenizer": "tiktoken-persian", "task": "text-generation", "license": "Apache-2.0"},
            created_by=admin.id,
        )

        model2 = Model(
            id=model2_id,
            project_id=project.id,
            name="Sovereign-Audio-Whisper-V3",
            description="Persian automatic speech recognition model fine-tuned on 10k hours of speech",
            framework="PyTorch",
            architecture="Conformer / Encoder-Decoder",
            parameter_count=1550000000,
            owner_id=admin.id,
        )
        mv2 = ModelVersion(
            id=mv2_id,
            model_id=model2_id,
            version_tag="v1.0.0",
            storage_uri="s3://sovereign-models/whisper-v3-persian.safetensors",
            weights_checksum_sha256="ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb",
            size_bytes=3145728000,
            lifecycle_state=ModelLifecycleState.PENDING_APPROVAL,
            is_frozen=False,
            metadata_={"sample_rate_hz": 16000, "task": "automatic-speech-recognition", "license": "MIT", "wer": 0.048},
            created_by=admin.id,
        )
        session.add_all([model1, mv1, model2, mv2])
        await session.flush()

        # ---------------------------------------------------------------------
        # Section 3: Datasets & Versions (2 datasets)
        # ---------------------------------------------------------------------
        logger.info("→ Seeding 2 Datasets and Versions...")
        ds1_id = uuid.UUID("d0000000-0000-0000-0000-000000000001")
        ds2_id = uuid.UUID("d0000000-0000-0000-0000-000000000002")
        dv1_id = uuid.UUID("d0000000-0000-0000-0001-000000000001")
        dv2_id = uuid.UUID("d0000000-0000-0000-0001-000000000002")

        dataset1 = Dataset(
            id=ds1_id,
            project_id=project.id,
            name="Farsi-Web-Corpus-2026",
            description="Curated Persian web crawl and Wikipedia corpus for pre-training",
            format="parquet",
            created_by=admin.id,
        )
        dv1 = DatasetVersion(
            id=dv1_id,
            dataset_id=ds1_id,
            version_tag="v1.0.0",
            storage_uri="s3://sovereign-datasets/farsi-web-corpus-2026/v1.0.0",
            checksum_sha256="4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a",
            size_bytes=48318382080,
            record_count=12500000,
            lifecycle_state=DatasetLifecycleState.APPROVED,
            is_frozen=True,
            metadata_={"modality": "Text", "language": "fa", "license": "CC-BY-4.0"},
            created_by=admin.id,
        )

        dataset2 = Dataset(
            id=ds2_id,
            project_id=project.id,
            name="Tehran-Speech-Benchmark",
            description="Multi-dialect Iranian Persian speech evaluation dataset",
            format="wav",
            created_by=admin.id,
        )
        dv2 = DatasetVersion(
            id=dv2_id,
            dataset_id=ds2_id,
            version_tag="v1.0.0",
            storage_uri="s3://sovereign-datasets/tehran-speech-benchmark/v1.0.0",
            checksum_sha256="ef2d127de37b942baad06145e54b0c619a1f22327b2ebbcfbec78f5564afe39d",
            size_bytes=8589934592,
            record_count=45000,
            lifecycle_state=DatasetLifecycleState.REGISTERED,
            is_frozen=False,
            metadata_={"modality": "Audio", "duration_hours": 120, "license": "OpenData-1.0"},
            created_by=admin.id,
        )
        session.add_all([dataset1, dv1, dataset2, dv2])
        await session.flush()

        # ---------------------------------------------------------------------
        # Section 4: Training Runs (2 runs)
        # ---------------------------------------------------------------------
        logger.info("→ Seeding 2 Training Runs...")
        run1_id = uuid.UUID("e0000000-0000-0000-0000-000000000001")
        run2_id = uuid.UUID("e0000000-0000-0000-0000-000000000002")

        run1 = TrainingRun(
            id=run1_id,
            experiment_id=experiment.id,
            run_name="run-llama8b-stage1-pretrain",
            dataset_version_id=dv1_id,
            git_repo_url="https://git.provenancehub.local/nlp/persian-llama.git",
            git_commit_hash="a7f93c12d45890e1b234567890abcdef12345678",
            git_branch="main",
            status=RunStatus.RUNNING,
            hardware_info={"gpu_type": "NVIDIA H100 SXM5 80GB", "gpu_count": 32, "cluster_name": "tehran-dc1-compute"},
            training_config={"precision": "bfloat16", "deepspeed": "ZeRO-3"},
            hyperparameters={"learning_rate": 0.0002, "batch_size": 256, "sequence_length": 8192},
            metrics={"loss": 2.14, "tokens_per_sec": 45000, "current_step": 15200, "total_steps": 50000},
            created_by=admin.id,
            started_at=now,
        )

        run2 = TrainingRun(
            id=run2_id,
            experiment_id=experiment.id,
            run_name="run-whisper-persian-finetune",
            dataset_version_id=dv2_id,
            git_repo_url="https://git.provenancehub.local/speech/whisper-fa.git",
            git_commit_hash="b3c81e9f023456789abcdef1234567890abcdef1",
            git_branch="release-v3",
            status=RunStatus.COMPLETED,
            hardware_info={"gpu_type": "NVIDIA A100 80GB", "gpu_count": 8, "cluster_name": "tehran-dc2-compute"},
            training_config={"precision": "float16", "optimizer": "AdamW"},
            hyperparameters={"learning_rate": 0.00005, "batch_size": 64, "epochs": 5},
            metrics={"wer": 0.048, "eval_loss": 0.82, "current_step": 10000, "total_steps": 10000},
            created_by=admin.id,
            started_at=now,
            ended_at=now,
        )
        session.add_all([run1, run2])
        await session.flush()

        # ---------------------------------------------------------------------
        # Section 5: Gate & Approvals (2 approvals)
        # ---------------------------------------------------------------------
        logger.info("→ Seeding 2 Governance Approvals...")
        appr1_id = uuid.UUID("f0000000-0000-0000-0000-000000000001")
        appr2_id = uuid.UUID("f0000000-0000-0000-0000-000000000002")

        appr1 = Approval(
            id=appr1_id,
            model_version_id=mv1_id,
            requested_by=admin.id,
            approver_id=admin.id,
            decision=ApprovalDecision.APPROVED,
            decision_notes="Formal sign-off granted by Dr. Hosseini. Safety guardrails and MMLU-FA (78.4%) benchmark passed.",
            decided_at=now,
        )
        appr2 = Approval(
            id=appr2_id,
            model_version_id=mv2_id,
            requested_by=admin.id,
            approver_id=None,
            decision=ApprovalDecision.PENDING,
            decision_notes="Submitted for formal governance review. Pending acoustic validation on informal dialect dataset.",
            decided_at=None,
        )
        session.add_all([appr1, appr2])

        await session.commit()
        logger.info("✓ Successfully seeded 2 mock entities for each of the 5 platform sections!")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_data())
