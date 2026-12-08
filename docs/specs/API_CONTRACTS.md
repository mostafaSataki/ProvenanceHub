# Platform REST API Specification
## Version 1.0 (Core Metadata & Governance)

**Base URL:** `/api/v1`
**Content-Type:** `application/json`
**Standard Headers:**
- `X-Request-ID`: UUID string for distributed tracing
- `Authorization`: `Bearer <token>` (or mock dev auth)

---

# 1. Standard Error Envelope

All non-2xx responses adhere to RFC 7807 (Problem Details):

```json
{
  "type": "https://errors.platform.internal/RESOURCE_NOT_FOUND",
  "title": "Resource Not Found",
  "status": 404,
  "detail": "ModelVersion with ID 3fa85f64-5717-4562-b3fc-2c963f66afa6 does not exist.",
  "instance": "/api/v1/model-versions/3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "request_id": "c1f760e1-0610-4180-a6e5-472e399587a8",
  "invalid_params": []
}
```

---

# 2. Models & Versions

## 2.1 Register Model
- **Endpoint:** `POST /api/v1/models`
- **Request Body:**
```json
{
  "project_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "name": "qwen2.5-coder-persian",
  "description": "Persian fine-tuned coding LLM",
  "framework": "PyTorch",
  "architecture": "Qwen2ForCausalLM",
  "parameter_count": 7000000000
}
```
- **Response `201 Created`:**
```json
{
  "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "project_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "name": "qwen2.5-coder-persian",
  "description": "Persian fine-tuned coding LLM",
  "framework": "PyTorch",
  "architecture": "Qwen2ForCausalLM",
  "parameter_count": 7000000000,
  "owner_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "created_at": "2026-09-07T06:00:00Z",
  "updated_at": "2026-09-07T06:00:00Z"
}
```

