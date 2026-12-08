# Database Schema Specification
## Platform PostgreSQL Metadata Store

**Target Database:** PostgreSQL 16+
**ORM:** SQLAlchemy 2.0 (Async) + Alembic
**Architecture:** Relational metadata store with strict foreign keys, enum types, and immutability controls.

---

# 1. Custom Enum Types

```sql
-- User Roles
CREATE TYPE user_role AS ENUM (
    'ADMIN',
    'PLATFORM_ENGINEER',
    'ML_ENGINEER',
    'DATA_ENGINEER',
    'APPROVER',
    'OPERATOR',
    'AUDITOR',
    'VIEWER'
);

-- Model Lifecycle States
CREATE TYPE model_lifecycle_state AS ENUM (
    'DRAFT',
    'TRAINED',
    'EVALUATED',
    'PENDING_APPROVAL',
    'APPROVED',
    'REJECTED',
    'RELEASED',
    'DEPLOYED',
    'DEPRECATED',
    'ARCHIVED',
    'FAILED'
);

-- Dataset Lifecycle States
CREATE TYPE dataset_lifecycle_state AS ENUM (
    'REGISTERED',
    'VERSIONED',
    'VALIDATED',
    'APPROVED',
    'AVAILABLE',
    'DEPRECATED',
    'ARCHIVED'
);

-- Training Run Statuses
CREATE TYPE run_status AS ENUM (
    'PENDING',
    'RUNNING',
    'COMPLETED',
    'FAILED',
    'KILLED'
);

-- Evaluation Statuses
CREATE TYPE evaluation_status AS ENUM (
    'PENDING',
    'RUNNING',
    'PASSED',
    'FAILED',
    'ERROR'
);

-- Approval Decision
CREATE TYPE approval_decision AS ENUM (
    'PENDING',
    'APPROVED',
    'REJECTED'
);

-- Audit Action Types
CREATE TYPE audit_action AS ENUM (
    'LOGIN',
    'CREATE',
    'UPDATE',
    'DELETE_REQUEST',
    'APPROVE',
    'REJECT',
    'PROMOTE',
    'PUBLISH',
    'DEPLOY',
    'PERMISSION_CHANGE'
);
```

---

# 2. Table Definitions

## 2.1 Identity & Organization

### `users`
```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(64) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role user_role NOT NULL DEFAULT 'VIEWER',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_users_username ON users(username);
CREATE INDEX idx_users_role ON users(role);
```

### `teams`
```sql
CREATE TABLE teams (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(128) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### `team_members`
```sql
CREATE TABLE team_members (
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(32) NOT NULL DEFAULT 'MEMBER',
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (team_id, user_id)
);
```

### `projects`
```sql
CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id UUID NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_team_project_name UNIQUE (team_id, name)
);
CREATE INDEX idx_projects_team_id ON projects(team_id);
```

---

## 2.2 Datasets & Versions

### `datasets`
```sql
CREATE TABLE datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    format VARCHAR(64) NOT NULL, -- e.g. parquet, jsonl, arrow
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_project_dataset_name UNIQUE (project_id, name)
);
CREATE INDEX idx_datasets_project_id ON datasets(project_id);
```

### `dataset_versions`
```sql
CREATE TABLE dataset_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES datasets(id) ON DELETE RESTRICT,
    version_tag VARCHAR(64) NOT NULL, -- e.g. v1.0.0, commit-tag
    lakefs_repo VARCHAR(128),
    lakefs_branch VARCHAR(128),
    lakefs_commit_id VARCHAR(128),
    storage_uri VARCHAR(512) NOT NULL,
    checksum_sha256 CHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    record_count BIGINT,
    lifecycle_state dataset_lifecycle_state NOT NULL DEFAULT 'REGISTERED',
    is_frozen BOOLEAN NOT NULL DEFAULT FALSE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_dataset_version UNIQUE (dataset_id, version_tag)
);
CREATE INDEX idx_dataset_versions_dataset_id ON dataset_versions(dataset_id);
CREATE INDEX idx_dataset_versions_checksum ON dataset_versions(checksum_sha256);
```

---

## 2.3 Experiments & Training Runs

### `experiments`
```sql
CREATE TABLE experiments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_project_experiment_name UNIQUE (project_id, name)
);
CREATE INDEX idx_experiments_project_id ON experiments(project_id);
```

### `training_runs`
```sql
CREATE TABLE training_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    experiment_id UUID NOT NULL REFERENCES experiments(id) ON DELETE RESTRICT,
    run_name VARCHAR(128) NOT NULL,
    mlflow_run_id VARCHAR(64) UNIQUE,
    dataset_version_id UUID REFERENCES dataset_versions(id) ON DELETE RESTRICT,
    base_model_version_id UUID, -- self-referencing to model_versions(id) added via ALTER
    git_repo_url VARCHAR(512) NOT NULL,
    git_commit_hash CHAR(40) NOT NULL,
    git_branch VARCHAR(128),
    training_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    hyperparameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    hardware_info JSONB NOT NULL DEFAULT '{}'::jsonb,
    environment_info JSONB NOT NULL DEFAULT '{}'::jsonb,
    status run_status NOT NULL DEFAULT 'PENDING',
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_training_runs_experiment_id ON training_runs(experiment_id);
CREATE INDEX idx_training_runs_mlflow ON training_runs(mlflow_run_id);
CREATE INDEX idx_training_runs_git_commit ON training_runs(git_commit_hash);
```

---

## 2.4 Models & Versions

### `models`
```sql
CREATE TABLE models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE RESTRICT,
    name VARCHAR(128) NOT NULL,
    description TEXT,
    framework VARCHAR(64) NOT NULL, -- e.g. PyTorch, vLLM, TensorRT-LLM
    architecture VARCHAR(128) NOT NULL, -- e.g. LLaMA-3, Qwen-2.5
    parameter_count BIGINT,
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_project_model_name UNIQUE (project_id, name)
);
CREATE INDEX idx_models_project_id ON models(project_id);
```

### `model_versions`
```sql
CREATE TABLE model_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_id UUID NOT NULL REFERENCES models(id) ON DELETE RESTRICT,
    version_tag VARCHAR(64) NOT NULL, -- e.g. 1.0.0
    training_run_id UUID REFERENCES training_runs(id) ON DELETE RESTRICT,
    base_model_version_id UUID REFERENCES model_versions(id) ON DELETE RESTRICT,
    quantization VARCHAR(32), -- e.g. none, INT4, INT8, FP8
    storage_uri VARCHAR(512) NOT NULL, -- e.g. s3://official-models/...
    weights_checksum_sha256 CHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    lifecycle_state model_lifecycle_state NOT NULL DEFAULT 'DRAFT',
    is_frozen BOOLEAN NOT NULL DEFAULT FALSE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_model_version_tag UNIQUE (model_id, version_tag)
);
CREATE INDEX idx_model_versions_model_id ON model_versions(model_id);
CREATE INDEX idx_model_versions_training_run ON model_versions(training_run_id);
CREATE INDEX idx_model_versions_state ON model_versions(lifecycle_state);

