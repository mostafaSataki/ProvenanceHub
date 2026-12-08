"""Alembic environment configuration."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    """Get database sync connection URL."""
    cfg_url = config.get_main_option("sqlalchemy.url")
    if cfg_url:
        return cfg_url
    return get_settings().DATABASE_SYNC_URL


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Helper to run migrations with an open connection."""
    # Ensure alembic_version table supports revision identifiers > 32 chars on PostgreSQL
    if connection.dialect.name == "postgresql":
        import sqlalchemy as sa

        sql_create = sa.text("""
            CREATE TABLE IF NOT EXISTS alembic_version (
                version_num VARCHAR(128) NOT NULL PRIMARY KEY
            )
        """)
        sql_alter = sa.text("""
            ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)
        """)
        if connection.in_transaction():
            connection.execute(sql_create)
            connection.execute(sql_alter)
        else:
            with connection.begin():
                connection.execute(sql_create)
                connection.execute(sql_alter)

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations using async engine."""
    from sqlalchemy.ext.asyncio import create_async_engine

    settings = get_settings()
    connect_args = {}
    if settings.DATABASE_URL.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    async_engine = create_async_engine(
        settings.DATABASE_URL,
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    async with async_engine.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await async_engine.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    cfg_url = config.get_main_option("sqlalchemy.url")
    if cfg_url and not (
        cfg_url.startswith("postgresql+asyncpg") or cfg_url.startswith("sqlite+aiosqlite")
    ):
        configuration = config.get_section(config.config_ini_section, {})
        configuration["sqlalchemy.url"] = cfg_url
        connectable = engine_from_config(
            configuration,
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )
        with connectable.connect() as connection:
            do_run_migrations(connection)
        return

    settings = get_settings()
    if settings.DATABASE_URL.startswith("postgresql+asyncpg") or settings.DATABASE_URL.startswith(
        "sqlite+aiosqlite"
    ):
        asyncio.run(run_async_migrations())
    else:
        configuration = config.get_section(config.config_ini_section, {})
        configuration["sqlalchemy.url"] = get_url()
        connectable = engine_from_config(
            configuration,
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )
        with connectable.connect() as connection:
            do_run_migrations(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
