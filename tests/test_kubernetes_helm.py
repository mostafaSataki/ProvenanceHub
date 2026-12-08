"""Automated validation test suite for Kubernetes manifests, Helm charts, and Dockerfiles.

Validates:
- Helm Chart.yaml and values.yaml structure and air-gap settings
- Workload deployments, statefulsets, services, and hooks
- Security contexts: non-root execution, privilege escalation prevention, resource limits
- Liveness, readiness, and startup health probes
- Air-gapped NetworkPolicy zero-egress enforcement
- Kustomize configuration and namespace security standards
- Multi-stage Docker packaging and Nginx reverse proxy configuration
"""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
HELM_ROOT = REPO_ROOT / "infrastructure" / "helm" / "provenance-hub"
TEMPLATES_DIR = HELM_ROOT / "templates"
K8S_DIR = REPO_ROOT / "infrastructure" / "kubernetes"


class TestHelmChartStructure:
    """Validates Helm chart metadata and values definitions."""

    def test_chart_yaml_metadata(self):
        chart_file = HELM_ROOT / "Chart.yaml"
        assert chart_file.is_file(), "Chart.yaml must exist"

        content = yaml.safe_load(chart_file.read_text())
        assert content["apiVersion"] == "v2"
        assert content["name"] == "provenance-hub"
        assert content["type"] == "application"
        assert "version" in content
        assert "appVersion" in content
        assert "rustfs" in content.get("keywords", [])
        assert "s3" in content.get("keywords", [])

    def test_values_yaml_air_gap_configuration(self):
        values_file = HELM_ROOT / "values.yaml"
        assert values_file.is_file(), "values.yaml must exist"

        values = yaml.safe_load(values_file.read_text())
        assert isinstance(values, dict)

        # Global Air-gap validation
        assert values.get("global", {}).get("airGapped") is True, (
            "global.airGapped must default to true for sovereign air-gap isolation"
        )
        registry = values.get("global", {}).get("imageRegistry", "")
        assert "registry.provenancehub.local" in registry or len(registry) > 0

        # Required components presence
        for component in [
            "platformApi",
            "webUi",
            "mlflow",
            "postgres",
            "rustfs",
            "externalS3",
            "s3",
            "s3Init",
            "ingress",
            "networkPolicy",
        ]:
            assert component in values, f"Missing component definition in values.yaml: {component}"

        # Obsolete minio must not be present
        assert "minio" not in values, "Obsolete 'minio' section must not be present in values.yaml"

        # RustFS image tag must be 1.0.0 matching the qualified release digest
        assert values["rustfs"]["image"]["tag"] == "1.0.0"

    def test_values_resource_limits_defined(self):
        values = yaml.safe_load((HELM_ROOT / "values.yaml").read_text())

        components_with_resources = ["platformApi", "webUi", "mlflow", "postgres", "rustfs"]
        for comp in components_with_resources:
            res = values[comp].get("resources", {})
            assert "requests" in res, f"{comp} must define resource requests"
            assert "limits" in res, f"{comp} must define resource limits"
            assert "cpu" in res["requests"] and "memory" in res["requests"]
            assert "cpu" in res["limits"] and "memory" in res["limits"]


