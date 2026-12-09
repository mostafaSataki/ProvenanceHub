"""Tests for tamper-evident SHA-256 hash chaining and /audit/verify-chain."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.audit import GENESIS_AUDIT_HASH, AuditEvent
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService


@pytest_asyncio.fixture
async def hash_chain_env() -> AsyncGenerator[tuple[AsyncSession, str, str], None]:
    """Seed three chained audit events and return session, auditor token, engineer token."""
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
        auditor = User(
            username="chain_auditor",
            email="chain_auditor@provenancehub.local",
            full_name="Chain Auditor",
            role=UserRole.AUDITOR,
        )
        engineer = User(
            username="chain_eng",
            email="chain_eng@provenancehub.local",
            full_name="Engineer",
            role=UserRole.ML_ENGINEER,
        )
        session.add_all([auditor, engineer])
        await session.flush()

        # Batch insert 3 audit events in one flush to verify intra-batch chaining
        e1 = AuditEvent(
            action=AuditAction.LOGIN,
            resource_type="User",
            resource_id=str(engineer.id),
            user_id=engineer.id,
            user_name=engineer.username,
            details={"method": "password"},
        )
        e2 = AuditEvent(
            action=AuditAction.CREATE,
            resource_type="Model",
            resource_id="m-1",
            user_id=engineer.id,
            user_name=engineer.username,
            details={"name": "persian-llm"},
        )
        e3 = AuditEvent(
            action=AuditAction.APPROVE,
            resource_type="Approval",
            resource_id="a-1",
            user_id=auditor.id,
            user_name=auditor.username,
            details={"decision": "APPROVED"},
        )
        session.add_all([e1, e2, e3])
        await session.commit()

        assert e1.prev_hash == GENESIS_AUDIT_HASH
        assert e1.event_hash is not None
        assert e2.prev_hash == e1.event_hash
        assert e3.prev_hash == e2.event_hash

        auth = AuthService(session)
        yield session, auth.create_token_for_user(auditor), auth.create_token_for_user(engineer)

    await engine.dispose()


@pytest.mark.asyncio
async def test_verify_chain_valid_and_detects_tampering(
    hash_chain_env: tuple[AsyncSession, str, str],
) -> None:
    """Verify /audit/verify-chain detects both payload modification and row deletion."""
    session, auditor_token, engineer_token = hash_chain_env

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            aud_headers = {"Authorization": f"Bearer {auditor_token}"}
            eng_headers = {"Authorization": f"Bearer {engineer_token}"}

            # 1. Engineer is forbidden
            assert (await client.get("/api/v1/audit/verify-chain", headers=eng_headers)).status_code == 403

            # 2. Valid chain
            ok_resp = await client.get("/api/v1/audit/verify-chain", headers=aud_headers)
            assert ok_resp.status_code == 200
            ok_data = ok_resp.json()
            assert ok_data["is_valid"] is True
            assert ok_data["total_events"] == 3
            assert ok_data["verified_events"] == 3
            assert ok_data["head_hash"] is not None

            stats_ok = (await client.get("/api/v1/audit/stats", headers=aud_headers)).json()
            assert stats_ok["tamperProofChainValid"] is True
            assert stats_ok["headHash"] == ok_data["head_hash"]

            # 3. Simulate DB tampering via raw SQL UPDATE bypassing ORM listener
            await session.execute(
                text("UPDATE audit_events SET resource_id = 'tampered-model' WHERE id = 2")
            )
            await session.commit()

            tamper_resp = await client.get("/api/v1/audit/verify-chain", headers=aud_headers)
            assert tamper_resp.status_code == 200
            tamper_data = tamper_resp.json()
            assert tamper_data["is_valid"] is False
            assert tamper_data["broken_at_id"] == 2
            assert "digest mismatch" in tamper_data["failure_reason"]

            stats_bad = (await client.get("/api/v1/audit/stats", headers=aud_headers)).json()
            assert stats_bad["tamperProofChainValid"] is False

            # 4. Simulate row deletion via raw SQL DELETE
            await session.execute(text("DELETE FROM audit_events WHERE id = 2"))
            await session.commit()
            session.expire_all()

            del_resp = await client.get("/api/v1/audit/verify-chain", headers=aud_headers)
            assert del_resp.status_code == 200
            del_data = del_resp.json()
            assert del_data["is_valid"] is False
            assert del_data["broken_at_id"] == 3
            assert "prev_hash mismatch" in del_data["failure_reason"]
    finally:
        app.dependency_overrides.clear()
