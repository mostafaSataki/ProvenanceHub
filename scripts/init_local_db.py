#!/usr/bin/env python3
"""Local database initializer and seed script.

Ensures database tables are created and seeds default admin user, team,
and project if they do not already exist.
"""

import asyncio
import logging
import os
import uuid

from sqlalchemy import inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src import models  # noqa: F401
from services.platform_api.src.core.config import get_settings
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team, TeamMember
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.role_service import RoleService

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sovereign.init_db")


async def init_db() -> None:
    """Initialize database schema and seed initial administrative entity."""
    settings = get_settings()
    db_url = os.environ.get("DATABASE_URL", settings.DATABASE_URL)

    connect_args = {}
    if db_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    logger.info("Connecting to database: %s", db_url.split("@")[-1] if "@" in db_url else db_url)
    engine = create_async_engine(db_url, connect_args=connect_args, echo=False)

    # 1. Create all schema tables if not exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        def _sync_cols(sync_conn):
            insp = inspect(sync_conn)
            for table_name, table in Base.metadata.tables.items():
                if not insp.has_table(table_name):
                    continue
                existing_cols = {col["name"] for col in insp.get_columns(table_name)}
                for col in table.columns:
                    if col.name not in existing_cols:
                        col_type = col.type.compile(dialect=sync_conn.dialect)
                        sync_conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type}"))

        await conn.run_sync(_sync_cols)

    logger.info("Database schema synchronized.")

    # 2. Seed initial data if user table is empty
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        role_service = RoleService(session)
        await role_service.ensure_default_roles()

        result = await session.execute(select(User).limit(1))
        existing_user = result.scalar_one_or_none()

        DEFAULT_ADMIN_ID = uuid.UUID("a0000000-0000-0000-0000-000000000001")
        DEFAULT_TEAM_ID = uuid.UUID("a0000000-0000-0000-0000-000000000002")
        DEFAULT_PROJECT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000003")

        if existing_user is None:
            admin_id = DEFAULT_ADMIN_ID
            team_id = DEFAULT_TEAM_ID
            project_id = DEFAULT_PROJECT_ID

            admin_user = User(
                id=admin_id,
                username="admin",
                email="admin@provenancehub.local",
                full_name="Platform Administrator",
                role=UserRole.ADMIN,
                is_active=True,
                status="ACTIVE",
                auth_provider="LOCAL",
                password_hash=AuthService.hash_password("Password123!"),
            )
            default_team = Team(
                id=team_id,
                name="Platform Engineering",
                description="Core sovereign platform administrative team",
            )
            membership = TeamMember(
                team_id=team_id,
                user_id=admin_id,
                role="OWNER",
            )
            default_project = Project(
                id=project_id,
                name="ProvenanceHub-Core",
                team_id=team_id,
                description="Default project for model governance and dataset lifecycle",
                created_by=admin_id,
            )

            session.add_all([admin_user, default_team, membership, default_project])
            await session.commit()
            logger.info(
                "Seeded default admin ('admin' / 'admin@provenancehub.local') and 'Platform Engineering' team."
            )
        else:
            # Ensure existing admin has password_hash set if missing
            admin_stmt = select(User).where(User.username == "admin")
            admin_res = await session.execute(admin_stmt)
            curr_admin = admin_res.scalar_one_or_none()
            if curr_admin and not curr_admin.password_hash:
                curr_admin.password_hash = AuthService.hash_password("Password123!")
                curr_admin.status = "ACTIVE"
                curr_admin.is_active = True
                await session.commit()
                logger.info("Updated admin password hash.")

        # Ensure canonical default project a0000000-0000-0000-0000-000000000003 exists
        canon_proj = await session.get(Project, DEFAULT_PROJECT_ID)
        if not canon_proj:
            team_res = await session.execute(select(Team).limit(1))
            team = team_res.scalar_one_or_none()
            admin_res = await session.execute(select(User).limit(1))
            admin = admin_res.scalar_one_or_none()
            if team and admin:
                canon_proj = Project(
                    id=DEFAULT_PROJECT_ID,
                    name="ProvenanceHub-Core-Default",
                    team_id=team.id,
                    description="Default platform project for UI and seed data",
                    created_by=admin.id,
                )
                session.add(canon_proj)
                await session.commit()

        # Ensure demo practitioners and approvers exist
        demo_specs = [
            ("sara.rezai", "sara@provenancehub.local", "Sara Rezai", UserRole.ML_ENGINEER),
            ("ali.karimi", "ali@provenancehub.local", "Ali Karimi", UserRole.DATA_ENGINEER),
            ("hosseini_gov", "hosseini@provenancehub.local", "Dr. M. Hosseini", UserRole.APPROVER),
        ]
        team_stmt = select(Team).limit(1)
        team_res = await session.execute(team_stmt)
        team = team_res.scalar_one_or_none()

        seeded_count = 0
        for uname, uemail, ufullname, urole in demo_specs:
            u_stmt = select(User).where(User.username == uname)
            u_res = await session.execute(u_stmt)
            if u_res.scalar_one_or_none() is None:
                new_u = User(
                    id=uuid.uuid4(),
                    username=uname,
                    email=uemail,
                    full_name=ufullname,
                    role=urole,
                    is_active=True,
                    status="ACTIVE",
                    auth_provider="LOCAL",
                    password_hash=AuthService.hash_password("Password123!"),
                )
                session.add(new_u)
                if team:
                    session.add(TeamMember(team_id=team.id, user_id=new_u.id, role="MEMBER"))
                seeded_count += 1

        if seeded_count > 0:
            await session.commit()
            logger.info("Seeded %d demo team members (ML/Data engineers, Approver).", seeded_count)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(init_db())
