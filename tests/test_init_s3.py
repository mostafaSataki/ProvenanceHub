"""Unit tests for infrastructure/docker/init-s3.py idempotent bootstrap script."""

import importlib.util
import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

# Import module under test
sys.path.insert(0, os.path.abspath("infrastructure/docker"))

spec = importlib.util.spec_from_file_location("init_s3", "infrastructure/docker/init-s3.py")
init_s3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(init_s3)


def test_missing_credentials_fails_immediately():
    """Verify script exits with code 1 immediately if credentials are not provided."""
    with patch.dict(os.environ, {"S3_ACCESS_KEY_ID": "", "S3_SECRET_ACCESS_KEY": ""}, clear=True):
        code = init_s3.run_init()
        assert code == 1


def test_first_run_creates_all_buckets():
    """Verify first run: HEAD returns 404, create_bucket is called for each bucket, verifies after."""
    env = {
        "S3_ENDPOINT_URL": "http://rustfs:9000",
        "S3_ACCESS_KEY_ID": "testuser",
        "S3_SECRET_ACCESS_KEY": "testsecret",
        "S3_BUCKETS": "bucket-a,bucket-b",
        "S3_REGION": "us-east-1",
        "S3_INIT_MAX_RETRIES": "2",
        "S3_INIT_RETRY_INTERVAL": "0.01",
    }

    mock_client = MagicMock()
    # list_buckets succeeds for wait_for_endpoint
    mock_client.list_buckets.return_value = {"Buckets": []}

    # head_bucket raises 404 initially, then succeeds upon verification
    head_responses = [
        ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadBucket"),
        {},  # verification head succeeds
        ClientError({"Error": {"Code": "NoSuchBucket", "Message": "Not Found"}}, "HeadBucket"),
        {},  # verification head succeeds
    ]
    mock_client.head_bucket.side_effect = head_responses

    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(init_s3, "create_s3_client", return_value=mock_client),
    ):
        code = init_s3.run_init()
        assert code == 0
        assert mock_client.create_bucket.call_count == 2
        mock_client.create_bucket.assert_any_call(Bucket="bucket-a")
        mock_client.create_bucket.assert_any_call(Bucket="bucket-b")


def test_rerun_idempotency_buckets_already_exist():
    """Verify rerun: HEAD returns 200 (bucket exists), create_bucket is never called."""
    env = {
        "S3_ENDPOINT_URL": "http://rustfs:9000",
        "S3_ACCESS_KEY_ID": "testuser",
        "S3_SECRET_ACCESS_KEY": "testsecret",
        "S3_BUCKETS": "bucket-a,bucket-b",
        "S3_REGION": "us-east-1",
    }

    mock_client = MagicMock()
    mock_client.list_buckets.return_value = {"Buckets": []}
    mock_client.head_bucket.return_value = {}  # already exists

    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(init_s3, "create_s3_client", return_value=mock_client),
    ):
        code = init_s3.run_init()
        assert code == 0
        assert mock_client.create_bucket.call_count == 0


def test_wrong_credentials_fails_without_endless_retry():
    """Verify invalid credentials fail immediately on auth error without waiting for all retries."""
    env = {
        "S3_ENDPOINT_URL": "http://rustfs:9000",
        "S3_ACCESS_KEY_ID": "wronguser",
        "S3_SECRET_ACCESS_KEY": "wrongsecret",
        "S3_INIT_MAX_RETRIES": "10",
        "S3_INIT_RETRY_INTERVAL": "0.01",
    }

    mock_client = MagicMock()
    mock_client.list_buckets.side_effect = ClientError(
        {"Error": {"Code": "InvalidAccessKeyId", "Message": "The Access Key Id does not exist"}},
        "ListBuckets",
    )

    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(init_s3, "create_s3_client", return_value=mock_client),
    ):
        code = init_s3.run_init()
        assert code == 1
        # Should fail on first attempt, not retry 10 times
        assert mock_client.list_buckets.call_count == 1