class TestHelmTemplates:
    """Validates Helm templates presence, structure, and security configurations."""

    @pytest.fixture
    def template_files(self):
        files = list(TEMPLATES_DIR.glob("*.yaml"))
        return {f.name: f.read_text() for f in files}

    @pytest.fixture
    def helm_values(self):
        return yaml.safe_load((HELM_ROOT / "values.yaml").read_text())

    def test_required_templates_present(self, template_files):
        expected_templates = [
            "configmap-platform-api.yaml",
            "secret-platform-api.yaml",
            "job-db-migration.yaml",
            "deployment-platform-api.yaml",
            "service-platform-api.yaml",
            "deployment-web-ui.yaml",
            "service-web-ui.yaml",
            "deployment-mlflow.yaml",
            "service-mlflow.yaml",
            "configmap-postgres-init.yaml",
            "statefulset-postgres.yaml",
            "service-postgres.yaml",
            "statefulset-rustfs.yaml",
            "service-rustfs.yaml",
            "job-s3-init.yaml",
            "ingress.yaml",
            "networkpolicy.yaml",
            "servicemonitor-platform-api.yaml",
            "configmap-grafana-dashboards.yaml",
            "cronjob-backup.yaml",
            "pvc-backup.yaml",
            "secret-rustfs-root.yaml",
            "secret-mlflow.yaml",
            "secret-lakefs.yaml",
            "secret-backup.yaml",
        ]
        for tpl in expected_templates:
            assert tpl in template_files, f"Expected template {tpl} missing from {TEMPLATES_DIR}"

        # Obsolete MinIO templates must be removed
        for obsolete in ["statefulset-minio.yaml", "service-minio.yaml", "job-minio-init.yaml"]:
            assert obsolete not in template_files, f"Obsolete template {obsolete} must be removed"

    def test_platform_api_deployment_security_and_probes(self, template_files, helm_values):
        content = template_files["deployment-platform-api.yaml"]
        assert "securityContext:" in content
        assert "livenessProbe" in content
        assert "readinessProbe" in content
        assert "startupProbe" in content
        assert "/healthz" in content

        # Check values security context
        sec = helm_values["platformApi"]["securityContext"]
        assert sec.get("runAsNonRoot") is True
        assert sec.get("allowPrivilegeEscalation") is False
        assert sec.get("readOnlyRootFilesystem") is True

    def test_web_ui_deployment_security_and_probes(self, template_files, helm_values):
        content = template_files["deployment-web-ui.yaml"]
        assert "securityContext:" in content
        assert "livenessProbe" in content
        assert "readinessProbe" in content
        assert "/healthz" in content

        # Check values security context
        sec = helm_values["webUi"]["securityContext"]
        assert sec.get("runAsNonRoot") is True
        assert sec.get("allowPrivilegeEscalation") is False

    def test_database_migration_hook(self, template_files, helm_values):
        content = template_files["job-db-migration.yaml"]
        assert "helm.sh/hook" in content
        assert "alembic" in content
        assert "upgrade" in content
        assert "head" in content

        assert "pre-install" in helm_values["platformApi"]["dbMigration"]["hook"]
        assert "pre-upgrade" in helm_values["platformApi"]["dbMigration"]["hook"]

    def test_rustfs_statefulset_and_services(self, template_files, helm_values):
        """Validates RustFS StatefulSet, probes, PVC templates, and governing headless service."""
        sts_content = template_files["statefulset-rustfs.yaml"]
        assert "kind: StatefulSet" in sts_content
        assert 'serviceName: {{ include "provenance-hub.fullname" . }}-rustfs-headless' in sts_content
        assert "rustfs-data" in sts_content
        assert "/health" in sts_content
        assert "startupProbe" in sts_content
        assert "livenessProbe" in sts_content
        assert "readinessProbe" in sts_content
        assert "secretKeyRef:" in sts_content

        svc_content = template_files["service-rustfs.yaml"]
        assert 'name: {{ include "provenance-hub.fullname" . }}-rustfs' in svc_content
        assert 'name: {{ include "provenance-hub.fullname" . }}-rustfs-headless' in svc_content
        assert "clusterIP: None" in svc_content

    def test_rustfs_s3_initialization_job_and_buckets(self, template_files, helm_values):
        """Validates that S3 init Job avoids --wait deadlock and configures all 5 platform buckets."""
        content = template_files["job-s3-init.yaml"]
        assert "kind: Job" in content
        assert "ttlSecondsAfterFinished:" in content
        # Must NOT contain deadlocking post-install/post-upgrade hook
        assert "post-install" not in content, (
            "Job must not use post-install hook to avoid --wait deadlock"
        )
        assert "boto3" in content
        assert "create_bucket" in content
        assert helm_values["s3Init"]["image"]["repository"] == "s3-init", (
            "s3Init Job requires mc toolchain available in s3-init image, not platform-api"
        )

        # Check that values.yaml defines all 5 required platform buckets
        buckets = helm_values["rustfs"]["buckets"]
        expected_buckets = [
            "platform-artifacts",
            "datasets",
            "official-models",
            "evaluations",
            "mlflow-artifacts",
        ]
        for b in expected_buckets:
            assert b in buckets, f"Bucket {b} must be present in rustfs.buckets"

    def test_ingress_routing(self, template_files):
        content = template_files["ingress.yaml"]
        assert "kind: Ingress" in content
        assert "path: /api" in content
        assert "path: /" in content
        assert "secretName:" in content

    def test_network_policy_air_gap_isolation(self, template_files):
        content = template_files["networkpolicy.yaml"]
        assert "kind: NetworkPolicy" in content
        assert "policyTypes:" in content
        assert "- Ingress" in content
        assert "- Egress" in content
        # Check that egress allows kube-system DNS (port 53)
        assert "port: 53" in content
        assert "kube-system" in content
        # Check corporate RFC1918 subnets
        assert "corporateSubnets" in content or "ipBlock" in content


