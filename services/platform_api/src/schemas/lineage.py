"""Pydantic schemas for Lineage Graph and Reproducibility verification."""

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LineageNodeType(enum.StrEnum):
    """Types of nodes in the lineage graph."""

    SOURCE_CODE = "SOURCE_CODE"
    DATASET_VERSION = "DATASET_VERSION"
    TRAINING_RUN = "TRAINING_RUN"
    MODEL_VERSION = "MODEL_VERSION"
    EVALUATION = "EVALUATION"
    APPROVAL = "APPROVAL"
    DEPLOYMENT = "DEPLOYMENT"


class LineageEdgeType(enum.StrEnum):
    """Types of directed edges connecting lineage nodes."""

    CODE_COMMITTED = "CODE_COMMITTED"
    CONSUMED_DATASET = "CONSUMED_DATASET"
    BASE_MODEL_USED = "BASE_MODEL_USED"
    PRODUCED_MODEL = "PRODUCED_MODEL"
    EVALUATED_BY = "EVALUATED_BY"
    EVALUATED_WITH = "EVALUATED_WITH"
    APPROVED_BY = "APPROVED_BY"
    DERIVED_FROM = "DERIVED_FROM"
    PROMOTED_TO = "PROMOTED_TO"
    PRODUCES_DATASET = "PRODUCES_DATASET"
    GENERATED_BY_MODEL = "GENERATED_BY_MODEL"


class LineageNode(BaseModel):
    """Graph node representing an artifact or lifecycle event."""

    model_config = ConfigDict(from_attributes=True)

    id: str = Field(..., description="Unique graph node identifier")
    type: LineageNodeType = Field(..., description="Node category")
    label: str = Field(..., description="Human-readable node label")
    properties: dict[str, Any] = Field(
        default_factory=dict, description="Metadata attributes of the node"
    )


class LineageEdge(BaseModel):
    """Directed edge representing provenance between nodes."""

    model_config = ConfigDict(from_attributes=True)

    source: str = Field(..., description="ID of source node")
    target: str = Field(..., description="ID of target node")
    type: LineageEdgeType = Field(..., description="Relationship type")
    properties: dict[str, Any] = Field(default_factory=dict, description="Additional edge metadata")


class BaseModelRef(BaseModel):
    """Reference to the base model used in training."""

    model_config = ConfigDict(from_attributes=True)

    model_version_id: uuid.UUID
    model_name: str
    version_tag: str


class GitCommitRef(BaseModel):
    """Source code repository and commit reference."""

    model_config = ConfigDict(from_attributes=True)

    git_repo_url: str
    git_commit_hash: str
    git_branch: str | None = None


class DatasetVersionRef(BaseModel):
    """Dataset version and lakeFS commit reference."""

    model_config = ConfigDict(from_attributes=True)

    dataset_id: uuid.UUID
    dataset_name: str
    dataset_version_id: uuid.UUID
    version_tag: str
    lakefs_repo: str | None = None
    lakefs_branch: str | None = None
    lakefs_commit_id: str | None = None
    storage_uri: str
    checksum_sha256: str


class TrainingRunRef(BaseModel):
    """Training run reference with execution attributes."""

    model_config = ConfigDict(from_attributes=True)

    training_run_id: uuid.UUID
    run_name: str
    mlflow_run_id: str | None = None
    status: str


class EvaluationRef(BaseModel):
    """Evaluation summary reference."""

    model_config = ConfigDict(from_attributes=True)

    evaluation_id: uuid.UUID
    eval_type: str
    status: str
    evaluator_id: uuid.UUID
    metrics: dict[str, Any] = Field(default_factory=dict)


class ApprovalRef(BaseModel):
    """Approval governance reference."""

    model_config = ConfigDict(from_attributes=True)

    approval_id: uuid.UUID
    decision: str
    approver_id: uuid.UUID | None = None
    decided_at: datetime | None = None
    decision_notes: str | None = None


