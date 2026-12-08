# Internal AI Platform
## Requirements Specification

**Version:** 1.1
**Status:** Draft for Implementation
**Target Organization:** Enterprise / ~200 users
**Deployment:** Fully On-Premise / Air-Gapped capable
**External Model Hubs:** Forbidden
**Primary Implementation Agent:** Gemini 3.8 Flash High

---

# 1. Purpose

The Internal AI Platform is an enterprise-grade, self-hosted platform for managing:

- AI/ML models
- Fine-tuning runs
- Datasets
- Dataset versions
- Experiments
- Model artifacts
- Evaluation results
- Model approval
- Model promotion
- Production-ready model releases
- Audit information
- Model and dataset lineage

The platform MUST operate without requiring Hugging Face or any external model/data hosting service.

**Initial user journey (2026-09-27):** Register an existing OCR model, evaluate it on a specified dataset version without training, then compare multiple models through a dataset-scoped leaderboard and an aggregate report with evaluation charts. Training remains a separate, optional workflow. The first milestone covers text recognition/transcription of image, line, or page samples with reference text; detection boxes, layout analysis, and training are outside this milestone.

---

# 2. Core Principles

1. Fully self-hosted.
2. No mandatory Internet dependency.
3. No external model registry.
4. No external dataset registry.
5. Every asset MUST have a unique identity.
6. Every version MUST be immutable after release.
7. Every production model MUST be reproducible.
8. Every production model MUST have dataset lineage.
9. Every production model MUST have source-code lineage.
10. Every production model MUST have evaluation evidence.
11. Approval MUST be explicit.
12. Audit events MUST be retained.
13. Large binary artifacts MUST NOT be stored directly in PostgreSQL.
14. Secrets MUST NOT be stored in source code.
15. Platform services MUST expose APIs before UI-specific functionality.
16. Internal SDK MUST provide the standard integration interface for training teams.

---

# 3. Users

The system SHALL support at least:

- Platform Administrator
- AI/ML Engineer
- Data Engineer
- Researcher
- ML Lead
- Model Approver
- Production Operator
- Auditor
- Read-only Consumer

---

# 4. Functional Requirements

## FR-001 Model Registration

The system SHALL support:

- model creation
- model metadata
- model versions
- base-model reference
- framework information
- parameter count
- architecture metadata
- quantization information
- owner
- team
- tags
- lifecycle state

Model versions MUST be immutable once released.

An existing model SHALL be registered from internal/local artifacts without an experiment or training run. Record artifact checksums, origin, framework/runtime, inference configuration, owner and available provenance. Unknown upstream training data/code MUST be explicitly recorded as unknown; the platform MUST NOT invent training lineage.

---

## FR-002 Dataset Management

The system SHALL support:

- dataset registration
- dataset versioning
- dataset metadata
- dataset ownership
- dataset checksum
- dataset statistics
- dataset lineage
- dataset lifecycle state

Dataset content MUST be stored in object storage or versioned data storage.

---

## FR-003 Experiment Tracking

The system SHALL record:

- experiment
- training run
- parameters
- metrics
- logs
- environment
- hardware
- source-code commit
- base model
- dataset version
- generated artifacts

Failed experiments MUST also be retained.

---

## FR-004 Model Lineage

The system MUST be able to answer:

> Which dataset, code version, base model, configuration and training run produced this model?

Minimum lineage for models trained on the platform:

```text
Production Model
    |
    +-- Model Version
          |
          +-- Training Run
                |
                +-- Dataset Version
                |
                +-- Base Model
                |
                +-- Git Commit
                |
                +-- Training Configuration
                |
                +-- Evaluation
```

---

For imported models, minimum evaluation lineage is `ModelVersion + artifact checksum → EvaluationRun ← DatasetVersion + lakeFS commit`, together with evaluator code revision, runtime/environment, and configuration. Evaluation dataset lineage MUST NOT be presented as training dataset lineage. Production reproducibility requirements remain applicable; missing required provenance can block release without blocking research evaluation.

## FR-005 Evaluation

The system SHALL support:

* evaluation runs
* evaluation datasets
* metrics
* metric thresholds
* evaluator identity
* evaluation artifacts
* evaluation status

A model MUST NOT be promoted to production without successful evaluation.

---

## FR-006 Approval

Model lifecycle:

```text
DRAFT
   ↓
TRAINED
   ↓
EVALUATED
   ↓
PENDING_APPROVAL
   ↓
APPROVED
   ↓
RELEASED
   ↓
DEPLOYED
```

Possible failure states:

```text
REJECTED
FAILED
DEPRECATED
ARCHIVED
```

Imported models may follow `DRAFT → EVALUATED` after a complete evaluation passes an explicit quality gate; no synthetic TRAINED state or TrainingRun is required. Benchmark completion alone does not imply gate success or approval. The existing training path and approval/promotion controls remain applicable.

Only authorized users may approve a model.

---

## FR-007 Model Promotion

The platform SHALL support promotion:

```text
R&D
 ↓
Validation
 ↓
Approved
 ↓
Official Registry
 ↓
Production
```

