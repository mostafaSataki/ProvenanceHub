#!/usr/bin/env python3
"""Database & Storage Reset to Point Zero.

Cleans all runtime entities (models, datasets, runs, approvals, audit events, tokens),
wipes all objects from RustFS object storage, removes all repositories from lakeFS,
resets MLflow tracking runs, and restores the pristine baseline schema with default
administrative user, team, project, experiment, and role definitions.
"""

import asyncio
import logging
import os
import sys
import uuid

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src import models  # noqa: F401
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.experiment import Experiment
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.role_service import RoleService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sovereign.reset_db")

# Deterministic zero-point entity identifiers (using hex prefix 'a' to avoid SQLite NUMERIC affinity coercion)
DEFAULT_ADMIN_ID = uuid.UUID("a0000000-0000-0000-0000-000000000001")
DEFAULT_TEAM_ID = uuid.UUID("a0000000-0000-0000-0000-000000000002")
DEFAULT_PROJECT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000003")
DEFAULT_EXPERIMENT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000004")


async def reset_database(full_recreate: bool = True) -> None:
    """Reset platform database to pristine zero point."""
    settings = get_settings()
    db_url = os.environ.get("DATABASE_URL", settings.DATABASE_URL)

    connect_args = {}
    if db_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    logger.info("Connecting to platform database: %s", db_url.split("@")[-1] if "@" in db_url else db_url)
    engine = create_async_engine(db_url, connect_args=connect_args, echo=False)

    async with engine.begin() as conn:
        if full_recreate:
            logger.info("Dropping all existing database tables...")
            if "postgresql" in db_url:
                await conn.execute(text("DROP SCHEMA public CASCADE;"))
                await conn.execute(text("CREATE SCHEMA public;"))
                await conn.execute(text("GRANT ALL ON SCHEMA public TO postgres;"))
                await conn.execute(text("GRANT ALL ON SCHEMA public TO public;"))
            elif "sqlite" in db_url:
                await conn.execute(text("PRAGMA foreign_keys = OFF;"))
                res = await conn.execute(text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"))
                tables = [row[0] for row in res.fetchall()]
                for tbl in tables:
                    await conn.execute(text(f'DROP TABLE IF EXISTS "{tbl}";'))
                await conn.execute(text("PRAGMA foreign_keys = ON;"))
            else:
                await conn.run_sync(Base.metadata.drop_all)
            logger.info("Recreating database schema from metadata...")
            await conn.run_sync(Base.metadata.create_all)
        else:
            logger.info("Ensuring schema tables exist...")
            await conn.run_sync(Base.metadata.create_all)

        if db_url.startswith("sqlite"):
            def _sync_sqlite_cols(sync_conn):
                insp = inspect(sync_conn)
                for table_name, table in Base.metadata.tables.items():
                    if not insp.has_table(table_name):
                        continue
                    existing_cols = {col["name"] for col in insp.get_columns(table_name)}
                    for col in table.columns:
                        if col.name not in existing_cols:
                            col_type = col.type.compile(dialect=sync_conn.dialect)
                            sync_conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type}"))

            await conn.run_sync(_sync_sqlite_cols)

    logger.info("Database schema synchronized.")

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        # 1. Seed system RBAC roles
        role_service = RoleService(session)
        await role_service.ensure_default_roles()
        logger.info("RBAC role definitions verified.")

        # 2. Seed pristine admin user
        admin_user = User(
            id=DEFAULT_ADMIN_ID,
            username="admin",
            email="admin@provenancehub.local",
            full_name="Platform Administrator",
            role=UserRole.ADMIN,
            is_active=True,
            status="ACTIVE",
            auth_provider="LOCAL",
            password_hash=AuthService.hash_password("Password123!"),
        )

        # 3. Seed default core team
        default_team = Team(
            id=DEFAULT_TEAM_ID,
            name="Platform Engineering",
            description="Core sovereign platform administrative team",
        )

        # 4. Bind admin to default team
        membership = TeamMember(
            team_id=DEFAULT_TEAM_ID,
            user_id=DEFAULT_ADMIN_ID,
            role="OWNER",
        )

        # 5. Seed default project
        default_project = Project(
            id=DEFAULT_PROJECT_ID,
            name="ProvenanceHub-Core",
            team_id=DEFAULT_TEAM_ID,
            description="Default project for model governance and dataset lifecycle",
            created_by=DEFAULT_ADMIN_ID,
        )

        # 6. Seed default experiment
        default_experiment = Experiment(
            id=DEFAULT_EXPERIMENT_ID,
            project_id=DEFAULT_PROJECT_ID,
            name="Default-Foundation-Experiment",
            description="Default experiment tracking sovereign foundational runs",
            created_by=DEFAULT_ADMIN_ID,
        )

        session.add_all([admin_user, default_team, membership, default_project, default_experiment])
        await session.commit()
        logger.info("Seeded zero-point entities: Admin User, Platform Engineering Team, ProvenanceHub-Core Project, Default Experiment.")

    await engine.dispose()
    logger.info("Platform database reset to Point Zero successfully completed.")