## 2.2 List Models
- **Endpoint:** `GET /api/v1/models?project_id={id}&limit=50&offset=0`
- **Response `200 OK`:**
```json
{
  "items": [
    {
      "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
      "project_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "name": "qwen2.5-coder-persian",
      "framework": "PyTorch",
      "architecture": "Qwen2ForCausalLM",
      "created_at": "2026-09-07T06:00:00Z"
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

## 2.3 Create Model Version
- **Endpoint:** `POST /api/v1/models/{id}/versions`
- **Request Body:**
```json
{
  "version_tag": "1.0.0",
  "training_run_id": "e9b28fb3-e6bb-4b71-9ec7-c0e819b5bfef",
  "base_model_version_id": null,
  "quantization": "none",
  "storage_uri": "s3://official-models/qwen2.5-coder-persian/v1.0.0/",
  "weights_checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "size_bytes": 14500000000,
  "metadata": {
    "context_window": 32768,
    "tokenizer_version": "1.0"
  }
}
```
- **Response `201 Created`:**
```json
{
  "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "model_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "version_tag": "1.0.0",
  "training_run_id": "e9b28fb3-e6bb-4b71-9ec7-c0e819b5bfef",
  "base_model_version_id": null,
  "quantization": "none",
  "storage_uri": "s3://official-models/qwen2.5-coder-persian/v1.0.0/",
  "weights_checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "size_bytes": 14500000000,
  "lifecycle_state": "DRAFT",
  "is_frozen": false,
  "created_at": "2026-09-07T06:10:00Z"
}
```

## 2.4 Transition Model Version State
- **Endpoint:** `PATCH /api/v1/model-versions/{id}/state`
- **Request Body:**
```json
{
  "target_state": "TRAINED",
  "reason": "Training job finished and checkpoint weights verified."
}
```
- **Response `200 OK`:**
```json
{
  "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "lifecycle_state": "TRAINED",
  "updated_at": "2026-09-07T06:15:00Z"
}
```

---

# 3. Datasets & Versions

## 3.1 Register Dataset
- **Endpoint:** `POST /api/v1/datasets`
- **Request Body:**
```json
{
  "project_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "name": "persian-it-qa-corpus",
  "description": "Persian IT domain Q&A instruction tuning dataset",
  "format": "parquet"
}
```
- **Response `201 Created`:**
```json
{
  "id": "5fa23d11-5717-4562-b3fc-2c963f66a001",
  "project_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "name": "persian-it-qa-corpus",
  "format": "parquet",
  "created_at": "2026-09-07T06:00:00Z"
}
```

## 3.2 Create Dataset Version
- **Endpoint:** `POST /api/v1/datasets/{id}/versions`
- **Request Body:**
```json
{
  "version_tag": "v1.0.0",
  "storage_uri": "s3://datasets/persian-it-qa-corpus/v1.0.0/data.parquet",
  "checksum_sha256": "4a5a544c4569082260ff0d4e98f04132439a3f3b9c7c25145ec77ad709a36750",
  "size_bytes": 524288000,
  "record_count": 1250000,
  "lakefs_repo": "datasets",
  "lakefs_branch": "main",
  "lakefs_commit_id": "c1f760e106104180a6e5472e399587a812345678",
  "metadata": {
    "source_language": "fa",
    "license": "Internal Enterprise"
  }
}
```
- **Response `201 Created`:**
```json
{
  "id": "1fa12345-5717-4562-b3fc-2c963f66a099",
  "dataset_id": "5fa23d11-5717-4562-b3fc-2c963f66a001",
  "version_tag": "v1.0.0",
  "checksum_sha256": "4a5a544c4569082260ff0d4e98f04132439a3f3b9c7c25145ec77ad709a36750",
  "size_bytes": 524288000,
  "record_count": 1250000,
  "lifecycle_state": "REGISTERED",
  "is_frozen": false,
  "created_at": "2026-09-07T06:05:00Z"
}
```

---

# 4. Training Runs

## 4.1 Register Training Run
- **Endpoint:** `POST /api/v1/runs`
- **Request Body:**
```json
{
  "experiment_id": "4fa85f64-5717-4562-b3fc-2c963f66af99",
  "run_name": "qwen2.5-lora-run-01",
  "mlflow_run_id": "mlflow-run-abc-12345",
  "dataset_version_id": "1fa12345-5717-4562-b3fc-2c963f66a099",
  "base_model_version_id": null,
  "git_repo_url": "git://gitlab.internal/ai/training-pipelines.git",
  "git_commit_hash": "a1b2c3d4e5f678901234567890abcdef12345678",
  "git_branch": "main",
  "training_config": {
    "batch_size": 16,
    "learning_rate": 0.0002,
    "epochs": 3,
    "lora_r": 16,
    "lora_alpha": 32
  },
  "hardware_info": {
    "gpu_model": "NVIDIA H100 SXM5 80GB",
    "gpu_count": 4,
    "cuda_version": "12.4"
  }
}
```
- **Response `201 Created`:**
```json
{
  "id": "e9b28fb3-e6bb-4b71-9ec7-c0e819b5bfef",
  "experiment_id": "4fa85f64-5717-4562-b3fc-2c963f66af99",
  "run_name": "qwen2.5-lora-run-01",
  "status": "RUNNING",
  "mlflow_run_id": "mlflow-run-abc-12345",
  "started_at": "2026-09-07T06:10:00Z"
}
```

---

# 5. Evaluations & Quality Gates

## 5.1 Attach Evaluation Result
- **Endpoint:** `POST /api/v1/evaluations`
- **Request Body:**
```json
{
  "model_version_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "eval_dataset_version_id": "1fa12345-5717-4562-b3fc-2c963f66a099",
  "eval_type": "benchmark_qa",
  "metrics": {
    "accuracy": 0.942,
    "f1": 0.915,
    "hallucination_rate": 0.021
  },
  "thresholds": {
    "min_accuracy": 0.900,
    "max_hallucination_rate": 0.050
  },
  "status": "PASSED",
  "report_artifact_uri": "s3://evaluations/qwen2.5-persian/v1.0.0/eval_report.json"
}
```
- **Response `201 Created`:**
```json
{
  "id": "2fa85f64-5717-4562-b3fc-2c963f66a555",
  "model_version_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "status": "PASSED",
  "created_at": "2026-09-07T07:00:00Z"
}
```

---

# 6. Approvals & Promotion

## 6.1 Request Approval
- **Endpoint:** `POST /api/v1/approvals`
- **Request Body:**
```json
{
  "model_version_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "notes": "All benchmark evaluations passed. Ready for production promotion."
}
```
- **Response `201 Created`:**
```json
{
  "id": "3ba85f64-5717-4562-b3fc-2c963f66a777",
  "model_version_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "decision": "PENDING",
  "created_at": "2026-09-07T07:05:00Z"
}
```

## 6.2 Decide Approval (Authorized Approver Only)
- **Endpoint:** `POST /api/v1/approvals/{id}/decision`
- **Request Body:**
```json
{
  "decision": "APPROVED",
  "decision_notes": "Compliance and accuracy benchmarks verified by ML Governance Lead."
}
```
- **Response `200 OK`:**
```json
{
  "id": "3ba85f64-5717-4562-b3fc-2c963f66a777",
  "decision": "APPROVED",
  "approver_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "decided_at": "2026-09-07T07:15:00Z"
}
```

---

# 7. Lineage Graph

## 7.1 Query Complete Model Lineage
- **Endpoint:** `GET /api/v1/models/{model_id}/versions/{version_id}/lineage`
- **Response `200 OK`:**
```json
{
  "model_version": {
    "id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "version_tag": "1.0.0",
    "weights_checksum_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "storage_uri": "s3://official-models/qwen2.5-coder-persian/v1.0.0/",
    "lifecycle_state": "APPROVED"
  },
  "training_run": {
    "id": "e9b28fb3-e6bb-4b71-9ec7-c0e819b5bfef",
    "mlflow_run_id": "mlflow-run-abc-12345",
    "git_commit_hash": "a1b2c3d4e5f678901234567890abcdef12345678",
    "git_repo_url": "git://gitlab.internal/ai/training-pipelines.git",
    "training_config": {
      "batch_size": 16,
      "learning_rate": 0.0002
    }
  },
  "dataset_version": {
    "id": "1fa12345-5717-4562-b3fc-2c963f66a099",
    "version_tag": "v1.0.0",
    "lakefs_commit_id": "c1f760e106104180a6e5472e399587a812345678",
    "checksum_sha256": "4a5a544c4569082260ff0d4e98f04132439a3f3b9c7c25145ec77ad709a36750"
  },
  "evaluations": [
    {
      "id": "2fa85f64-5717-4562-b3fc-2c963f66a555",
      "eval_type": "benchmark_qa",
      "status": "PASSED",
      "metrics": { "accuracy": 0.942 }
    }
  ],
  "approval": {
    "id": "3ba85f64-5717-4562-b3fc-2c963f66a777",
    "decision": "APPROVED",
    "approver_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "decided_at": "2026-09-07T07:15:00Z"
  }
}
```