def test_unavailable_endpoint_retries_and_fails():
    """Verify unavailable endpoint retries max_retries times then fails with code 1."""
    env = {
        "S3_ENDPOINT_URL": "http://unreachable-endpoint:9000",
        "S3_ACCESS_KEY_ID": "user",
        "S3_SECRET_ACCESS_KEY": "secret",
        "S3_INIT_MAX_RETRIES": "3",
        "S3_INIT_RETRY_INTERVAL": "0.01",
    }

    mock_client = MagicMock()
    mock_client.list_buckets.side_effect = EndpointConnectionError(
        endpoint_url="http://unreachable-endpoint:9000"
    )

    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(init_s3, "create_s3_client", return_value=mock_client),
    ):
        code = init_s3.run_init()
        assert code == 1
        assert mock_client.list_buckets.call_count == 3


def test_preexisting_incompatible_bucket_fails():
    """Verify that a 403 Forbidden on bucket HEAD is treated as an incompatible error, not recreated."""
    env = {
        "S3_ENDPOINT_URL": "http://rustfs:9000",
        "S3_ACCESS_KEY_ID": "user",
        "S3_SECRET_ACCESS_KEY": "secret",
        "S3_BUCKETS": "forbidden-bucket",
    }

    mock_client = MagicMock()
    mock_client.list_buckets.return_value = {"Buckets": []}
    mock_client.head_bucket.side_effect = ClientError(
        {"Error": {"Code": "403", "Message": "Forbidden"}},
        "HeadBucket",
    )

    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(init_s3, "create_s3_client", return_value=mock_client),
    ):
        code = init_s3.run_init()
        assert code == 1
        assert mock_client.create_bucket.call_count == 0


def test_region_location_constraint():
    """Verify non-us-east-1 region supplies LocationConstraint."""
    env = {
        "S3_ENDPOINT_URL": "http://rustfs:9000",
        "S3_ACCESS_KEY_ID": "user",
        "S3_SECRET_ACCESS_KEY": "secret",
        "S3_BUCKETS": "eu-bucket",
        "S3_REGION": "eu-central-1",
    }

    mock_client = MagicMock()
    mock_client.list_buckets.return_value = {"Buckets": []}
    mock_client.head_bucket.side_effect = [
        ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadBucket"),
        {},
    ]

    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(init_s3, "create_s3_client", return_value=mock_client),
    ):
        code = init_s3.run_init()
        assert code == 0
        mock_client.create_bucket.assert_called_once_with(
            Bucket="eu-bucket",
            CreateBucketConfiguration={"LocationConstraint": "eu-central-1"},
        )


def test_cors_is_added_when_absent_and_read_back():
    mock_client = MagicMock()
    mock_client.get_bucket_cors.side_effect = [
        ClientError({"Error": {"Code": "NoSuchCORSConfiguration"}}, "GetBucketCors"),
        {
            "CORSRules": [
                {
                    "AllowedOrigins": ["https://ui.internal"],
                    "AllowedMethods": ["GET", "PUT", "HEAD"],
                    "AllowedHeaders": ["*"],
                }
            ]
        },
    ]
    init_s3.ensure_cors(mock_client, "test-bucket", ["https://ui.internal"])
    mock_client.put_bucket_cors.assert_called_once()


def test_incompatible_existing_cors_is_not_overwritten():
    mock_client = MagicMock()
    mock_client.get_bucket_cors.return_value = {
        "CORSRules": [
            {
                "AllowedOrigins": ["https://other.internal"],
                "AllowedMethods": ["GET", "PUT", "HEAD"],
                "AllowedHeaders": ["*"],
            }
        ]
    }
    with pytest.raises(ValueError, match="incompatible CORS"):
        init_s3.ensure_cors(mock_client, "test-bucket", ["https://ui.internal"])
    mock_client.put_bucket_cors.assert_not_called()