async def reset_s3_storage() -> None:
    """Purge all S3/RustFS buckets and ensure standard buckets exist and are completely empty."""
    settings = get_settings()
    endpoint = os.environ.get("S3_ENDPOINT_URL", settings.S3_ENDPOINT_URL)
    access_key = os.environ.get("S3_ACCESS_KEY_ID", settings.S3_ACCESS_KEY_ID)
    secret_key = os.environ.get("S3_SECRET_ACCESS_KEY", settings.S3_SECRET_ACCESS_KEY)
    region = os.environ.get("S3_REGION", settings.S3_REGION)

    standard_buckets = [
        settings.S3_BUCKET_PLATFORM_ARTIFACTS,
        settings.S3_BUCKET_MLFLOW_ARTIFACTS,
        settings.S3_BUCKET_DATASETS,
        settings.S3_BUCKET_OFFICIAL_MODELS,
        settings.S3_BUCKET_EVALUATIONS,
    ]

    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import ClientError, EndpointConnectionError
    except ImportError:
        logger.warning("boto3 not available; skipping S3 object storage reset.")
        return

    logger.info("Connecting to S3/RustFS object storage at %s...", endpoint)
    try:
        s3_resource = boto3.resource(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(signature_version="s3v4", connect_timeout=3, read_timeout=5),
        )
        s3_client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
            config=Config(signature_version="s3v4", connect_timeout=3, read_timeout=5),
        )
        # Test connection
        s3_client.list_buckets()
    except (EndpointConnectionError, ClientError, Exception) as exc:
        logger.warning("RustFS endpoint %s is not reachable (%s); skipping storage reset.", endpoint, exc)
        return

    purged_count = 0

    def _purge():
        nonlocal purged_count
        existing_buckets = list(s3_resource.buckets.all())
        for bucket in existing_buckets:
            # 1. Delete all versions and delete markers if versioned
            try:
                bucket.object_versions.all().delete()
            except Exception:
                pass
            # 2. Delete all remaining objects
            try:
                bucket.objects.all().delete()
            except Exception:
                pass
            purged_count += 1
            # 3. If bucket is not standard, remove it
            if bucket.name not in standard_buckets:
                try:
                    bucket.delete()
                except Exception:
                    pass

        # Re-ensure standard buckets exist
        current_names = {b["Name"] for b in s3_client.list_buckets().get("Buckets", [])}
        for b_name in standard_buckets:
            if b_name not in current_names:
                try:
                    s3_client.create_bucket(Bucket=b_name)
                except Exception as e:
                    logger.warning("Could not recreate standard bucket %s: %s", b_name, e)

        # Pre-seed official-models with standard foundation model checkpoint
        try:
            s3_client.put_object(
                Bucket="official-models",
                Key="persian-ocr-visionengine/0.1.0-base/model.safetensors",
                Body=b"ProvenanceHub Persian-OCR-VisionEngine Base Model Weights (350M parameters SafeTensors)",
                ContentType="application/octet-stream",
            )
        except Exception as e:
            logger.warning("Could not pre-seed base model in official-models: %s", e)

    await asyncio.to_thread(_purge)
    logger.info("S3/RustFS storage reset: %d buckets emptied/sanitized, standard buckets verified.", purged_count)


