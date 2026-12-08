# Internal AI Platform
## Test Strategy

---

# 1. Testing Principles

Tests MUST verify behavior, not implementation details.

No test may be removed merely because it fails.

Critical security and lineage tests MUST be mandatory.

---

# 2. Test Levels

```text
Unit
  ↓
Integration
  ↓
API
  ↓
Security
  ↓
End-to-End
  ↓
Production Validation
```

---

# 3. Unit Tests

Required coverage:

* domain models
* lifecycle transitions
* validation
* checksum handling
* permissions
* lineage mapping
* approval rules

---

# 4. API Tests

Test:

```text
Models
Datasets
Runs
Evaluations
Approvals
Promotions
Audit
```

Every endpoint requires:

* success test
* validation failure test
* unauthorized test where applicable
* not-found test

---

# 5. Dataset Tests

## TEST-DATA-001

Create dataset.

Expected:

Dataset receives unique ID.

---

## TEST-DATA-002

Create dataset version.

Expected:

Version is immutable.

---

## TEST-DATA-003

Attempt modification of released dataset version.

Expected:

Operation rejected.

---

## TEST-DATA-004

Dataset version maps to exact lakeFS commit.

Expected:

Commit ID is persisted.

---

# 6. Training Tests

## TEST-TRAIN-001

Create training run.

Expected:

MLflow Run ID is created.

---

## TEST-TRAIN-002

Training run references dataset version.

Expected:

Dataset lineage exists.

---

## TEST-TRAIN-003

Training run references Git commit.

Expected:

Code lineage exists.

---

## TEST-TRAIN-004

Failed training run.

Expected:

Run remains available for audit.

---

# 7. Model Tests

## TEST-MODEL-001

Create model version.

Expected:

Version receives immutable identity.

---

## TEST-MODEL-002

Generate model from training run.

Expected:

TrainingRun → ModelVersion relationship exists.

---

# 8. Evaluation Tests

## TEST-EVAL-001

Attach evaluation.

Expected:

Evaluation references exact ModelVersion.

---

## TEST-EVAL-002

Failed evaluation.

Expected:

Model cannot enter APPROVED state.

---

# 9. Approval Tests

## TEST-APPROVAL-001

Authorized user approves model.

Expected:

Model becomes APPROVED.

---

## TEST-APPROVAL-002

Unauthorized user attempts approval.

Expected:

403 Forbidden.

---

## TEST-APPROVAL-003

Reject model.

Expected:

Model becomes REJECTED.

---

## TEST-APPROVAL-004

Rejected model attempts promotion.

Expected:

Operation rejected.

---

# 10. Official Model Registry Tests

## TEST-REGISTRY-001

Approved model promoted to RELEASED.

Expected:

Artifacts copied to immutable `official-models` bucket, SHA-256 verified, `AuditAction.PUBLISH` logged.

---

## TEST-REGISTRY-002

Unapproved model promoted to RELEASED.

Expected:

Operation MUST fail.

---

## TEST-REGISTRY-003

Duplicate publication/promotion.

Expected:

System remains idempotent.

---

# 11. Lineage Tests

## TEST-LINEAGE-001

Given production model:

Expected complete graph:

```text
Model
 ↓
Training Run
 ↓
Dataset Version
 ↓
Dataset Commit
```

and:

```text
Training Run
 ↓
Git Commit
```

and:

```text
Model
 ↓
Evaluation
 ↓
Approval
```

---

# 12. Security Tests

Test:

* authentication
* authorization
* team isolation
* project isolation
* admin privileges
* approver privileges
* read-only access
* API-level authorization

UI-only security is insufficient.

---

# 13. Audit Tests

Every critical action MUST generate an audit event.

Required:

```text
CREATE
UPDATE
APPROVE
REJECT
PROMOTE
PUBLISH
DEPLOY
PERMISSION_CHANGE
```

---

# 14. End-to-End Test

The following workflow MUST pass:

```text
Create Dataset
      ↓
Create Dataset Version
      ↓
Create Training Run
      ↓
Run Training
      ↓
Register Model
      ↓
Run Evaluation
      ↓
Request Approval
      ↓
Approve
      ↓
Promote to RELEASED (`official-models`)
      ↓
Deploy
      ↓
Query Complete Lineage
```

---

# 15. Negative End-to-End Test

The following MUST fail:

```text
Create Model
      ↓
Skip Evaluation
      ↓
Attempt Approval
      ↓
FAIL

OR

Create Model
      ↓
Evaluate
      ↓
Do NOT Approve
      ↓
Promote to RELEASED
      ↓
FAIL
```

---

# 16. Security Boundary Test

Disable Internet connectivity.

Expected:

Core platform continues functioning.

No request to:

* Hugging Face
* external model registry
* external dataset service

is allowed.

---

# 17. Reproducibility Test

Given a production ModelVersion ID, the platform MUST return:

```text
Base Model
Dataset Version
Dataset Commit
Git Commit
Training Configuration
Training Run
Evaluation
Artifact Checksum
Approval
```

If any mandatory element is missing:

TEST FAILS.

---

# 18. Performance Tests

Initial target:

* API p95 < 500 ms for metadata operations
* concurrent users: 200
* scalable to thousands of assets
* large artifacts transferred through object storage rather than API database

Performance targets MAY be revised after baseline measurement.

---

# 19. Definition of Test Completion

A phase is complete only when:

* unit tests pass
* integration tests pass
* security tests pass where applicable
* no critical regression exists
* documentation is updated
* acceptance criteria are satisfied
