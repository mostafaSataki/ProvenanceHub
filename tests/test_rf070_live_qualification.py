"""Live qualification test suite for RF-070.

Verifies:
1. Presigned URLs & CORS Protocol (HTTP PUT/GET with Origin header, CORS preflight, expiration, unreachable-host prevention)
2. Multipart Upload & Abort/Resume (10 MiB multipart upload, part abort cleanup, resumable recovery)
3. lakeFS Commit Immutability, Branching & Retention Rules (Commit persistence, branch isolation, Retention/GC Rules API, repo deletion)
4. Real Backup & Isolated Disaster Recovery Restore (Cryptographic manifest, tamper detection, entity/artifact restoration)
5. Air-Gap Security Boundary & Egress Isolation (Forbidden domains check, Helm air-gap config, NetworkPolicy egress drop)
"""

import os

import pytest

from scripts.verify_rf070_qualification import (
    run_air_gap_qualification,
    run_backup_and_isolated_dr_restore_qualification,
    run_browser_presigned_and_cors_qualification,
    run_lakefs_commit_immutability_and_gc_qualification,
    run_multipart_and_abort_resume_qualification,
)

pytestmark = pytest.mark.live_storage


@pytest.fixture(scope="module")
def live_storage_env():
    endpoint = os.getenv("LIVE_STORAGE_ENDPOINT")
    access_key = os.getenv("LIVE_STORAGE_ACCESS_KEY")
    secret_key = os.getenv("LIVE_STORAGE_SECRET_KEY")

    if not endpoint or not access_key or not secret_key:
        msg = "LIVE_STORAGE_ENDPOINT, LIVE_STORAGE_ACCESS_KEY, and LIVE_STORAGE_SECRET_KEY required for live qualification"
        if os.getenv("LIVE_STORAGE_REQUIRED") == "1":
            pytest.fail(msg)
        pytest.skip(msg)

    public_endpoint = os.getenv("LIVE_STORAGE_PUBLIC_ENDPOINT", endpoint)
    allowed_origin = os.getenv("LIVE_STORAGE_UI_ORIGIN", "http://localhost:5173")
    lakefs_url = os.getenv("LAKEFS_ENDPOINT_URL", "http://localhost:8005")
    lakefs_access = os.getenv("LAKEFS_ACCESS_KEY_ID", "lakefs_access_key")
    lakefs_secret = os.getenv("LAKEFS_SECRET_ACCESS_KEY", "lakefs_secret_key")
    return {
        "endpoint": endpoint,
        "access_key": access_key,
        "secret_key": secret_key,
        "public_endpoint": public_endpoint,
        "allowed_origin": allowed_origin,
        "lakefs_url": lakefs_url,
        "lakefs_access": lakefs_access,
        "lakefs_secret": lakefs_secret,
    }


def test_rf070_live_browser_presigned_and_cors(live_storage_env):
    """Verify HTTP Presigned PUT/GET protocol, CORS preflight, expiration, and unreachable host prevention."""
    res = run_browser_presigned_and_cors_qualification(
        endpoint=live_storage_env["endpoint"],
        access_key=live_storage_env["access_key"],
        secret_key=live_storage_env["secret_key"],
        public_endpoint=live_storage_env["public_endpoint"],
        allowed_origin=live_storage_env["allowed_origin"],
    )
    assert res["status"] == "PASSED"


def test_rf070_live_multipart_and_abort_resume(live_storage_env):
    """Verify 10 MiB multipart upload, part abort cleanup, and resumable recovery."""
    res = run_multipart_and_abort_resume_qualification(
        endpoint=live_storage_env["endpoint"],
        access_key=live_storage_env["access_key"],
        secret_key=live_storage_env["secret_key"],
    )
    assert res["status"] == "PASSED"


def test_rf070_live_lakefs_commit_immutability_and_gc(live_storage_env):
    """Verify commit immutability, branch isolation, Retention Rules API, and repository cleanup."""
    res = run_lakefs_commit_immutability_and_gc_qualification(
        lakefs_url=live_storage_env["lakefs_url"],
        access_key=live_storage_env["lakefs_access"],
        secret_key=live_storage_env["lakefs_secret"],
    )
    assert res["status"] == "PASSED"


@pytest.mark.asyncio
async def test_rf070_live_backup_and_isolated_dr_restore():
    """Verify backup creation, cryptographic manifest, tamper detection, and entity restoration."""
    res = await run_backup_and_isolated_dr_restore_qualification()
    assert res["status"] == "PASSED"


def test_rf070_air_gap_boundary():
    """Verify zero prohibited external domains, Helm air-gap config, and NetworkPolicy egress isolation."""
    res = run_air_gap_qualification()
    assert res["status"] == "PASSED"
