"""Tests for exact DB-level audit stats (>200 events) and verifiable JSONL/CSV export."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.main import app
from services.platform_api.src.models.audit import AuditEvent
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.user import User
from services.platform_api.src.services.auth_service import AuthService


@pytest_asyncio.fixture
async def audit_export_env() -> AsyncGenerator[tuple[AsyncSession, str, str], None]:
    """Seed >205 audit events and return session, auditor token, and engineer token."""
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
            username="sec_auditor",
            email="sec_auditor@provenancehub.local",
            full_name="Security Auditor",
            role=UserRole.AUDITOR,
        )
        engineer = User(
            username="plain_eng",
            email="plain_eng@provenancehub.local",
            full_name="Engineer",
            role=UserRole.ML_ENGINEER,
        )
        session.add_all([auditor, engineer])
        await session.flush()

        # Insert 205 CREATE events + 3 PERMISSION_CHANGE + 2 APPROVE = 210 total
        events = [
            AuditEvent(
                action=AuditAction.CREATE,
                resource_type="Model",
                resource_id=f"model-{idx}",
                user_id=engineer.id,
                user_name=engineer.username,
                details={"seq": idx},
            )
            for idx in range(205)
        ]
        for idx in range(3):
            events.append(
                AuditEvent(
                    action=AuditAction.PERMISSION_CHANGE,
                    resource_type="Team",
                    resource_id=f"team-{idx}",
                    user_id=auditor.id,
                    user_name=auditor.username,
                    details={"role": "ADMIN"},
                )
            )
        for idx in range(2):
            events.append(
                AuditEvent(
                    action=AuditAction.APPROVE,
                    resource_type="Approval",
                    resource_id=f"app-{idx}",
                    user_id=auditor.id,
                    user_name=auditor.username,
                    details={"decision": "APPROVED"},
                )
            )
        session.add_all(events)
        await session.commit()

        auth = AuthService(session)
        auditor_token = auth.create_token_for_user(auditor)
        engineer_token = auth.create_token_for_user(engineer)
        yield session, auditor_token, engineer_token

    await engine.dispose()


@pytest.mark.asyncio
async def test_audit_stats_counts_beyond_200_and_export_formats(
    audit_export_env: tuple[AsyncSession, str, str],
) -> None:
    """Verify /audit/stats counts all 210 events and /audit/export returns valid digests."""
    session, auditor_token, engineer_token = audit_export_env

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            auditor_headers = {"Authorization": f"Bearer {auditor_token}"}
            eng_headers = {"Authorization": f"Bearer {engineer_token}"}

            # 1. Engineer cannot access stats or export
            forbidden_stats = await client.get("/api/v1/audit/stats", headers=eng_headers)
            assert forbidden_stats.status_code == 403
            forbidden_export = await client.get("/api/v1/audit/export", headers=eng_headers)
            assert forbidden_export.status_code == 403

            # 2. Auditor gets exact counts across all 210 records
            stats_resp = await client.get("/api/v1/audit/stats", headers=auditor_headers)
            assert stats_resp.status_code == 200
            stats = stats_resp.json()
            assert stats["totalEvents"] == 210
            assert stats["securityMutations"] == 3
            assert stats["approvalsRecorded"] == 2
            assert stats["tamperProofChainValid"] is True

            # 3. Export filtered JSONL with SHA-256 verification
            jsonl_resp = await client.get(
                "/api/v1/audit/export?format=jsonl&action=APPROVE",
                headers=auditor_headers,
            )
            assert jsonl_resp.status_code == 200
            digest_jsonl = jsonl_resp.headers.get("X-Audit-Export-SHA256")
            assert digest_jsonl == hashlib.sha256(jsonl_resp.content).hexdigest()
            lines = [json.loads(line) for line in jsonl_resp.text.strip().splitlines()]
            assert len(lines) == 2
            assert all(row["action"] == "APPROVE" for row in lines)

            # 4. Export filtered CSV with SHA-256 verification
            csv_resp = await client.get(
                "/api/v1/audit/export?format=csv&action=PERMISSION_CHANGE",
                headers=auditor_headers,
            )
            assert csv_resp.status_code == 200
            digest_csv = csv_resp.headers.get("X-Audit-Export-SHA256")
            assert digest_csv == hashlib.sha256(csv_resp.content).hexdigest()
            rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
            assert len(rows) == 3
            assert all(row["action"] == "PERMISSION_CHANGE" for row in rows)
    finally:
        app.dependency_overrides.clear()