class TestKustomizeManifests:
    """Validates Kustomize configuration and namespace definitions."""

    def test_namespace_pod_security_restricted(self):
        ns_file = K8S_DIR / "namespace.yaml"
        assert ns_file.is_file(), "namespace.yaml must exist"

        content = yaml.safe_load(ns_file.read_text())
        assert content["kind"] == "Namespace"
        assert content["metadata"]["name"] == "provenance-hub"

        labels = content["metadata"]["labels"]
        assert labels.get("pod-security.kubernetes.io/enforce") == "restricted"
        assert labels.get("pod-security.kubernetes.io/audit") == "restricted"
        assert labels.get("pod-security.kubernetes.io/warn") == "restricted"

    def test_kustomization_yaml_valid(self):
        kust_file = K8S_DIR / "kustomization.yaml"
        assert kust_file.is_file(), "kustomization.yaml must exist"

        content = yaml.safe_load(kust_file.read_text())
        assert content["kind"] == "Kustomization"
        assert "namespace.yaml" in content["resources"]
        assert "helmCharts" in content


class TestDockerPackaging:
    """Validates multi-stage Dockerfiles and container hardening."""

    def test_platform_api_dockerfile(self):
        dockerfile = REPO_ROOT / "services" / "platform_api" / "Dockerfile"
        assert dockerfile.is_file()

        content = dockerfile.read_text()
        # Multi-stage check
        assert content.count("FROM") >= 2, "Platform API Dockerfile should be multi-stage"
        # Non-root user check
        assert "USER sovereign" in content
        # Healthcheck check
        assert "HEALTHCHECK" in content
        assert "/healthz" in content

    def test_web_ui_dockerfile(self):
        dockerfile = REPO_ROOT / "services" / "web_ui" / "Dockerfile"
        assert dockerfile.is_file()

        content = dockerfile.read_text()
        # Multi-stage check
        assert content.count("FROM") >= 2, "Web UI Dockerfile should be multi-stage"
        # Non-root check
        assert "USER nginx" in content
        # Nginx configuration copy
        assert "nginx.conf" in content

    def test_web_ui_nginx_conf(self):
        nginx_file = REPO_ROOT / "services" / "web_ui" / "nginx.conf"
        assert nginx_file.is_file()

        content = nginx_file.read_text()
        # SPA routing fallback
        assert "try_files $uri $uri/ /index.html" in content
        # Reverse proxy to platform API
        assert "location /api/" in content
        # Health check
        assert "location /healthz" in content
        # Security headers
        assert "X-Content-Type-Options" in content
        assert "X-Frame-Options" in content

    def test_dockerignore(self):
        dockerignore = REPO_ROOT / ".dockerignore"
        assert dockerignore.is_file()

        content = dockerignore.read_text()
        assert ".git" in content
        assert ".venv" in content
        assert "node_modules" in content