def test_iam_provisioning_skipped_when_disabled():
    with patch("shutil.which", return_value="/bin/mc"), patch("subprocess.run") as mock_run:
        init_s3.ensure_iam_users_and_policies({"iam_enabled": False})
        mock_run.assert_not_called()


ENV_ROLES = {
    "PLATFORM_S3_ACCESS_KEY_ID": "platform_user",
    "PLATFORM_S3_SECRET_ACCESS_KEY": "platform_secret_123",
    "PUBLISHER_S3_ACCESS_KEY_ID": "publisher_user",
    "PUBLISHER_S3_SECRET_ACCESS_KEY": "publisher_secret_123",
    "MLFLOW_S3_ACCESS_KEY_ID": "mlflow_user",
    "MLFLOW_S3_SECRET_ACCESS_KEY": "mlflow_secret_123",
    "LAKEFS_S3_ACCESS_KEY_ID": "lakefs_user",
    "LAKEFS_S3_SECRET_ACCESS_KEY": "lakefs_secret_123",
    "BACKUP_S3_ACCESS_KEY_ID": "backup_user",
    "BACKUP_S3_SECRET_ACCESS_KEY": "backup_secret_123",
}


def test_iam_provisioning_calls_mc_when_enabled():
    def mock_subprocess(cmd, **kwargs):
        res = MagicMock(returncode=0, stderr="")
        if "policy" in cmd and "info" in cmd:
            policy_name = cmd[-1]
            pdoc = init_s3.STANDARD_POLICIES.get(policy_name, {})
            res.stdout = json.dumps({"policyInfo": {"Policy": {"policy": pdoc}}})
        else:
            res.stdout = "OK"
        return res

    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", side_effect=mock_subprocess) as mock_run,
        patch.dict(os.environ, ENV_ROLES, clear=False),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        init_s3.ensure_iam_users_and_policies(cfg)
        assert mock_run.called
        alias_call = mock_run.call_args_list[0]
        assert alias_call[0][0][:4] == ["/bin/mc", "alias", "set", "bootstrap-target"]



def test_iam_provisioning_missing_mc_fails_fatally():
    with patch("shutil.which", return_value=None):
        with pytest.raises(RuntimeError, match="mc command not found"):
            init_s3.ensure_iam_users_and_policies({"iam_enabled": True})


def test_iam_provisioning_policy_failure_fails_fatally():
    mock_alias = MagicMock(returncode=0)
    mock_info_missing = MagicMock(returncode=1, stdout="", stderr="error: policy does not exist")
    mock_create_fail = MagicMock(returncode=1, stderr="Invalid policy syntax", stdout="")
    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", side_effect=[
            mock_alias,
            mock_info_missing,
            mock_create_fail,
        ]),
        patch.dict(os.environ, ENV_ROLES, clear=False),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        with pytest.raises(RuntimeError, match="Failed to create/update IAM policy"):
            init_s3.ensure_iam_users_and_policies(cfg)


def test_iam_provisioning_missing_role_credentials_fails_fatally():
    """Missing any role credentials when IAM is enabled must fail fatally."""
    mock_alias = MagicMock(returncode=0)
    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", return_value=mock_alias),
        patch.dict(os.environ, {}, clear=True),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        with pytest.raises(RuntimeError, match="Missing required IAM credentials"):
            init_s3.ensure_iam_users_and_policies(cfg)


def test_iam_provisioning_duplicate_identity_fails_fatally():
    """Identical access keys between services or with root must fail fatally."""
    mock_alias = MagicMock(returncode=0)
    bad_roles = dict(ENV_ROLES)
    bad_roles["PUBLISHER_S3_ACCESS_KEY_ID"] = "platform_user"  # Duplicate of platform!
    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", return_value=mock_alias),
        patch.dict(os.environ, bad_roles, clear=True),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        with pytest.raises(RuntimeError, match="Identity separation violation"):
            init_s3.ensure_iam_users_and_policies(cfg)


