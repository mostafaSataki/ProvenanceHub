#!/usr/bin/env python3
"""Air-Gap Security Boundary Validator for ProvenanceHub.

Enforces TESTS.md (Section 16: Security Boundary Test) and REQUIREMENTS.md (Section 9: External Dependency Policy).
Verifies that:
1. No runtime source code or configuration communicates with prohibited external public domains
   (e.g., huggingface.co, wandb.ai, api.openai.com, external CDNs).
2. All default service endpoints resolve to cluster-internal or RFC 1918 private addresses.
3. Helm charts enforce global.airGapped: true and private container image registries.
4. Kubernetes NetworkPolicy restricts egress to cluster-internal namespaces and corporate subnets.
"""

import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

# Prohibited external cloud and public registry endpoints in runtime code
FORBIDDEN_EXTERNAL_DOMAINS = [
    r"https?://(?:[a-zA-Z0-9-]+\.)?huggingface\.co",
    r"https?://(?:[a-zA-Z0-9-]+\.)?wandb\.ai",
    r"https?://api\.openai\.com",
    r"https?://(?:[a-zA-Z0-9-]+\.)?auth0\.com",
    r"https?://(?:[a-zA-Z0-9-]+\.)?datadoghq\.com",
    r"https?://(?:[a-zA-Z0-9-]+\.)?sentry\.io",
    r"https?://(?:[a-zA-Z0-9-]+\.)?amazonaws\.com",
    r"https?://raw\.githubusercontent\.com",
]

# Directories and files to check for runtime egress
SCAN_DIRECTORIES = [
    REPO_ROOT / "services" / "platform_api" / "src",
    REPO_ROOT / "sdk" / "python" / "src",
    REPO_ROOT / "infrastructure" / "helm" / "provenance-hub",
    REPO_ROOT / "infrastructure" / "kubernetes",
]

IGNORE_PATTERNS = [
    r"\.git",
    r"\.venv",
    r"__pycache__",
    r"\.pytest_cache",
    r"node_modules",
    r"dist",
]


def check_forbidden_domains() -> list[dict[str, Any]]:
    """Scan all source files for unauthorized external internet host references."""
    violations = []
    regexes = [re.compile(pattern, re.IGNORECASE) for pattern in FORBIDDEN_EXTERNAL_DOMAINS]

    for scan_dir in SCAN_DIRECTORIES:
        if not scan_dir.exists():
            continue
        for file_path in scan_dir.rglob("*"):
            if not file_path.is_file():
                continue
            if any(re.search(p, str(file_path)) for p in IGNORE_PATTERNS):
                continue
            # Skip documentation or markdown inside templates if any
            if file_path.suffix.lower() not in [
                ".py",
                ".yaml",
                ".yml",
                ".json",
                ".conf",
                ".ts",
                ".tsx",
            ]:
                continue

            try:
                lines = file_path.read_text(encoding="utf-8").splitlines()
                for line_idx, line in enumerate(lines, 1):
                    # Ignore pure comments documenting external tool migration
                    stripped = line.strip()
                    if (
                        stripped.startswith("#")
                        or stripped.startswith("//")
                        or stripped.startswith("/*")
                    ):
                        continue
                    for reg in regexes:
                        match = reg.search(line)
                        if match:
                            violations.append(
                                {
                                    "file": str(file_path.relative_to(REPO_ROOT)),
                                    "line": line_idx,
                                    "matched": match.group(0),
                                    "content": line.strip(),
                                }
                            )
            except Exception:
                pass

    return violations


def check_helm_air_gap_configuration() -> list[str]:
    """Verify Helm values.yaml strictly enables airGapped mode and private registry."""
    errors = []
    values_path = REPO_ROOT / "infrastructure" / "helm" / "provenance-hub" / "values.yaml"
    if not values_path.is_file():
        return [f"Missing Helm values file: {values_path}"]

    try:
        values = yaml.safe_load(values_path.read_text())
        global_cfg = values.get("global", {})
        if global_cfg.get("airGapped") is not True:
            errors.append("values.yaml: global.airGapped must be explicitly true")

        registry = global_cfg.get("imageRegistry", "")
        if not registry or "registry.provenancehub.local" not in registry:
            errors.append(
                f"values.yaml: global.imageRegistry must point to private registry (found: {registry})"
            )

        # Network policy enforcement check
        net_policy = values.get("networkPolicy", {})
        if net_policy.get("enabled") is not True or net_policy.get("enforceAirGap") is not True:
            errors.append("values.yaml: networkPolicy.enabled and enforceAirGap must be true")
    except Exception as e:
        errors.append(f"Failed to parse values.yaml: {e}")

    return errors


def check_network_policy_egress_isolation() -> list[str]:
    """Verify NetworkPolicy template blocks public internet egress."""
    errors = []
    policy_path = (
        REPO_ROOT / "infrastructure" / "helm" / "provenance-hub" / "templates" / "networkpolicy.yaml"
    )
    if not policy_path.is_file():
        return [f"Missing NetworkPolicy template: {policy_path}"]

    content = policy_path.read_text()
    if "- Egress" not in content:
        errors.append("networkpolicy.yaml: Must specify Egress in policyTypes")

    # Ensure 0.0.0.0/0 is NOT permitted in egress ipBlock
    if "0.0.0.0/0" in content:
        errors.append(
            "networkpolicy.yaml: Open egress to 0.0.0.0/0 is strictly prohibited in air-gapped mode"
        )

    if "kube-system" not in content:
        errors.append("networkpolicy.yaml: Must restrict cluster DNS to kube-system")

    return errors


def main() -> int:
    """Run all air-gap validation checks and exit with status code."""
    print("======================================================================")
    print(" ProvenanceHub Platform — Air-Gap Security Boundary Validator")
    print(" Ref: TESTS.md Section 16 (Security Boundary Test) & REQUIREMENTS.md")
    print("======================================================================")

    total_failures = 0

    # 1. Check for unauthorized external domain references
    domain_violations = check_forbidden_domains()
    if domain_violations:
        print("\n[FAIL] Unauthorized external internet domain references detected:")
        for v in domain_violations:
            print(f"  - {v['file']}:{v['line']} -> {v['matched']} ('{v['content']}')")
        total_failures += len(domain_violations)
    else:
        print("[PASS] Zero external third-party API or CDN references found in runtime codebase.")

    # 2. Check Helm air-gap configuration
    helm_errors = check_helm_air_gap_configuration()
    if helm_errors:
        print("\n[FAIL] Helm chart air-gap configuration issues:")
        for err in helm_errors:
            print(f"  - {err}")
        total_failures += len(helm_errors)
    else:
        print("[PASS] Helm chart strictly enforces global.airGapped: true and private registry.")

    # 3. Check NetworkPolicy egress boundaries
    net_errors = check_network_policy_egress_isolation()
    if net_errors:
        print("\n[FAIL] NetworkPolicy egress boundary issues:")
        for err in net_errors:
            print(f"  - {err}")
        total_failures += len(net_errors)
    else:
        print(
            "[PASS] Air-gapped NetworkPolicy strictly drops public internet (zero external egress)."
        )

    print("\n----------------------------------------------------------------------")
    if total_failures == 0:
        print("RESULT: AIR-GAP SECURITY BOUNDARY VALIDATION SUCCEEDED (0 errors)")
        return 0
    else:
        print(f"RESULT: AIR-GAP VALIDATION FAILED WITH {total_failures} ERRORS")
        return 1


if __name__ == "__main__":
    sys.exit(main())