-- Link back training_runs.base_model_version_id
ALTER TABLE training_runs
ADD CONSTRAINT fk_training_runs_base_model
FOREIGN KEY (base_model_version_id) REFERENCES model_versions(id) ON DELETE RESTRICT;
```

---

## 2.5 Evaluations & Quality Gate

### `evaluations`
```sql
CREATE TABLE evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE RESTRICT,
    eval_dataset_version_id UUID NOT NULL REFERENCES dataset_versions(id) ON DELETE RESTRICT,
    evaluator_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    eval_type VARCHAR(64) NOT NULL, -- e.g. benchmark, safety, rag_triad
    metrics JSONB NOT NULL, -- e.g. {"accuracy": 0.94, "perplexity": 5.2}
    thresholds JSONB NOT NULL, -- e.g. {"min_accuracy": 0.90}
    status evaluation_status NOT NULL,
    report_artifact_uri VARCHAR(512),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_evaluations_model_version ON evaluations(model_version_id);
CREATE INDEX idx_evaluations_status ON evaluations(status);
```

---

## 2.6 Approvals & Promotion

### `approvals`
```sql
CREATE TABLE approvals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE RESTRICT,
    requested_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    approver_id UUID REFERENCES users(id) ON DELETE RESTRICT,
    decision approval_decision NOT NULL DEFAULT 'PENDING',
    decision_notes TEXT,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_model_version_approval UNIQUE (model_version_id)
);
CREATE INDEX idx_approvals_model_version ON approvals(model_version_id);
CREATE INDEX idx_approvals_decision ON approvals(decision);
```

### `promotions`
```sql
CREATE TABLE promotions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_version_id UUID NOT NULL REFERENCES model_versions(id) ON DELETE RESTRICT,
    from_stage model_lifecycle_state NOT NULL,
    to_stage model_lifecycle_state NOT NULL,
    promoted_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    notes TEXT,
    promoted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_promotions_model_version ON promotions(model_version_id);
```

---

## 2.7 Audit Log (Append-Only)

### `audit_events`
```sql
CREATE TABLE audit_events (
    id BIGSERIAL PRIMARY KEY,
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    action audit_action NOT NULL,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    user_name VARCHAR(64),
    team_id UUID REFERENCES teams(id) ON DELETE SET NULL,
    resource_type VARCHAR(64) NOT NULL, -- e.g. ModelVersion, DatasetVersion, Approval
    resource_id VARCHAR(128) NOT NULL,
    request_ip VARCHAR(45),
    user_agent TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX idx_audit_events_timestamp ON audit_events(event_timestamp);
CREATE INDEX idx_audit_events_resource ON audit_events(resource_type, resource_id);
CREATE INDEX idx_audit_events_user ON audit_events(user_id);
```

---

# 3. Immutability Enforcement Rule

A database trigger / ORM lifecycle guard ensures that once a `model_version` has state in `('APPROVED', 'RELEASED', 'DEPLOYED')` or `is_frozen = TRUE`:
- `version_tag`, `weights_checksum_sha256`, `storage_uri`, and `training_run_id` CANNOT be modified.
- Deletions are forbidden (`DELETE` operations raise an exception).

Similarly, for `dataset_versions`, once `is_frozen = TRUE`:
- `checksum_sha256`, `storage_uri`, and `lakefs_commit_id` are immutable.
