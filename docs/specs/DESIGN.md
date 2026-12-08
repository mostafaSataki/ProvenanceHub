# Internal AI Platform
## System Design

**Version:** 1.1

---

# 1. Architecture

The system consists of the following logical layers:

```text
                    Internal AI Platform
                            |
              +-------------+-------------+
              |                           |
          Platform API                Web UI
              |
       +------+------+
       |             |
       v             v
    MLflow        lakeFS
       |             |
       +------+------+
              |
             MinIO (Superseded by RustFS)
              |
          PostgreSQL (Platform DB & Official Catalog)
              |
       Identity Provider
```

> **Superseding Note:** MinIO has been replaced by RustFS as the physical S3-compatible object storage layer (see [RUSTFS_RUNBOOK.md](RUSTFS_RUNBOOK.md)). All other architecture layers and responsibility boundaries remain unchanged.

---

# 2. Responsibility Boundaries

## MLflow

MLflow is authoritative for:

* experiments
* training runs
* parameters
* metrics
* training artifacts
* R&D model lifecycle

MLflow is NOT the official enterprise model catalog.

---

## lakeFS

lakeFS is authoritative for:

* dataset versions
* dataset commits
* dataset branches
* dataset snapshots

---

## MinIO / RustFS Object Storage

MinIO was the initial physical object-storage layer, now superseded by RustFS (see [RUSTFS_RUNBOOK.md](RUSTFS_RUNBOOK.md)). Standard S3 buckets remain unchanged:

```text
mlflow-artifacts/
datasets/
official-models/
evaluation/
platform-artifacts/
```

The exact bucket layout MUST be finalized during infrastructure implementation.

---

## Official Model Registry

The platform's native official model registry (backed by Platform PostgreSQL and the immutable `official-models` storage bucket) is authoritative for:

* approved models
* official model versions
* models exposed for organizational consumption

Unapproved experimental checkpoints SHOULD remain outside the official catalog.

---

## PostgreSQL

Platform PostgreSQL stores:

* approval records
* governance metadata
* asset mappings
* promotion records
* audit references
* platform-level relationships

It MUST NOT replace internal databases required by MLflow or lakeFS.

Each external component MAY have its own PostgreSQL database/schema according to its deployment requirements.

---

# 3. Platform Metadata Model

Core entities:

```text
User
Team
Project
Model
ModelVersion
Dataset
DatasetVersion
Experiment
TrainingRun
Evaluation
Approval
Promotion
Deployment
Artifact
AuditEvent
```

Relationships:

```text
Team
 |
 +-- Project
       |
       +-- Experiment
              |
              +-- TrainingRun
                     |
                     +-- DatasetVersion
                     |
                     +-- BaseModel
                     |
                     +-- ModelVersion
                            |
                            +-- Evaluation
                            |
                            +-- Approval
                            |
                            +-- Promotion
```

---

# 4. Model Lifecycle

```text
DRAFT
  |
TRAINED
  |
EVALUATED
  |
PENDING_APPROVAL
  |
  +----> REJECTED
  |
APPROVED
  |
RELEASED
  |
DEPLOYED
  |
DEPRECATED
```

Imported OCR models additionally support `DRAFT → EVALUATED` when a complete evaluation passes an explicit gate (see section 15). A benchmark with no gate leaves lifecycle state unchanged. Training is optional for this path; the TRAINED state is reserved for the existing training workflow.

Invalid lifecycle transitions MUST be rejected.

---

# 5. Dataset Lifecycle

```text
REGISTERED
    |
VERSIONED
    |
VALIDATED
    |
APPROVED
    |
AVAILABLE
    |
DEPRECATED
```

Dataset versions are immutable.

---

# 6. Lineage

The platform SHALL maintain the following logical graph:

```text
Git Commit
     |
     v
Training Run <------ Dataset Commit (lakeFS)
     |
     v
Model Version
     |
     v
Evaluation
     |
     v
Approval
     |
     v
Official Model (`official-models` catalog)
     |
     v
Deployment
```

The platform SHALL store stable identifiers linking these systems.

---

# 7. Internal SDK Architecture

```text
Training Code
     |
     v
Internal SDK
     |
     v
Platform API
     |
     +---- MLflow
     |
     +---- lakeFS
     |
     +---- MinIO / RustFS
     |
     +---- Platform DB
```