def test_iam_policy_verification_missing_live_doc_fails_fatally():
    """If live document cannot be parsed or is missing after update, must fail fatally."""
    mock_alias = MagicMock(returncode=0)
    mock_info_missing = MagicMock(returncode=1, stdout="", stderr="error")
    mock_create_ok = MagicMock(returncode=0, stdout="Created", stderr="")
    mock_verify_empty = MagicMock(returncode=0, stdout="{}", stderr="")  # Empty doc
    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", side_effect=[
            mock_alias,
            mock_info_missing,
            mock_create_ok,
            mock_verify_empty,
        ]),
        patch.dict(os.environ, ENV_ROLES, clear=False),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        with pytest.raises(RuntimeError, match="verification failed: live document missing"):
            init_s3.ensure_iam_users_and_policies(cfg)


def test_iam_provisioning_rerun_idempotency_when_policies_match():
    """Rerun when policies already exist and match should succeed cleanly without creating policies."""
    import json
    mock_alias = MagicMock(returncode=0)
    info_mocks = []
    for pname, pdoc in init_s3.STANDARD_POLICIES.items():
        info_json = json.dumps({"policyInfo": {"Policy": {"policy": pdoc}}})
        info_mocks.append(MagicMock(returncode=0, stdout=info_json, stderr=""))
    mock_user_ok = MagicMock(returncode=0)
    mock_attach_ok = MagicMock(returncode=0)

    side_effects = [mock_alias] + info_mocks + [mock_user_ok] * 5 + [mock_attach_ok] * 5
    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", side_effect=side_effects) as mock_run,
        patch.dict(os.environ, ENV_ROLES, clear=False),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        init_s3.ensure_iam_users_and_policies(cfg)
        calls = [c[0][0] for c in mock_run.call_args_list]
        create_calls = [c for c in calls if "create" in c]
        assert len(create_calls) == 0


def test_iam_policy_content_diff_updates_and_verifies_policy():
    """When an existing policy has outdated content, it must be updated and verified."""
    import json
    mock_alias = MagicMock(returncode=0)
    outdated_json = json.dumps({"policyInfo": {"Policy": {"policy": {"Version": "2012-10-17", "Statement": []}}}})
    matching_json = lambda pdoc: json.dumps({"policyInfo": {"Policy": {"policy": pdoc}}})

    policies = list(init_s3.STANDARD_POLICIES.items())
    first_pname, first_pdoc = policies[0]

    calls_side_effects = [
        mock_alias,
        # Policy 1: info returns outdated
        MagicMock(returncode=0, stdout=outdated_json, stderr=""),
        # Policy 1: create updates it
        MagicMock(returncode=0, stdout="Created policy successfully", stderr=""),
        # Policy 1: verify returns new matching doc
        MagicMock(returncode=0, stdout=matching_json(first_pdoc), stderr=""),
    ]
    # Policies 2-5: info returns matching
    for pname, pdoc in policies[1:]:
        calls_side_effects.append(MagicMock(returncode=0, stdout=matching_json(pdoc), stderr=""))
    # 5 user add + 5 policy attach
    calls_side_effects.extend([MagicMock(returncode=0)] * 10)

    with (
        patch("shutil.which", return_value="/bin/mc"),
        patch("subprocess.run", side_effect=calls_side_effects) as mock_run,
        patch.dict(os.environ, ENV_ROLES, clear=False),
    ):
        cfg = {
            "endpoint_url": "http://rustfs:9000",
            "access_key": "rootuser",
            "secret_key": "rootsecret",
            "iam_enabled": True,
        }
        init_s3.ensure_iam_users_and_policies(cfg)
        calls = [c[0][0] for c in mock_run.call_args_list]
        create_calls = [c for c in calls if "create" in c]
        assert len(create_calls) == 1
        assert create_calls[0][6] == first_pname


