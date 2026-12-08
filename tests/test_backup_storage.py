"""Storage backup must be complete, paginated, and fail visibly on transfer errors."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from services.platform_api.src.services.backup_service import BackupService


def storage_client_with_two_pages():
    client = MagicMock()

    def pages(*, Bucket):
        if Bucket != "platform-artifacts":
            return iter([{"Contents": []}])
        return iter(
            [
                {"Contents": [{"Key": "first.bin", "Size": 3}]},
                {"Contents": [{"Key": "nested/second.bin", "Size": 3}]},
            ]
        )

    client.get_paginator.return_value.paginate.side_effect = pages

    def download(_bucket, key, filename):
        Path(filename).write_bytes(b"one" if key == "first.bin" else b"two")

    client.download_file.side_effect = download
    return client


@pytest.mark.asyncio
async def test_storage_backup_reads_every_page_and_verifies(tmp_path):
    client = storage_client_with_two_pages()
    service = BackupService(storage_service=SimpleNamespace(client=client), backup_root=tmp_path)
    result = await service.create_backup(components=["storage"])
    assert result["statistics"]["objects_count"] == 2
    assert service.verify_backup(Path(result["backup_path"]))["is_valid"]
    assert client.download_file.call_count == 2


@pytest.mark.asyncio
async def test_storage_backup_transfer_failure_does_not_report_success(tmp_path):
    client = storage_client_with_two_pages()
    client.download_file.side_effect = RuntimeError("transfer failed")
    service = BackupService(storage_service=SimpleNamespace(client=client), backup_root=tmp_path)
    with pytest.raises(RuntimeError, match="transfer failed"):
        await service.create_backup(components=["storage"])
    assert service.list_backups() == []


@pytest.mark.asyncio
async def test_storage_restore_transfer_failure_does_not_report_success(tmp_path):
    client = storage_client_with_two_pages()
    service = BackupService(storage_service=SimpleNamespace(client=client), backup_root=tmp_path)
    result = await service.create_backup(components=["storage"])
    client.upload_file.side_effect = RuntimeError("restore failed")
    with pytest.raises(RuntimeError, match="restore failed"):
        await service.restore_backup(Path(result["backup_path"]))


@pytest.mark.asyncio
async def test_backup_rejects_missing_requested_backend(tmp_path):
    service = BackupService(backup_root=tmp_path)
    with pytest.raises(ValueError, match="Storage backup requested"):
        await service.create_backup(components=["storage"])