async def reset_lakefs() -> None:
    """Delete all repositories in lakeFS to restore pristine zero state."""
    settings = get_settings()
    endpoint = os.environ.get("LAKEFS_ENDPOINT_URL", settings.LAKEFS_ENDPOINT_URL).rstrip("/")
    access_key = os.environ.get("LAKEFS_ACCESS_KEY_ID", settings.LAKEFS_ACCESS_KEY_ID)
    secret_key = os.environ.get("LAKEFS_SECRET_ACCESS_KEY", settings.LAKEFS_SECRET_ACCESS_KEY)

    try:
        import httpx
    except ImportError:
        logger.warning("httpx not available; skipping lakeFS reset.")
        return

    logger.info("Connecting to lakeFS version control at %s...", endpoint)
    auth = httpx.BasicAuth(access_key, secret_key)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{endpoint}/api/v1/repositories", auth=auth)
            if resp.status_code != 200:
                logger.warning("lakeFS returned HTTP %s; skipping lakeFS reset.", resp.status_code)
                return
            repos = resp.json().get("results", [])
            if not repos:
                logger.info("lakeFS has no repositories (already clean).")
                return

            deleted = 0
            for repo in repos:
                repo_id = repo.get("id")
                if not repo_id:
                    continue
                del_resp = await client.delete(f"{endpoint}/api/v1/repositories/{repo_id}", auth=auth)
                if del_resp.status_code in (200, 204):
                    deleted += 1
                else:
                    logger.warning("Failed to delete lakeFS repository %s (HTTP %s)", repo_id, del_resp.status_code)
            logger.info("lakeFS reset: %d repositories deleted.", deleted)
    except httpx.RequestError as exc:
        logger.warning("lakeFS endpoint %s is not reachable (%s); skipping lakeFS reset.", endpoint, exc)
    except Exception as exc:
        logger.warning("Error during lakeFS reset: %s", exc)


async def reset_mlflow_db(db_url: str) -> None:
    """Clear runs and registered models in MLflow PostgreSQL tracking database."""
    if "postgresql" not in db_url:
        return
    mlflow_url = db_url.rsplit("/", 1)[0] + "/mlflow_db"
    try:
        engine = create_async_engine(mlflow_url, echo=False)
        async with engine.begin() as conn:
            await conn.execute(text("""
                DO $$
                BEGIN
                    IF EXISTS (SELECT FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'runs') THEN
                        TRUNCATE TABLE runs CASCADE;
                    END IF;
                    IF EXISTS (SELECT FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'registered_models') THEN
                        TRUNCATE TABLE registered_models CASCADE;
                    END IF;
                END $$;
            """))
        await engine.dispose()
        logger.info("MLflow tracking database: runs and registered models cleared.")
    except Exception as exc:
        logger.warning("MLflow database reset skipped or failed: %s", exc)


async def reset_all(
    full_recreate: bool = True,
    reset_storage: bool = True,
    reset_versioning: bool = True,
    reset_mlflow: bool = True,
) -> None:
    """Execute complete end-to-end reset of Platform DB, RustFS, lakeFS, and MLflow."""
    settings = get_settings()
    db_url = os.environ.get("DATABASE_URL", settings.DATABASE_URL)

    # 1. Platform DB reset
    await reset_database(full_recreate=full_recreate)

    # 2. MLflow DB reset (if PostgreSQL)
    if reset_mlflow:
        await reset_mlflow_db(db_url)

    # 3. RustFS Object Storage reset
    if reset_storage:
        await reset_s3_storage()

    # 4. lakeFS Version Control reset
    if reset_versioning:
        await reset_lakefs()

    logger.info("All requested platform services successfully reset to Point Zero.")


if __name__ == "__main__":
    full_recreate = "--soft" not in sys.argv
    reset_storage = "--no-storage" not in sys.argv and "--skip-storage" not in sys.argv
    reset_versioning = "--no-lakefs" not in sys.argv and "--skip-lakefs" not in sys.argv
    reset_mlflow = "--no-mlflow" not in sys.argv and "--skip-mlflow" not in sys.argv

    asyncio.run(
        reset_all(
            full_recreate=full_recreate,
            reset_storage=reset_storage,
            reset_versioning=reset_versioning,
            reset_mlflow=reset_mlflow,
        )
    )
