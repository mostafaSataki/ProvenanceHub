"""Pydantic schemas for declarative AI governance policy evaluation."""

from __future__ import annotations

import enum
import uuid
from typing import Any

from pydantic import BaseModel, Field

from services.platform_api.src.models.enums import ModelLifecycleState


class PolicySeverity(enum.StrEnum):
    """Severity level of a governance policy rule."""

    ERROR = "ERROR"
    WARNING = "WARNING"


class GovernancePolicySpec(BaseModel):
    """Declarative governance policy specification for model version readiness."""

    policy_name: str = Field(
        default="enterprise-default",
        min_length=1,
        max_length=128,
        description="Human-readable policy profile name",
    )
    require_checksum: bool = Field(
        default=True,
        description="Require a non-empty SHA-256 weights checksum",
    )
    require_approval: bool = Field(
        default=True,
        description="Require formal ApprovalDecision.APPROVED record",
    )
    require_reproducibility: bool = Field(
        default=False,
        description="Require complete ReproducibilityPackage (Git, dataset, run, checksum, approval)",
    )
    min_passed_evaluations: int = Field(
        default=1,
        ge=0,
        le=50,
        description="Minimum number of PASSED evaluations required",
    )
    required_eval_types: list[str] = Field(
        default_factory=list,
        description="Evaluation types that must have at least one PASSED evaluation",
    )
    required_model_card_sections: list[str] = Field(
        default_factory=list,
        description="Markdown heading titles required in the parent model's Model Card",
    )
    disallow_lifecycle_states: list[ModelLifecycleState] = Field(
        default_factory=lambda: [
            ModelLifecycleState.REJECTED,
            ModelLifecycleState.DEPRECATED,
            ModelLifecycleState.ARCHIVED,
        ],
        description="Lifecycle states blocked by this policy",
    )
    allowed_quantizations: list[str] | None = Field(
        default=None,
        description="Optional allowlist of quantization schemes (e.g. ['none', 'FP8'])",
    )


class PolicyRuleResult(BaseModel):
    """Evaluation outcome for a single governance rule."""

    rule_id: str
    description: str
    severity: PolicySeverity = PolicySeverity.ERROR
    passed: bool
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class PolicyEvaluationReport(BaseModel):
    """Aggregated governance policy compliance report for a ModelVersion."""

    model_id: uuid.UUID
    model_name: str
    model_version_id: uuid.UUID
    version_tag: str
    policy_name: str
    passed: bool
    score: float
    total_rules: int
    passed_rules: int
    failed_rules: int
    results: list[PolicyRuleResult] = Field(default_factory=list)