class ReproducibilityPackage(BaseModel):
    """Mandatory reproducibility elements per TESTS.md Section 17.

    Given a production ModelVersion ID, the platform MUST return:
    - Base Model
    - Dataset Version
    - Dataset Commit
    - Git Commit
    - Training Configuration
    - Training Run
    - Evaluation
    - Artifact Checksum
    - Approval

    If any mandatory element is missing, is_reproducible MUST be False.
    """

    model_config = ConfigDict(from_attributes=True)

    model_version_id: uuid.UUID
    version_tag: str
    artifact_checksum: str | None = Field(
        None, description="SHA256 checksum of the model weights artifact"
    )
    base_model: BaseModelRef | None = Field(
        None, description="Base foundation model reference if fine-tuned"
    )
    dataset_version: DatasetVersionRef | None = Field(None, description="Dataset version reference")
    dataset_commit: str | None = Field(None, description="lakeFS commit hash or dataset checksum")
    git_commit: GitCommitRef | None = Field(None, description="Git commit hash and repository URL")
    training_configuration: dict[str, Any] | None = Field(
        None, description="Training configuration JSON"
    )
    training_run: TrainingRunRef | None = Field(
        None, description="Training run tracking information"
    )
    evaluation: list[EvaluationRef] = Field(
        default_factory=list, description="Evaluation results for the model version"
    )
    approval: ApprovalRef | None = Field(None, description="Governance approval record")
    is_reproducible: bool = Field(
        ..., description="True if all mandatory reproducibility elements are present"
    )
    missing_elements: list[str] = Field(
        default_factory=list, description="List of missing required elements if incomplete"
    )


class LineageGraphResponse(BaseModel):
    """Complete lineage graph containing nodes, edges, and optional reproducibility."""

    model_config = ConfigDict(from_attributes=True)

    root_id: str = Field(..., description="ID of the root queried entity")
    root_type: LineageNodeType = Field(..., description="Entity type of the root")
    direction: str = Field(..., description="Traversal direction: backward or forward")
    nodes: list[LineageNode] = Field(default_factory=list, description="All connected nodes")
    edges: list[LineageEdge] = Field(default_factory=list, description="Directed provenance edges")
    reproducibility: ReproducibilityPackage | None = Field(
        None, description="Reproducibility assessment (for model backward lineage)"
    )


class LineageExportFormat(enum.StrEnum):
    """Supported portable export formats for model lineage."""

    CYCLONEDX = "cyclonedx"
    MERMAID = "mermaid"
    BUNDLE = "bundle"


class LineageExportResponse(BaseModel):
    """Portable lineage export payload with deterministic SHA-256 digest."""

    model_config = ConfigDict(from_attributes=True)

    model_version_id: uuid.UUID
    format: LineageExportFormat
    content_type: str
    digest_sha256: str = Field(..., description="Deterministic SHA-256 digest of exported content")
    content: dict[str, Any] | str = Field(..., description="Exported CycloneDX, Mermaid, or Bundle")


class ImpactedModelRef(BaseModel):
    """Downstream model version impacted by an upstream dataset or base model."""

    model_id: uuid.UUID
    model_name: str
    model_version_id: uuid.UUID
    version_tag: str
    lifecycle_state: str
    project_id: uuid.UUID
    project_name: str | None = None
    team_id: uuid.UUID | None = None
    team_name: str | None = None
    is_production_critical: bool
    depth: int = Field(..., ge=1, description="Hop distance from the source asset")


class BlastRadiusReport(BaseModel):
    """Downstream impact / blast-radius analysis report."""

    source_type: LineageNodeType
    source_id: uuid.UUID
    source_label: str
    total_downstream_models: int
    production_critical_count: int
    affected_training_runs: int
    affected_datasets: int
    affected_project_ids: list[uuid.UUID] = Field(default_factory=list)
    affected_team_ids: list[uuid.UUID] = Field(default_factory=list)
    risk_level: str = Field(..., description="NONE, LOW, MEDIUM, or HIGH")
    impacted_models: list[ImpactedModelRef] = Field(default_factory=list)