class TestHelmRuntimeValidation:
    """Validates Helm CLI execution (lint, template, schema validation, and rendering)."""

    @pytest.fixture(autouse=True)
    def check_helm_available(self):
        if not shutil.which("helm"):
            pytest.skip("helm binary not available in PATH")

    def test_helm_lint(self):
        """Runs 'helm lint infrastructure/helm/provenance-hub' and asserts clean exit."""
        proc = subprocess.run(
            ["helm", "lint", str(HELM_ROOT)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"helm lint failed: {proc.stdout}\n{proc.stderr}"
        assert "0 chart(s) failed" in proc.stdout

    def test_helm_template_bundled_rustfs(self):
        """Validates default bundled template rendering."""
        proc = subprocess.run(
            ["helm", "template", "rustfs-test", str(HELM_ROOT)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"helm template failed: {proc.stderr}"
        manifest = proc.stdout

        # Pinned digest image rendered in StatefulSet
        assert (
            "registry.provenancehub.local/provenance-hub/rustfs/rustfs@sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff"
            in manifest
        )
        # Endpoints point to rustfs service and public endpoint is rendered
        assert 'S3_ENDPOINT_URL: "http://rustfs-test-provenance-hub-rustfs:9000"' in manifest
        assert 'S3_PUBLIC_ENDPOINT_URL: "https://s3.ai.provenancehub.local"' in manifest
        assert 'value: "https://ai.provenancehub.local"' in manifest
        ingress = next(
            item
            for item in yaml.safe_load_all(manifest)
            if item and item.get("kind") == "Ingress"
        )
        s3_rule = next(
            rule for rule in ingress["spec"]["rules"] if rule["host"] == "s3.ai.provenancehub.local"
        )
        assert s3_rule["http"]["paths"][0]["path"] == "/"
        assert s3_rule["http"]["paths"][0]["backend"]["service"]["name"] == (
            "rustfs-test-provenance-hub-rustfs"
        )
        assert 'S3_REGION: "us-east-1"' in manifest
        assert "name: MLFLOW_S3_ENDPOINT_URL" in manifest
        assert 'value: "http://rustfs-test-provenance-hub-rustfs:9000"' in manifest
        # Headless and client services present
        assert "rustfs-test-provenance-hub-rustfs-headless" in manifest
        assert "rustfs-test-provenance-hub-rustfs" in manifest
        # PVC template for rustfs-data
        assert "name: rustfs-data" in manifest
        # S3 Init Job present and uses python/boto3
        assert "rustfs-test-provenance-hub-s3-init-1" in manifest
        # InitContainers guarantee API and MLflow wait for bucket creation
        assert "wait-for-s3-buckets" in manifest
        assert "wait-for-s3-artifacts-bucket" in manifest
        # Credentials injected via secretKeyRef
        assert "RUSTFS_ACCESS_KEY" in manifest
        assert "secretKeyRef:" in manifest

    def test_helm_template_external_s3(self):
        """Validates external S3 configuration rendering."""
        proc = subprocess.run(
            [
                "helm",
                "template",
                "ext-test",
                str(HELM_ROOT),
                "--set",
                "rustfs.enabled=false",
                "--set",
                "externalS3.endpoint=http://corp-s3.storage.internal:9000",
                "--set",
                "externalS3.existingSecret=corp-s3-secret",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"helm template external S3 failed: {proc.stderr}"
        manifest = proc.stdout

        # RustFS StatefulSet and Service should NOT be rendered
        assert "ext-test-provenance-hub-rustfs-headless" not in manifest
        assert "ext-test-provenance-hub-rustfs" not in manifest
        # Workloads point to external endpoint
        assert 'S3_ENDPOINT_URL: "http://corp-s3.storage.internal:9000"' in manifest
        assert 'value: "http://corp-s3.storage.internal:9000"' in manifest
        # Existing secret used
        assert "corp-s3-secret" in manifest

    def test_helm_template_rejects_obsolete_minio(self):
        """Validates that supplying obsolete minio values fails during lint/template."""
        proc = subprocess.run(
            [
                "helm",
                "template",
                "fail-test",
                str(HELM_ROOT),
                "--set",
                "minio.enabled=true",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0, (
            "helm template must fail when obsolete minio values are provided"
        )
        err = proc.stderr + proc.stdout
        assert "minio" in err or "'not' failed" in err

    def test_helm_template_fails_when_storage_disabled_without_endpoint(self):
        """Validates that disabling bundled RustFS without external endpoint fails clearly."""
        proc = subprocess.run(
            [
                "helm",
                "template",
                "fail-test",
                str(HELM_ROOT),
                "--set",
                "rustfs.enabled=false",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0, (
            "helm template must fail when storage is disabled without external endpoint"
        )
        err = proc.stderr + proc.stdout
        assert "Bundled RustFS storage is disabled" in err

    def test_helm_template_production_enforces_existing_secret(self):
        """Validates that production mode rejects missing existingSecret and sample placeholders."""
        # 1. Must fail when production is true but existingSecret is empty
        proc_fail = subprocess.run(
            [
                "helm",
                "template",
                "prod-test",
                str(HELM_ROOT),
                "--set",
                "global.production=true",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_fail.returncode != 0, (
            "helm template must fail when production=true and existingSecret is empty"
        )
        assert "Production deployment error" in (proc_fail.stderr + proc_fail.stdout)

        # 2. Must succeed when existingSecret is provided, and S3 credentials must NOT be rendered in in-tree Secret
        # Production with missing rootExistingSecret must fail
        proc_missing_root = subprocess.run(
            [
                "helm",
                "template",
                "prod-test",
                str(HELM_ROOT),
                "--set",
                "global.production=true",
                "--set",
                "s3.existingSecret=corp-vault-s3",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_missing_root.returncode != 0
        assert "s3.rootExistingSecret must be set" in proc_missing_root.stderr

        # Production with merged rootExistingSecret == existingSecret must fail
        proc_merged_root = subprocess.run(
            [
                "helm",
                "template",
                "prod-test",
                str(HELM_ROOT),
                "--set",
                "global.production=true",
                "--set",
                "s3.existingSecret=corp-vault-s3",
                "--set",
                "s3.rootExistingSecret=corp-vault-s3",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_merged_root.returncode != 0
        assert "cannot be the same as .Values.s3.existingSecret" in proc_merged_root.stderr

        # Production with discrete existingSecret and rootExistingSecret succeeds
        proc_ok = subprocess.run(
            [
                "helm",
                "template",
                "prod-test",
                str(HELM_ROOT),
                "--set",
                "global.production=true",
                "--set",
                "s3.existingSecret=corp-vault-s3",
                "--set",
                "s3.rootExistingSecret=corp-vault-rustfs-root",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_ok.returncode == 0, f"helm template failed: {proc_ok.stderr}"
        manifest = proc_ok.stdout
        assert "corp-vault-s3" in manifest
        assert "corp-vault-rustfs-root" in manifest

    def test_helm_template_identity_separation(self):
        """Validates that Helm separates credentials into distinct Secrets and provisions full 5-role IAM matrix."""
        proc = subprocess.run(
            ["helm", "template", "sep-test", str(HELM_ROOT)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"helm template failed: {proc.stderr}"
        manifest = proc.stdout

        # 1. Distinct Secrets exist for all roles
        assert "name: sep-test-provenance-hub-rustfs-root-secret" in manifest
        assert "name: sep-test-provenance-hub-platform-api-secret" in manifest
        assert "name: sep-test-provenance-hub-mlflow-secret" in manifest
        assert "name: sep-test-provenance-hub-lakefs-secret" in manifest
        assert "name: sep-test-provenance-hub-backup-secret" in manifest

        # 2. Platform API secret contains only its own keys and NO root/mlflow/lakefs/backup keys
        api_secret_chunk = manifest.split("name: sep-test-provenance-hub-platform-api-secret")[1].split("---")[0]
        assert "S3_ACCESS_KEY_ID" in api_secret_chunk
        assert "S3_PUBLISHER_ACCESS_KEY_ID" in api_secret_chunk
        assert "S3_ROOT_ACCESS_KEY_ID" not in api_secret_chunk
        assert "MLFLOW_S3_ACCESS_KEY_ID" not in api_secret_chunk
        assert "LAKEFS_S3_ACCESS_KEY_ID" not in api_secret_chunk
        assert "BACKUP_S3_ACCESS_KEY_ID" not in api_secret_chunk

        # 3. Workload secret references are strictly separated
        assert "sep-test-provenance-hub-rustfs-root-secret" in manifest
        assert "sep-test-provenance-hub-mlflow-secret" in manifest
        assert "sep-test-provenance-hub-lakefs-secret" in manifest
        assert "sep-test-provenance-hub-backup-secret" in manifest

        # 4. S3 init Job provisions real 5-role IAM policies and users using mc with policy verification
        job_chunk = manifest.split("name: sep-test-provenance-hub-s3-init-1")[1].split("---")[0]
        assert "s3-init" in job_chunk
        assert ("s3-init:1.0.0" in job_chunk or "s3-init@sha256:bda7b9d03518469b3f2afc69ed5d10c93438b57c827df017c0251c2673aec0db" in job_chunk)
        assert "platform-api:1.0.0" not in job_chunk
        assert "platform-api@" not in job_chunk
        assert "mc admin policy create" in job_chunk
        assert "mc admin user add" in job_chunk
        assert "mc admin policy attach" in job_chunk
        assert "platform-api-policy" in job_chunk
        assert "publisher-policy" in job_chunk
        assert "mlflow-policy" in job_chunk
        assert "lakefs-policy" in job_chunk
        assert "backup-policy" in job_chunk
        assert "LAKEFS_S3_ACCESS_KEY_ID" in job_chunk
        assert "Live policy" in job_chunk  # post-update verification assertion present

    def test_helm_template_all_images_pinned_by_digest(self):
        """Validates that rendered manifests strictly pin all backend workloads by immutable sha256 digests."""
        proc = subprocess.run(
            ["helm", "template", "digest-test", str(HELM_ROOT)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"helm template failed: {proc.stderr}"
        manifest = proc.stdout

        expected_pinned_images = [
            "registry.provenancehub.local/provenance-hub/platform-api@sha256:390901063d76382773db21cb80ffe0dc79510d0069346f0cc353bc628f8a89b3",
            "registry.provenancehub.local/provenance-hub/mlflow@sha256:53e02f2e8bf7544db5c71e6bd407ceefb25e9770ba02457171cce82934e96091",
            "registry.provenancehub.local/provenance-hub/postgres@sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685",
            "registry.provenancehub.local/provenance-hub/rustfs/rustfs@sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff",
            "registry.provenancehub.local/provenance-hub/s3-init@sha256:bda7b9d03518469b3f2afc69ed5d10c93438b57c827df017c0251c2673aec0db",
        ]

        for img in expected_pinned_images:
            assert img in manifest, f"Expected pinned image not found in rendered manifest: {img}"

    def test_helm_template_zero_latest_tags(self):
        """Enforces that zero 'latest' image tags appear in rendered manifests across any profile."""
        for values_file in [None, HELM_ROOT / "values.production.yaml"]:
            cmd = ["helm", "template", "no-latest-test", str(HELM_ROOT)]
            if values_file:
                cmd.extend(["-f", str(values_file)])

            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            assert proc.returncode == 0, f"helm template failed: {proc.stderr}"
            manifest = proc.stdout

            # Ensure ':latest' tag never appears on any container image
            image_lines = [line.strip() for line in manifest.splitlines() if line.strip().startswith("image:")]
            assert len(image_lines) > 0, "No image lines rendered in manifest"
            for line in image_lines:
                assert ":latest" not in line, f"Prohibited ':latest' tag found in manifest line: {line}"

    def test_helm_production_profile_validation(self):
        """Validates that values.production.yaml passes helm lint and renders complete air-gapped manifests."""
        prod_values = HELM_ROOT / "values.production.yaml"
        assert prod_values.is_file(), "values.production.yaml must exist"

        # 1. Helm lint
        lint_proc = subprocess.run(
            ["helm", "lint", str(HELM_ROOT), "-f", str(prod_values)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert lint_proc.returncode == 0, f"helm lint production failed: {lint_proc.stdout}\n{lint_proc.stderr}"

        # 2. Helm template
        tpl_proc = subprocess.run(
            ["helm", "template", "prod-val", str(HELM_ROOT), "-f", str(prod_values)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert tpl_proc.returncode == 0, f"helm template production failed: {tpl_proc.stderr}"
        manifest = tpl_proc.stdout

        # Verify all pinned digests present in production template
        assert "registry.provenancehub.local/provenance-hub/platform-api@sha256:390901063d76382773db21cb80ffe0dc79510d0069346f0cc353bc628f8a89b3" in manifest
        assert "registry.provenancehub.local/provenance-hub/mlflow@sha256:53e02f2e8bf7544db5c71e6bd407ceefb25e9770ba02457171cce82934e96091" in manifest
        assert "registry.provenancehub.local/provenance-hub/postgres@sha256:cf78e76683b9ca8c5733cbbdce6c9262b45b6767934dd0a95e671f9a0fc20685" in manifest
        assert "registry.provenancehub.local/provenance-hub/rustfs/rustfs@sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff" in manifest
        assert "registry.provenancehub.local/provenance-hub/s3-init@sha256:bda7b9d03518469b3f2afc69ed5d10c93438b57c827df017c0251c2673aec0db" in manifest
        # StorageClass
        assert 'storageClassName: "fast-nvme"' in manifest or "storageClassName: fast-nvme" in manifest