Training code MUST NOT bypass the platform API for official model release publishing.

---

# 8. API

The platform API SHALL expose versioned endpoints.

Example:

```text
/api/v1/models
/api/v1/model-versions
/api/v1/datasets
/api/v1/dataset-versions
/api/v1/runs
/api/v1/evaluations
/api/v1/approvals
/api/v1/promotions
/api/v1/deployments
/api/v1/audit
```

---

# 9. Security

Authentication:

```text
User
 |
 v
AD / LDAP / Keycloak
 |
 v
Platform API
```

Authorization SHALL be enforced server-side.

UI-only authorization is forbidden.

---

# 10. Approval Architecture

Approval SHALL be a platform-level operation.

Example:

```text
Model Version
      |
      v
Evaluation passed?
      |
     YES
      |
      v
Approval Request
      |
      v
Authorized Approver
      |
      v
Approval Record
      |
      v
Promotion
```

The system MUST prevent bypassing approval through direct API calls.

---

# 11. Artifact Strategy

Binary artifacts SHALL be referenced by:

* URI
* checksum (SHA-256)
* size in bytes
* content type
* storage provider
* creation timestamp

Example:

```json
{
  "uri": "s3://official-models/qwen/invoice/v27/",
  "sha256": "...",
  "size": 123456789
}
```

---

# 12. Deployment

The platform SHALL support containerized deployment.

Development:

```text
Docker Compose
```

Production:

```text
Kubernetes
```

Infrastructure configuration SHALL be stored as code.

---

# 13. Observability

Every request SHOULD contain:

```text
request_id
user_id
team_id
asset_id
```

Metrics SHALL include:

* API latency
* request count
* error count
* training registration count
* model promotion count
* storage usage
* SDK failures

---

# 14. Design Constraints

The implementation MUST NOT:

* create a second model registry without justification
* duplicate dataset ownership
* store model weights in PostgreSQL
* hard-code credentials
* depend on Hugging Face
* bypass approval
* couple training code directly to infrastructure internals


# 15. OCR Evaluation, Leaderboard and Aggregate Reports

## 15.1 Scope and Existing Implementation

This section specifies planned behavior for FR-011–FR-015, not a statement of implementation. `ModelVersion.training_run_id` is already nullable. The current `Evaluation` and `/api/v1/evaluations` accept precomputed metrics and evaluate thresholds; they do not constitute an OCR inference runner. Current scalar threshold heuristics do not encode CER/WER direction reliably. Extend these capabilities without fabricating training runs or replacing existing service boundaries.

The initial task is text transcription (`ocr.transcription`) from labeled image samples. A locally packaged adapter loads a model and returns text per sample. Detection/layout metrics, PDF ingestion/conversion, training, automated model downloading, and deployment are later scope.

## 15.2 Execution and Authority

```text
Register internal model artifacts → ModelVersion (training_run_id = null)
DatasetVersion + lakeFS commit → immutable labeled sample manifest
             ModelVersion + manifest + EvaluationProtocol
                                ↓
                Platform API → EvaluationRun (QUEUED)
                                ↓
                 Internal SDK / evaluation runner
                                ↓
                Inference → scoring → finalize evidence
                                ↓
                  Dataset leaderboard → saved report
```

Use the existing Platform API/SDK, PostgreSQL, MLflow, lakeFS and RustFS. PostgreSQL owns evaluation scheduling, relationships, protocol definitions, gate decisions and report manifests. MLflow owns raw run parameters, metrics and logs; tag these runs `run_kind=evaluation` and do not create TrainingRun entities. Platform leaderboard/report metric snapshots are immutable derived projections of finalized MLflow evidence, with run IDs and checksums, not an independently editable metric authority. lakeFS remains authoritative for dataset commits; RustFS stores large artifacts. Use the configured `S3_BUCKET_EVALUATIONS` (currently `evaluations`), not a new bucket inferred from earlier illustrative diagrams.

A runner process using the existing SDK polls and claims authorized queued jobs with an atomic lease, heartbeats and bounded resource/time limits. No new queue service is required. Approved adapters/runtimes are installed internally; API callers cannot supply arbitrary executable commands. Download/verify immutable inputs, validate the full manifest, warm up, then measure inference and score. Treat model packages as executable content under existing internal artifact controls. Record sanitized logs and never put credentials into manifests or exports.