The official registry SHALL contain only approved/released models.

---

## FR-008 Artifact Management

Large files SHALL be stored in object storage.

Examples:

* model weights
* checkpoints
* LoRA adapters
* tokenizer files
* evaluation reports
* dataset snapshots
* training logs

PostgreSQL SHALL store metadata and references, not large binary artifacts.

---

## FR-009 RBAC

Access MUST be controlled by role and team.

Examples:

```text
Admin
Platform Engineer
ML Engineer
Data Engineer
Approver
Operator
Auditor
Viewer
```

Users MUST NOT automatically gain access to every team asset.

---

## FR-010 Audit

The system SHALL record:

* login
* asset creation
* asset modification
* dataset upload
* model registration
* approval
* rejection
* promotion
* deployment
* deletion request
* permission changes

Audit records MUST be append-only from the application perspective.

---

## FR-011 OCR Evaluation Without Training

- The user SHALL select a registered model version, immutable dataset version, split, and versioned evaluation protocol and start inference/scoring without visiting training screens.
- A protocol SHALL fix sample selection, preprocessing, text normalization, tokenization, metric definitions/versions, and optional quality thresholds. Model-specific inference settings SHALL be captured per run.
- The dataset SHALL provide unique sample IDs, internal image references/checksums, ground-truth text, and optional language/source tags. Reject missing references, duplicate IDs, inaccessible/corrupt images, missing labels, and an empty selected split before execution. Empty reference text is valid and distinct from a missing label.
- An internal evaluation runner SHALL use locally available model artifacts and runtimes without hub downloads. Record model checksum, dataset commit and selected-manifest hash, evaluator code revision, environment/container digest, seed when relevant, hardware and runtime settings.
- Execution states SHALL distinguish queued, running, completed, failed and canceled. Progress, timestamps, sample counts, errors and logs SHALL be available; retries create linked attempts and retain prior evidence.
- Predictions, references, per-sample metrics and errors SHALL be retained under existing access controls. Partial results SHALL be visible but excluded from the ranked leaderboard.
- Execution success and quality-gate result SHALL be separate: a completed run can fail a threshold or have no gate configured. Neither case SHALL automatically approve a model.

## FR-012 OCR Metrics and Comparable Results

- Required metrics: corpus character error rate (CER), corpus word error rate (WER), normalized exact-match rate, sample coverage and failure count. CER/WER are lower-is-better; exact match is higher-is-better. Thresholds MUST use explicit direction/bounds, never metric-name heuristics.
- CER/WER SHALL divide summed edit distances by summed reference character/word counts; do not average sample percentages. Rates may exceed 1.0 and MUST NOT be clipped. Zero reference totals yield an undefined metric displayed as N/A, never zero.
- The default protocol SHALL use Unicode NFC, preserve case, punctuation, diacritics and Persian/Arabic letter distinctions, normalize whitespace to single spaces and trim, and tokenize words by whitespace. Alternative mappings (including Persian/Arabic letters or half-spaces) require a new protocol version. Character units SHALL be Unicode code points after normalization.
- Record p50/p95 per-sample inference latency, end-to-end throughput, and peak accelerator memory when measurable. Specify warm-up, measurement boundaries, batch size, concurrency and hardware; unavailable values are N/A. Performance rankings require matching execution profiles.
- Quality comparisons SHALL require identical dataset version/commit, split, selected samples, task, and protocol. Different versions, subsets or normalization policies MUST NOT silently share a ranking or aggregate.

## FR-013 Dataset-Scoped Leaderboard

- Show one row per model version and inference-configuration hash within a selected benchmark, with rank, model/version, evaluation ID/date, CER, WER, exact match, coverage, gate result and available performance metrics.
- Default ranking SHALL use ascending full-precision CER. Equal values share a rank; stable secondary ordering uses model-version ID and configuration hash. Undefined selected metrics and incomplete/failed/canceled runs are unranked with reasons.
- Default run selection SHALL be the latest complete, fully covered attempt for each row (completion time, then run ID), regardless of score or gate result. Expose older attempts and allow explicit run selection for a report; never silently select the best score.
- Support dataset/version/split/protocol selection, authorized model/team filters, sortable metric columns, pagination, run-detail navigation, and selecting two or more distinct model versions for comparison. One result may be displayed while comparison clearly requires another model.
- A completed, fully covered run that misses a quality threshold remains eligible for ranking. Ranking SHALL NOT grant approval or promotion.

## FR-014 Aggregate Comparison Report

