#!/usr/bin/env python3
"""ProvenanceHub Container Image Tagging and Enterprise Registry Publication Pipeline.

Validates, tags, and prepares container images for enterprise air-gapped registry mirroring.
Enforces:
1. Exact versioned immutable tags (zero 'latest' tags allowed).
2. Strict verification against empirical qualification sha256 digests (zero hypothetical digests).
3. Consistent repository prefixes under the enterprise registry (e.g., registry.provenancehub.local/provenance-hub).
4. Separate tracking for registry push and cluster deployment verification.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("publish_images")

DEFAULT_REGISTRY = "registry.provenancehub.local/provenance-hub"


@dataclass
class ImageSpecification:
    component: str
    source_image: str
    target_repo: str
    target_tag: str
    expected_digest: str
    role_description: str
    additional_tags: list[str] = field(default_factory=list)


# Canonical 6 platform components tested and qualified in RF-070
CANONICAL_COMPONENTS: list[ImageSpecification] = [
    ImageSpecification(
        component="PostgreSQL",
        source_image="postgres:16-alpine",
        target_repo="postgres",
        target_tag="16-alpine",
        expected_digest="sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685",
        role_description="Platform & MLflow relational metadata store",
    ),
    ImageSpecification(
        component="RustFS",
        source_image="rustfs/rustfs:1.0.0",
        target_repo="rustfs/rustfs",
        target_tag="1.0.0",
        expected_digest="sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff",
        role_description="Air-gapped S3-compatible high-performance object storage",
    ),
    ImageSpecification(
        component="S3-Init",
        source_image="provenance-hub/s3-init:1.0.0",
        target_repo="s3-init",
        target_tag="1.0.0",
        expected_digest="sha256:bda7b9d03518469b3f2afc69ed5d10c93438b57c827df017c0251c2673aec0db",
        role_description="Idempotent bucket provisioner & SigV4 policy configurator",
    ),
    ImageSpecification(
        component="lakeFS",
        source_image="treeverse/lakefs:1.86.0",
        target_repo="lakefs",
        target_tag="1.86.0",
        expected_digest="sha256:fb7a0d90f77e3f893e8b8c6f3be131c090f6f0160c2d6c7784c4378cf7e66ea1",
        role_description="Data versioning and Git-for-data branch management",
    ),
    ImageSpecification(
        component="MLflow",
        source_image="provenancehub-mlflow:v2.17.2-offline",
        target_repo="mlflow",
        target_tag="v2.17.2-offline",
        expected_digest="sha256:53e02f2e8bf7544db5c71e6bd407ceefb25e9770ba02457171cce82934e96091",
        role_description="Offline experiment tracker and model artifact registrar",
        additional_tags=["v2.17.2"],
    ),
    ImageSpecification(
        component="Platform-API",
        source_image="provenance-hub/platform-api:1.0.0",
        target_repo="platform-api",
        target_tag="1.0.0",
        expected_digest="sha256:390901063d76382773db21cb80ffe0dc79510d0069346f0cc353bc628f8a89b3",
        role_description="Core FastAPI engine, DB migrations, and DR backup CLI",
    ),
]


def run_docker_command(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, check=False)


def inspect_image(image_ref: str) -> dict[str, Any] | None:
    proc = run_docker_command(["docker", "inspect", image_ref])
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
        return data[0] if data else None
    except Exception as exc:
        logger.error(f"Failed to parse inspect output for {image_ref}: {exc}")
        return None


def validate_and_tag_image(
    spec: ImageSpecification,
    registry: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    # Enforce no 'latest'
    if spec.target_tag == "latest" or ":latest" in spec.target_repo:
        raise ValueError(f"Tag 'latest' is strictly prohibited for {spec.component}")

    insp = inspect_image(spec.source_image)
    if not insp:
        raise RuntimeError(
            f"Source image {spec.source_image} for {spec.component} is missing from local Docker engine!"
        )

    image_id = insp.get("Id", "")
    repo_digests = insp.get("RepoDigests", [])
    descriptor_digest = insp.get("Descriptor", {}).get("digest", "")

    # Digest verification: must match either Id, descriptor digest, or one of RepoDigests
    matches = (
        (image_id == spec.expected_digest)
        or (descriptor_digest == spec.expected_digest)
        or any(spec.expected_digest in rd for rd in repo_digests)
    )

    if not matches:
        raise ValueError(
            f"Digest mismatch for {spec.component}! Expected {spec.expected_digest}, "
            f"found ID: {image_id}, RepoDigests: {repo_digests}"
        )

    target_full_ref = f"{registry}/{spec.target_repo}:{spec.target_tag}"

    logger.info(f"[{spec.component}] Validated digest: {spec.expected_digest}")
    logger.info(f"[{spec.component}] Mapping: {spec.source_image} -> {target_full_ref}")

    all_target_tags = [target_full_ref]
    for add_tag in spec.additional_tags:
        all_target_tags.append(f"{registry}/{spec.target_repo}:{add_tag}")

    if not dry_run:
        for tag in all_target_tags:
            tag_proc = run_docker_command(["docker", "tag", spec.source_image, tag])
            if tag_proc.returncode != 0:
                raise RuntimeError(f"Failed to tag {spec.source_image} as {tag}: {tag_proc.stderr}")
            logger.info(f"[{spec.component}] Successfully tagged: {tag}")
    else:
        logger.info(f"[{spec.component}] [DRY-RUN] Tagging skipped.")

    return {
        "component": spec.component,
        "source_image": spec.source_image,
        "registry_image": target_full_ref,
        "additional_tags": all_target_tags[1:],
        "digest": spec.expected_digest,
        "image_id": image_id,
        "role": spec.role_description,
        "status": "VALIDATED_AND_TAGGED" if not dry_run else "DRY_RUN_VALIDATED",
    }


def push_image(registry_image: str) -> dict[str, Any]:
    logger.info(f"Attempting to push {registry_image}...")
    proc = run_docker_command(["docker", "push", registry_image])
    if proc.returncode != 0:
        logger.warning(f"Push to {registry_image} failed: {proc.stderr.strip()}")
        return {
            "image": registry_image,
            "pushed": False,
            "error": proc.stderr.strip(),
        }
    logger.info(f"Successfully pushed: {registry_image}")
    return {
        "image": registry_image,
        "pushed": True,
        "output": proc.stdout.strip(),
    }


def format_markdown_table(results: list[dict[str, Any]]) -> str:
    lines = [
        "| مؤلفه (Component) | تصویر مبدأ (Source Image) | تصویر رجیستری (Registry Image) | Digest / شناسه معتبر | نقش در پلتفرم (Role) | وضعیت (Status) |",
        "|:---|:---|:---|:---|:---|:---|",
    ]
    for r in results:
        lines.append(
            f"| **{r['component']}** | `{r['source_image']}` | `{r['registry_image']}` | `{r['digest']}` | {r['role']} | `{r['status']}` |"
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Tag and publish verified platform images to enterprise registry."
    )
    parser.add_argument(
        "--registry",
        default=DEFAULT_REGISTRY,
        help=f"Enterprise registry prefix (default: {DEFAULT_REGISTRY})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate images and digests without creating Docker tags",
    )
    parser.add_argument(
        "--push",
        action="store_true",
        help="Push tagged images to the enterprise registry (requires network/credentials)",
    )
    parser.add_argument(
        "--output-json",
        help="Path to write JSON mapping results",
    )
    args = parser.parse_args()

    logger.info(f"Starting image publication pipeline for registry: {args.registry}")
    results = []

    for spec in CANONICAL_COMPONENTS:
        res = validate_and_tag_image(spec, args.registry, dry_run=args.dry_run)
        results.append(res)

    if args.push:
        logger.info("Executing push stage...")
        for r in results:
            push_res = push_image(r["registry_image"])
            r["push_result"] = push_res
            for add_tag in r.get("additional_tags", []):
                add_push = push_image(add_tag)
                r.setdefault("additional_push_results", []).append(add_push)

    table_md = format_markdown_table(results)
    print("\n" + "=" * 80)
    print("CANONICAL IMAGE MAPPING AND DIGEST VERIFICATION REPORT")
    print("=" * 80)
    print(table_md)
    print("=" * 80 + "\n")

    if args.output_json:
        with open(args.output_json, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        logger.info(f"Wrote JSON report to: {args.output_json}")


if __name__ == "__main__":
    main()