## 15.3 Metadata and Compatibility

| Entity | Required design additions |
| --- | --- |
| ModelVersion | Imported/trained origin, artifact manifest/hash, source provenance including unknown fields; retain nullable training_run_id. |
| EvaluationProtocol | Immutable ID/version, task, normalization/tokenizer/metric versions, preprocessing, selection rules, optional explicit threshold bounds; canonical configuration hash. |
| EvaluationRun | ModelVersion, DatasetVersion/commit, split, sample-manifest hash/count, protocol/hash, inference config/hash, requester/team, execution state, progress/counts, MLflow run ID, runner revision/digest, hardware/profile, timestamps, heartbeat/lease, parent attempt, error and artifact manifest. |
| Final result projection | Run ID, finite metrics or null with reason, edit/reference totals, coverage, artifact checksums, finalization version and gate result (`NOT_CONFIGURED`, `PASSED`, `FAILED`). |
| ComparisonReport | Immutable selected run IDs/result hashes, benchmark key, snapshot/format version, author/team/time, artifact references/checksums and export state. |

The benchmark key hashes dataset version + lakeFS commit + split + selected-manifest hash + task + protocol hash. Execution-profile hash additionally includes hardware, runtime, precision, batch/concurrency, warm-up and timing policy. Quality comparisons may span different model hardware, with labels; performance rankings/charts require the same execution profile. Model-specific inference configuration is recorded on rows rather than hidden inside the benchmark identity.

Add new records/nullable fields with non-destructive migrations. Preserve historical Evaluation records and API behavior. Legacy records without verified benchmark metadata remain visible as legacy/unranked; never infer missing dataset splits or manufacture runtime evidence. Keep execution state distinct from existing EvaluationStatus and expose both clearly.

## 15.4 State, Reliability and Gates

`QUEUED → RUNNING → COMPLETED | FAILED | CANCELED`; queued jobs may also be canceled. A lost lease or timeout produces a failed attempt with a reason. A retry creates a new ID linked to the old attempt. Idempotency keys on submission return the same job for the same authorized payload and reject reuse with different input. Lease tokens prevent stale workers from completing a run after cancellation or reassignment.

Finalize only after all expected sample outcomes, MLflow logging and hashed artifacts are durable. Partial execution failures retain available evidence and are unranked. Use a transactional finalization record and idempotent reconciliation across PostgreSQL, MLflow and storage; infrastructure errors must not publish a completed result. Polling exposes progress without holding the initiating HTTP request open.

For a complete run, evaluate explicit `{max: value}` or `{min: value}` bounds over finite metrics. A missing/undefined required metric fails the gate. CER/WER use maximum bounds, exact match minimum bounds. No thresholds means `NOT_CONFIGURED`, not PASSED. A run that fails thresholds is still execution-COMPLETED and may be ranked.

Only an explicitly gated completed run creates a linked governance Evaluation with PASSED/FAILED, idempotently, using the same metrics and evidence. Benchmark-only runs do not manufacture a passing governance record. Preserve existing approval checks on all governance evaluations and regression-test them; the sole lifecycle extension is the imported model's gated `DRAFT → EVALUATED` transition. No evaluation or report operation releases a model.

## 15.5 Dataset and Scoring Contract

Use a versioned UTF-8 JSONL manifest in the dataset commit. Each sample contains `sample_id`, internal `image_uri`, `image_sha256`, `reference_text`, `split`, and optional `language`/`source` tags. Resolve relative paths against that commit; reject references outside authorized internal storage. Store deterministic selected IDs and hashes. An explicit subset is a different benchmark. Invalid inputs fail preflight before model execution.

Default normalization is NFC, whitespace collapse/trim, with case, punctuation, diacritics and letter distinctions preserved; zero-width non-joiners are retained. Persist the normalization implementation version. Adapters return `{sample_id, prediction_text, latency_ms, error}`; missing/duplicate IDs, runtime errors and missing predictions cannot silently become successful empty strings.

For normalized reference r and prediction p, compute Levenshtein insertions, deletions and substitutions at Unicode-code-point and whitespace-token levels. Corpus CER = sum(character edits) / sum(reference characters); WER uses word totals. Empty-reference predictions contribute insertions to the numerator; a zero corpus denominator yields null with a reason. Exact match = matching normalized pairs / expected samples for a fully completed run. Both-empty pairs match. Keep raw and normalized texts for diagnosis. Store counts alongside rates and use full precision for sorting; display percentages without clamping rates above 100%.