- Users SHALL generate an immutable report snapshot from two or more explicit compatible evaluation run IDs for distinct model versions on a specified dataset benchmark.
- Include dataset/version/commit, split and sample count, protocol, selected models/configurations, run IDs/dates, normalization/scoring rules, hardware, metric table, ranking, missing values and limitations.
- Required charts: CER/WER comparison bars; exact-match comparison bars; CER-versus-latency scatter when execution profiles match. Axes MUST show units and direction. Omit unavailable points with a visible explanation; missing values MUST NOT become zeros.
- Include per-sample comparison and worst-error samples; provide language/source subgroup summaries when tags exist, with sample counts. Summaries use the same corpus formulas and MUST NOT average scores across models or unrelated datasets into a single quality score.
- Reports SHALL be viewable in the UI and downloadable as a self-contained HTML report (embedded charts, no CDN) plus CSV metric table and JSON metadata/metrics. Exports SHALL escape dataset/prediction text and prevent spreadsheet formula execution in CSV.
- New runs SHALL NOT change a saved report. Store source IDs, snapshot/checksums, author and creation time. Apply model AND dataset access checks to reports, predictions, charts and downloads, including after permission changes.

## FR-015 Evaluation Access and Audit

Evaluation creation/execution requires existing evaluation permission and access to both model and dataset. Read-only users may inspect authorized results. Audit submission, cancellation, retry, completion/failure and report creation/download. Benchmarking SHALL NOT relax team isolation or approval rules. UI labels, errors and report interface text SHALL be English, consistent with repository policy; OCR content is dataset content.

---

# 5. Non-Functional Requirements

## NFR-001 Security

The platform MUST be deployable entirely inside the corporate network.

No external API SHALL be required for normal operation.

---

## NFR-002 Reproducibility

A production model MUST be reproducible from recorded metadata and immutable artifacts.

---

## NFR-003 Availability

Core metadata services SHOULD support high availability in production deployment.

---

## NFR-004 Scalability

The initial design SHALL support:

* ~200 users
* multiple AI teams
* thousands of training runs
* thousands of dataset versions
* thousands of model versions
* large model artifacts

---

## NFR-005 Observability

All services SHALL expose:

* health checks
* structured logs
* metrics
* trace/request identifiers

---

# 6. Technology Constraints

Recommended baseline:

* Python 3.12+
* FastAPI
* PostgreSQL
* MinIO / S3-compatible storage (RustFS)
* MLflow
* lakeFS
* Native Official Model Registry (S3 / RustFS `official-models`)
* GitLab
* Kubernetes
* Keycloak or corporate LDAP/AD
* Prometheus
* Grafana

Technology substitutions MUST be documented and approved.

---

# 7. Source of Truth

| Asset                        | Source of Truth      |
| ---------------------------- | -------------------- |
| Training Run                 | MLflow               |
| Dataset Version              | lakeFS               |
| Raw/large artifacts          | RustFS S3 (supersedes legacy MinIO) |
| Official Model Catalog       | Platform PostgreSQL + `official-models` bucket |
| Source Code                   | GitLab               |
| Platform Governance Metadata | Platform PostgreSQL  |
| Identity                     | AD/LDAP/Keycloak     |

> **Superseding Note:** RustFS is the selected and approved physical S3-compatible object store replacing MinIO for raw/large binary artifacts (see [RUSTFS_RUNBOOK.md](RUSTFS_RUNBOOK.md)). All other Source of Truth boundaries remain unchanged.

A single asset MUST NOT have conflicting authoritative records.

---

# 8. Internal SDK

The platform SHALL provide an Internal AI Platform SDK.

Minimum API:

```python
start_run()
log_dataset()
log_model()
log_params()
log_metrics()
log_environment()
log_code_version()
log_artifact()
request_approval()
promote_model()
```

The SDK SHALL hide vendor-specific implementation details from AI teams.

---

# 9. External Dependency Policy

The following are forbidden as runtime dependencies:

* Hugging Face Hub
* external model registries
* external dataset registries
* external artifact storage
* external authentication services

Internet access MAY be used during controlled development only if explicitly authorized.

Production runtime MUST NOT require Internet connectivity.

---

# 10. Definition of Done

The platform is considered functionally complete when:

1. A user can create a dataset.
2. A dataset can have immutable versions.
3. A training run can reference a dataset version.
4. A training run can reference source code.
5. A model can be generated from a training run.
6. Evaluation can be attached to the model.
7. Approval can be performed.
8. Approved models can be published to the official registry.
9. Production models can be traced back to their complete lineage.
10. RBAC is enforced.
11. Audit logs are generated.
12. The complete stack can run without Hugging Face.
13. Automated tests cover critical workflows.


# 11. Initial OCR Milestone Acceptance

1. Import two locally available OCR model versions without creating any TrainingRun or requiring training configuration.
2. Register a labeled image dataset and immutable evaluation split; execute both models with the same versioned protocol offline.
3. Display progress, predictions and correctly aggregated CER/WER/exact match; retain a failed attempt and its errors.
4. Rank complete results on the dataset leaderboard and generate a saved comparison report with the required charts and HTML/CSV/JSON exports.
5. Reject incompatible comparisons, exclude partial results, preserve snapshot content after new runs, and enforce access to both models and dataset.
6. Demonstrate that benchmark completion/rank does not bypass a configured quality gate or approval. No training, fine-tuning, release or deployment is necessary to finish this milestone.

Implementation and test work is tracked in TASKS.md, Phase 9; this specification update does not mark those capabilities implemented.
