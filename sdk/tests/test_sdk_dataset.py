"""Unit tests for SDK dataset and synthetic data methods."""

import json
import uuid

import httpx
import provenance_hub
from provenance_hub.client import ProvenanceHubClient


def test_sdk_dataset_methods_with_mock_client(tmp_path):
    project_id = uuid.uuid4()
    dataset_id = uuid.uuid4()
    version_id = uuid.uuid4()
    model_version_id = uuid.uuid4()

    def mock_transport_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        method = request.method

        if method == "POST" and "/api/v1/datasets" in url and "versions" not in url:
            data = json.loads(request.content)
            return httpx.Response(
                201,
                json={
                    "id": str(dataset_id),
                    "project_id": str(project_id),
                    "name": data["name"],
                    "format": data["format"],
                    "description": data.get("description"),
                    "created_by": str(uuid.uuid4()),
                    "created_at": "2026-09-09T12:00:00Z",
                    "updated_at": "2026-09-09T12:00:00Z",
                },
            )

        if method == "POST" and f"/api/v1/datasets/{dataset_id}/versions/upload-url" in url:
            data = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "upload_url": f"http://mock-s3/datasets/{data['filename']}?sig=123",
                    "storage_uri": f"s3://datasets/test/{data['version_tag']}/{data['filename']}",
                    "bucket": "datasets",
                    "key": f"test/{data['version_tag']}/{data['filename']}",
                    "expires_in": 3600,
                },
            )

        if method == "POST" and f"/api/v1/datasets/{dataset_id}/versions/upload" in url:
            return httpx.Response(
                201,
                json={
                    "id": str(version_id),
                    "dataset_id": str(dataset_id),
                    "version_tag": "1.0.0",
                    "storage_uri": "s3://datasets/test/1.0.0/sample.jsonl",
                    "checksum_sha256": "a" * 64,
                    "size_bytes": 1024,
                    "record_count": 50,
                    "source_model_version_id": str(model_version_id),
                    "generation_run_id": None,
                    "lakefs_repo": None,
                    "lakefs_branch": None,
                    "lakefs_commit_id": None,
                    "lifecycle_state": "REGISTERED",
                    "is_frozen": False,
                    "metadata": {"generator": "vLLM-Qwen"},
                    "created_by": str(uuid.uuid4()),
                    "created_at": "2026-09-09T12:00:00Z",
                },
            )

        if method == "GET" and f"/api/v1/dataset-versions/{version_id}/download-url" in url:
            return httpx.Response(
                200,
                json={
                    "download_url": "http://mock-s3/download?sig=xyz",
                    "storage_uri": "s3://datasets/test/1.0.0/sample.jsonl",
                    "filename": "sample.jsonl",
                    "expires_in": 3600,
                },
            )

        if method == "GET" and f"/api/v1/dataset-versions/{version_id}/preview" in url:
            return httpx.Response(
                200,
                json={
                    "format": "jsonl",
                    "columns": ["prompt", "response"],
                    "row_count_previewed": 2,
                    "sample_records": [
                        {"prompt": "سلام", "response": "درود!"},
                        {"prompt": "تست", "response": "پاسخ تست"},
                    ],
                },
            )

        return httpx.Response(404, json={"detail": "Not found"})

    transport = httpx.MockTransport(mock_transport_handler)
    mock_http_client = httpx.Client(transport=transport)

    client = ProvenanceHubClient(
        api_url="http://test-api",
        auth_token="test_token",
        http_client=mock_http_client,
    )

    # 1. Test register_dataset
    ds = client.register_dataset(project_id=project_id, name="persian-synthetic", format="jsonl")
    assert ds["id"] == str(dataset_id)
    assert ds["name"] == "persian-synthetic"

    # 2. Test get_dataset_upload_url
    upload_url_info = client.get_dataset_upload_url(
        dataset_id=dataset_id,
        version_tag="1.0.0",
        filename="data.parquet",
    )
    assert "upload_url" in upload_url_info
    assert upload_url_info["bucket"] == "datasets"

    # 3. Test upload_dataset_file
    sample_file = tmp_path / "sample.jsonl"
    sample_file.write_text('{"prompt": "hi", "response": "hello"}\n')

    ver = client.upload_dataset_file(
        dataset_id=dataset_id,
        version_tag="1.0.0",
        file_path=str(sample_file),
        record_count=50,
        source_model_version_id=model_version_id,
        metadata={"generator": "vLLM-Qwen"},
    )
    assert ver["id"] == str(version_id)
    assert ver["source_model_version_id"] == str(model_version_id)

    # 4. Test download_url
    dl_info = client.get_dataset_download_url(version_id)
    assert dl_info["download_url"] == "http://mock-s3/download?sig=xyz"

    # 5. Test preview
    preview = client.get_dataset_preview(version_id)
    assert preview["row_count_previewed"] == 2
    assert "prompt" in preview["columns"]

    # 6. Test top-level package helper
    provenance_hub.set_default_client(client)
    ds_top = provenance_hub.register_dataset(project_id=project_id, name="synthetic-top", format="jsonl")
    assert ds_top["id"] == str(dataset_id)

    published = provenance_hub.publish_dataset(
        dataset_id=dataset_id,
        version_tag="1.0.0",
        file_path=str(sample_file),
        source_model_version_id=model_version_id,
    )
    assert published["id"] == str(version_id)