Warm-up is excluded from latency. Latency measures preprocessing + inference + decoding per sample using a monotonic clock and synchronized accelerator completion. Throughput counts completed samples over the recorded timed run interval; document batching and concurrency. Persist timing boundaries and percentile method (nearest rank) in the protocol. Peak device memory is null where unsupported. Partial-run diagnostics display coverage and are never substituted for full-corpus results.

## 15.6 API and SDK Contracts

New routes below are planned alongside the existing precomputed-result API, under `/api/v1`:

| Route | Behavior |
| --- | --- |
| `POST /evaluation-protocols` | Create validated immutable protocol version. |
| `GET /evaluation-protocols` | List authorized available protocols. |
| `POST /evaluation-runs` | Model version, dataset version, split/selection, protocol, inference config; idempotent submission returns 202 + run ID/status URL. |
| `GET /evaluation-runs` | Authorized paginated history filtered by model/dataset/benchmark/state. |
| `GET /evaluation-runs/{id}` | Status, progress, metadata, metric projection, errors and authorized evidence links. |
| `POST /evaluation-runs/{id}/cancel` | Authorized idempotent cancellation. |
| `POST /evaluation-runs/{id}/retry` | New linked attempt, same immutable inputs. |
| `GET /evaluation-runs/{id}/samples` | Paginated outcomes and error sorting; no bulk texts in metadata responses. |
| `GET /leaderboards` | Required benchmark selectors, metric sort and paging; returns selected attempts, ranks, eligibility and exclusion reasons. |
| `POST /comparison-reports` | Explicit compatible run IDs for at least two distinct model versions; return 202 and report ID. |
| `GET /comparison-reports/{id}` | Snapshot, generation state, chart data and export references. |
| `GET /comparison-reports/{id}/exports/{format}` | Authorized HTML/CSV/JSON download. |

Runner claim/heartbeat/finalize operations are authenticated internal API operations with job-scoped permission, not public metric overwrite endpoints. SDK methods mirror submit, get/wait, cancel, retry and compare; waiting supports a timeout. Validate model AND dataset permission before reads, execution, finalization and artifact access. Filter before counts/ranking/pagination to avoid leaking other teams' assets. Recheck report dependencies at read/download time and deny access if any selected source is no longer accessible.

Use 403 for unauthorized operations under existing API conventions, 404 for unknown IDs, 422 for invalid input, and 409 for incompatible comparisons, idempotency conflicts or invalid state changes. Errors and UI copy are English.

## 15.7 Leaderboard and Report UI

Provide an `Evaluate` action on a model version and an `Evaluations` page independent of training. The form selects dataset version, split, protocol and inference configuration, summarizes sample count and starts a run. Show progress, failure/retry/cancel actions and results. The dataset detail page links to its benchmark leaderboard.

The leaderboard defaults to full-precision ascending CER and latest fully covered completed attempt per model-version/configuration row. Exact equal scores receive competition ranks (1, 1, 3); stable ordering uses model-version ID then configuration hash. Undefined sort values are unranked. Threshold failures are labeled, not filtered. Show older attempts, configuration and hardware differences explicitly; a failed newer attempt does not erase a previous eligible result.

Selection of two or more distinct models opens `Compare Models`. The report contains the metric table, CER/WER and exact-match bars, compatible CER/latency scatter, subgroup tables and paginated per-sample errors. Provide empty, loading, failed, incompatible and missing-metric states. All chart series and exports use the same saved result snapshot; never compute a cross-model average as a benchmark score. HTML embeds assets for offline viewing; CSV mitigates formula injection and HTML escapes OCR text. Store outputs beneath `evaluations/reports/{report_id}/` and run evidence beneath `evaluations/runs/{run_id}/` in the configured bucket.

## 15.8 Verification and Delivery Boundary

Phase 9 in TASKS.md maps requirements to implementation and tests. Extend TESTS.md during implementation for the imported-model lineage branch: training fields are conditionally required for trained models, while imported models must expose artifact origin and evaluation provenance without fabricated training evidence. Retain production provenance gates and existing training/approval tests. This documentation change does not introduce runtime dependencies or perform schema migration.
