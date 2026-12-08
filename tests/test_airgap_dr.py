"""Comprehensive automated test suite for Backup, Disaster Recovery & Air-Gap Validation.

Validates:
- TESTS.md (Section 16: Security Boundary Air-Gap Test)
- Cryptographic SHA-256 snapshot manifest creation and tamper detection
- Database entity export and foreign-key ordered disaster recovery restoration
- Admin backup & air-gap diagnostic API endpoints with RBAC enforcement
- Kubernetes Helm backup CronJob and PVC templates
"""

import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from scripts.verify_airgap import (
    check_forbidden_domains,
    check_helm_air_gap_configuration,
    check_network_policy_egress_isolation,
)
from scripts.verify_airgap import (
    main as verify_airgap_main,
)
from services.platform_api.src.models.base import Base
from services.platform_api.src.models.dataset import Dataset
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.model import Model
from services.platform_api.src.models.project import Project
from services.platform_api.src.models.team import Team
from services.platform_api.src.models.user import User
from services.platform_api.src.services.backup_service import BackupService


@pytest.fixture
async def async_test_session():
    """In-memory SQLite async session initialized with platform schema."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with session_factory() as session:
        yield session

    await engine.dispose()


class TestAirGapSecurityBoundary:
    """Validates TESTS.md Section 16: Air-Gap isolation with zero public internet dependencies."""

    def test_zero_prohibited_external_domains(self):
        violations = check_forbidden_domains()
        assert violations == [], (
            f"Found unauthorized external domain references in runtime code: {violations}"
        )

    def test_helm_air_gap_flags_enforced(self):
        errors = check_helm_air_gap_configuration()
        assert errors == [], f"Helm air-gap configuration errors: {errors}"

    def test_network_policy_drops_public_egress(self):
        errors = check_network_policy_egress_isolation()
        assert errors == [], f"NetworkPolicy egress boundary errors: {errors}"

    def test_verify_airgap_script_entrypoint(self):
        exit_code = verify_airgap_main()
        assert exit_code == 0, "scripts/verify_airgap.py must return exit code 0"


class TestBackupService:
    """Validates BackupService snapshot creation, SHA-256 verification, and restoration."""

    @pytest.mark.asyncio
    async def test_backup_create_and_verify_roundtrip(self, async_test_session: AsyncSession):
        with tempfile.TemporaryDirectory() as tmpdir:
            backup_root = Path(tmpdir)

            # 1. Seed database with entities
            user = User(
                id=uuid.uuid4(),
                username="dr_admin",
                email="dr@provenancehub.local",
                full_name="DR Admin",
                role=UserRole.ADMIN,
            )
            team = Team(id=uuid.uuid4(), name="Core ML Team", description="Core ML")
            project = Project(
                id=uuid.uuid4(),
                name="Persian LLM",
                team_id=team.id,
                created_by=user.id,
            )
            model = Model(
                id=uuid.uuid4(),
                name="Dorren-7B",
                project_id=project.id,
                framework="PyTorch",
                architecture="LLaMA-3",
                owner_id=user.id,
                description="Persian 7B",
            )
            dataset = Dataset(
                id=uuid.uuid4(),
                name="Farsi-Instruct",
                project_id=project.id,
                format="parquet",
                created_by=user.id,
            )

            async_test_session.add_all([user, team, project, model, dataset])
            await async_test_session.commit()

            # 2. Create backup snapshot
            backup_service = BackupService(session=async_test_session, backup_root=backup_root)
            result = await backup_service.create_backup(components=["database"])

            backup_path = Path(result["backup_path"])
            assert backup_path.is_dir()
            manifest_file = backup_path / "backup_manifest.json"
            assert manifest_file.is_file()

            # Verify manifest content
            with open(manifest_file, encoding="utf-8") as f:
                manifest = json.load(f)
            assert manifest["is_air_gapped"] is True
            assert manifest["statistics"]["tables"]["users"] == 1
            assert manifest["statistics"]["tables"]["models"] == 1

            # 3. Verify archive integrity
            verification = backup_service.verify_backup(backup_path)
            assert verification["is_valid"] is True
            assert verification["verified_files_count"] >= 1
            assert verification["corrupted_files"] == []

            # 4. Tamper detection: modify one byte in export file
            db_export_file = backup_path / "database_export.json"
            original_content = db_export_file.read_text(encoding="utf-8")
            db_export_file.write_text(original_content + "\n", encoding="utf-8")

            tampered_verification = backup_service.verify_backup(backup_path)
            assert tampered_verification["is_valid"] is False
            assert len(tampered_verification["corrupted_files"]) == 1
            assert tampered_verification["corrupted_files"][0]["file"] == "database_export.json"

            # Revert tampering
            db_export_file.write_text(original_content, encoding="utf-8")

            # 5. Simulate disaster: delete records
            await async_test_session.delete(model)
            await async_test_session.commit()

            check_deleted = await async_test_session.get(Model, model.id)
            assert check_deleted is None

            # 6. Restore from backup
            restore_result = await backup_service.restore_backup(backup_path, dry_run=False)
            assert restore_result["status"] == "restored"
            assert restore_result["restored_tables"]["models"] == 1

            # Verify restored entity
            restored_model = await async_test_session.get(Model, model.id)
            assert restored_model is not None
            assert restored_model.name == "Dorren-7B"

    @pytest.mark.asyncio
    async def test_backup_pruning(self, async_test_session: AsyncSession):
        with tempfile.TemporaryDirectory() as tmpdir:
            backup_root = Path(tmpdir)
            backup_service = BackupService(session=async_test_session, backup_root=backup_root)

            # Create backup
            result = await backup_service.create_backup(components=["database"])
            backup_path = Path(result["backup_path"])

            # Overwrite manifest date to 40 days ago
            manifest_file = backup_path / "backup_manifest.json"
            with open(manifest_file, encoding="utf-8") as f:
                manifest = json.load(f)
            manifest["created_at"] = "2024-01-01T00:00:00+00:00"
            with open(manifest_file, "w", encoding="utf-8") as f:
                json.dump(manifest, f)

            # Prune with 30-day retention
            pruned = backup_service.prune_backups(retention_days=30)
            assert len(pruned) == 1
            assert not backup_path.exists()


class TestAdminEndpoints:
    """Validates Admin API endpoints for backup and air-gap diagnostics."""

    @pytest.mark.asyncio
    async def test_airgap_status_endpoint(self, async_test_session: AsyncSession):
        from fastapi.testclient import TestClient

        from services.platform_api.src.api.deps import get_db_session
        from services.platform_api.src.main import app

        admin_id = uuid.uuid4()
        admin_user = User(
            id=admin_id,
            username="sec_admin",
            email="secadmin@provenancehub.local",
            full_name="Security Admin",
            role=UserRole.ADMIN,
        )
        async_test_session.add(admin_user)
        await async_test_session.commit()

        app.dependency_overrides[get_db_session] = lambda: async_test_session

        with TestClient(app) as client:
            resp = client.get(
                "/api/v1/admin/airgap/status",
                headers={"X-User-ID": str(admin_id)},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["is_air_gapped"] is True
            assert data["external_egress_enforced"] is True
            assert "registry.provenancehub.local" in data["image_registry"]

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_non_admin_forbidden(self, async_test_session: AsyncSession):
        from fastapi.testclient import TestClient

        from services.platform_api.src.api.deps import get_db_session
        from services.platform_api.src.main import app

        viewer_id = uuid.uuid4()
        viewer_user = User(
            id=viewer_id,
            username="regular_viewer",
            email="viewer@provenancehub.local",
            full_name="Regular Viewer",
            role=UserRole.VIEWER,
        )
        async_test_session.add(viewer_user)
        await async_test_session.commit()

        app.dependency_overrides[get_db_session] = lambda: async_test_session

        with TestClient(app) as client:
            resp = client.get(
                "/api/v1/admin/airgap/status",
                headers={"X-User-ID": str(viewer_id)},
            )
            assert resp.status_code == 403

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_admin_backup_lifecycle(self, async_test_session: AsyncSession):
        from fastapi.testclient import TestClient

        from services.platform_api.src.api.deps import get_backup_service, get_db_session
        from services.platform_api.src.main import app

        admin_id = uuid.uuid4()
        admin_user = User(
            id=admin_id,
            username="backup_admin",
            email="backupadmin@provenancehub.local",
            full_name="Backup Admin",
            role=UserRole.ADMIN,
        )
        async_test_session.add(admin_user)
        await async_test_session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            test_backup_service = BackupService(
                session=async_test_session,
                backup_root=Path(tmpdir),
            )

            app.dependency_overrides[get_db_session] = lambda: async_test_session
            app.dependency_overrides[get_backup_service] = lambda: test_backup_service

            with TestClient(app) as client:
                # 1. Create on-demand backup
                create_resp = client.post(
                    "/api/v1/admin/backups",
                    json={"components": ["database"]},
                    headers={"X-User-ID": str(admin_id)},
                )
                assert create_resp.status_code == 201
                backup_data = create_resp.json()
                backup_id = backup_data["backup_id"]
                assert backup_id.startswith("backup_")

                # 2. List backups
                list_resp = client.get(
                    "/api/v1/admin/backups",
                    headers={"X-User-ID": str(admin_id)},
                )
                assert list_resp.status_code == 200
                backups_list = list_resp.json()
                assert len(backups_list) == 1
                assert backups_list[0]["backup_id"] == backup_id

                # 3. Verify backup
                verify_resp = client.post(
                    f"/api/v1/admin/backups/{backup_id}/verify",
                    headers={"X-User-ID": str(admin_id)},
                )
                assert verify_resp.status_code == 200
                verify_data = verify_resp.json()
                assert verify_data["is_valid"] is True
                assert verify_data["corrupted_files"] == []

                # 4. Verify non-existent backup 404
                verify_404 = client.post(
                    "/api/v1/admin/backups/nonexistent-backup-id/verify",
                    headers={"X-User-ID": str(admin_id)},
                )
                assert verify_404.status_code == 404

            app.dependency_overrides.clear()


class TestHelmBackupManifests:
    """Validates Helm templates for scheduled backups."""

    def test_backup_cronjob_template(self):
        cron_file = (
            Path(__file__).resolve().parent.parent
            / "infrastructure"
            / "helm"
            / "provenance-hub"
            / "templates"
            / "cronjob-backup.yaml"
        )
        assert cron_file.is_file()
        content = cron_file.read_text()
        assert "kind: CronJob" in content
        assert "scripts/backup.py" in content
        assert "backup-volume" in content
        assert "runAsNonRoot: true" in content

    def test_backup_pvc_template(self):
        pvc_file = (
            Path(__file__).resolve().parent.parent
            / "infrastructure"
            / "helm"
            / "provenance-hub"
            / "templates"
            / "pvc-backup.yaml"
        )
        assert pvc_file.is_file()
        content = pvc_file.read_text()
        assert "kind: PersistentVolumeClaim" in content
        assert "backup-pvc" in content


class TestCLIScripts:
    """Validates command-line utility entrypoints."""

    def test_backup_cli_help(self):
        root = Path(__file__).resolve().parent.parent
        res = subprocess.run(
            [sys.executable, str(root / "scripts" / "backup.py"), "--help"],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0
        assert "ProvenanceHub Backup CLI Utility" in res.stdout

    def test_restore_cli_help(self):
        root = Path(__file__).resolve().parent.parent
        res = subprocess.run(
            [sys.executable, str(root / "scripts" / "restore.py"), "--help"],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0
        assert "ProvenanceHub Disaster Recovery Restore Utility" in res.stdout
