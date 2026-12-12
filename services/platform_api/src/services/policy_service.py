"""Declarative governance policy evaluation service."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.models.enums import ApprovalDecision
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.policy import (
    GovernancePolicySpec,
    PolicyEvaluationReport,
    PolicyRuleResult,
    PolicySeverity,
)
from services.platform_api.src.services.lineage_service import LineageService
from services.platform_api.src.services.model_service import ModelService

_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)


class PolicyService:
    """Evaluates model versions against declarative AI governance policies."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _extract_markdown_headings(markdown: str | None) -> set[str]:
        if not markdown:
            return set()
        return {m.group(1).strip().lower() for m in _HEADING_RE.finditer(markdown)}

    @staticmethod
    def _add_rule(
        results: list[PolicyRuleResult],
        *,
        rule_id: str,
        description: str,
        passed: bool,
        message: str,
        severity: PolicySeverity = PolicySeverity.ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        results.append(
            PolicyRuleResult(
                rule_id=rule_id,
                description=description,
                severity=severity,
                passed=passed,
                message=message,
                details=details or {},
            )
        )

    async def evaluate_model_version(
        self,
        model_version_id: uuid.UUID,
        policy: GovernancePolicySpec,
        current_user: User,
    ) -> PolicyEvaluationReport:
        """Evaluate a ModelVersion against the given GovernancePolicySpec."""
        model_service = ModelService(self.session)
        mv = await model_service.get_model_version(model_version_id)
        model = await model_service.get_model(mv.model_id, current_user=current_user)

        lineage_service = LineageService(self.session)
        graph = await lineage_service.trace_model_version_backward(model_version_id)
        repro = graph.reproducibility

        results: list[PolicyRuleResult] = []

        # 1. Lifecycle state rule
        disallowed = {s.value for s in policy.disallow_lifecycle_states}
        state_ok = mv.lifecycle_state.value not in disallowed
        self._add_rule(
            results,
            rule_id="lifecycle_state_allowed",
            description="Model version lifecycle state must not be disallowed.",
            passed=state_ok,
            message=(
                f"Lifecycle state '{mv.lifecycle_state.value}' is allowed."
                if state_ok
                else f"Lifecycle state '{mv.lifecycle_state.value}' is disallowed by policy."
            ),
            details={"lifecycle_state": mv.lifecycle_state.value},
        )

        # 2. Artifact checksum rule
        if policy.require_checksum:
            has_checksum = bool(mv.weights_checksum_sha256)
            self._add_rule(
                results,
                rule_id="artifact_checksum_present",
                description="Model version must have a registered SHA-256 checksum.",
                passed=has_checksum,
                message=(
                    "SHA-256 weights checksum is recorded."
                    if has_checksum
                    else "Missing SHA-256 weights checksum."
                ),
            )

        # 3. Approval rule
        if policy.require_approval:
            decision = repro.approval.decision if (repro and repro.approval) else None
            approved = decision == ApprovalDecision.APPROVED.value
            self._add_rule(
                results,
                rule_id="formal_approval_granted",
                description="Model version must have an APPROVED governance decision.",
                passed=approved,
                message=(
                    "Formal approval decision is APPROVED."
                    if approved
                    else f"Approval decision is '{decision or 'MISSING'}' (expected APPROVED)."
                ),
                details={"decision": decision},
            )

        # 4. Minimum passed evaluations rule
        evals = repro.evaluation if repro else []
        passed_evals = [ev for ev in evals if ev.status == "PASSED"]
        if policy.min_passed_evaluations > 0:
            eval_count_ok = len(passed_evals) >= policy.min_passed_evaluations
            self._add_rule(
                results,
                rule_id="min_passed_evaluations",
                description=f"At least {policy.min_passed_evaluations} PASSED evaluation(s) required.",
                passed=eval_count_ok,
                message=(
                    f"Found {len(passed_evals)} PASSED evaluation(s)."
                    if eval_count_ok
                    else (
                        f"Found {len(passed_evals)} PASSED evaluation(s), "
                        f"expected at least {policy.min_passed_evaluations}."
                    )
                ),
                details={"passed_count": len(passed_evals)},
            )

        # 5. Required evaluation types
        if policy.required_eval_types:
            passed_types = {ev.eval_type.strip().lower() for ev in passed_evals}
            missing_types = [
                t for t in policy.required_eval_types if t.strip().lower() not in passed_types
            ]
            types_ok = len(missing_types) == 0
            self._add_rule(
                results,
                rule_id="required_eval_types",
                description="All required evaluation types must have a PASSED result.",
                passed=types_ok,
                message=(
                    "All required evaluation types passed."
                    if types_ok
                    else f"Missing PASSED evaluation(s) for types: {', '.join(missing_types)}."
                ),
                details={"missing_eval_types": missing_types},
            )

        # 6. Full reproducibility package
        if policy.require_reproducibility:
            is_repro = bool(repro and repro.is_reproducible)
            missing_elems = repro.missing_elements if repro else ["ReproducibilityPackage"]
            self._add_rule(
                results,
                rule_id="full_reproducibility_package",
                description="All mandatory reproducibility lineage elements must be complete.",
                passed=is_repro,
                message=(
                    "Reproducibility package is complete."
                    if is_repro
                    else f"Incomplete reproducibility elements: {', '.join(missing_elems)}."
                ),
                details={"missing_elements": missing_elems},
            )

        # 7. Model Card required sections
        if policy.required_model_card_sections:
            headings = self._extract_markdown_headings(model.model_card)
            missing_sections = [
                sec
                for sec in policy.required_model_card_sections
                if sec.strip().lower() not in headings
            ]
            sections_ok = len(missing_sections) == 0
            self._add_rule(
                results,
                rule_id="model_card_required_sections",
                description="Model Card must document all required Markdown sections.",
                passed=sections_ok,
                message=(
                    "All required Model Card sections are present."
                    if sections_ok
                    else f"Missing Model Card sections: {', '.join(missing_sections)}."
                ),
                details={"missing_sections": missing_sections},
            )

        # 8. Allowed quantizations
        if policy.allowed_quantizations is not None:
            allowed_q = {q.strip().lower() for q in policy.allowed_quantizations}
            current_q = (mv.quantization or "none").strip().lower()
            quant_ok = current_q in allowed_q
            self._add_rule(
                results,
                rule_id="allowed_quantization",
                description="Model quantization must match policy allowlist.",
                passed=quant_ok,
                message=(
                    f"Quantization '{mv.quantization or 'none'}' is allowed."
                    if quant_ok
                    else f"Quantization '{mv.quantization or 'none'}' is not in allowlist."
                ),
                details={"quantization": mv.quantization},
            )

        total_rules = len(results)
        passed_rules = sum(1 for r in results if r.passed)
        failed_rules = total_rules - passed_rules
        overall_passed = all(
            r.passed for r in results if r.severity == PolicySeverity.ERROR
        )
        score = round(passed_rules / total_rules, 4) if total_rules > 0 else 1.0

        return PolicyEvaluationReport(
            model_id=model.id,
            model_name=model.name,
            model_version_id=mv.id,
            version_tag=mv.version_tag,
            policy_name=policy.policy_name,
            passed=overall_passed,
            score=score,
            total_rules=total_rules,
            passed_rules=passed_rules,
            failed_rules=failed_rules,
            results=results,
        )
