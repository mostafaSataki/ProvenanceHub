# ProvenanceHub Platform Helm Chart

This Helm chart deploys the enterprise air-gapped ProvenanceHub platform on Kubernetes.

## Architecture & Storage (D-05)

The chart provides two S3 storage topology modes:

1. **Bundled Single-Node RustFS (`rustfs.enabled: true`)**:
   - Deploys RustFS as a single-replica `StatefulSet` (`statefulset-rustfs.yaml`) backed by a Dedicated PersistentVolumeClaim (`rustfs-data`).
   - Governed by a headless `Service` (`<release>-provenance-hub-rustfs-headless`) for stable network identity and exposed via ClusterIP `Service` (`<release>-provenance-hub-rustfs`) on ports 9000 (S3 API) and 9001 (Console).
   - **Topology & Qualification Note**: The bundled single-node deployment is explicitly non-HA and intended for single-node / development / isolated environments. For high availability (HA) in production, deploy external clustered RustFS or enterprise S3 storage and configure `externalS3` mode below.

2. **External S3 Endpoint (`rustfs.enabled: false`, `externalS3.endpoint: "..."`)**:
   - Bypasses the internal StatefulSet and configures Platform API, MLflow, and backup workers to connect directly to an external enterprise S3 / RustFS cluster.
   - Requires setting `externalS3.endpoint` (and optionally `externalS3.region` and `s3.existingSecret`).
   - Fails fast at chart render time if `rustfs.enabled` is false and no external endpoint is supplied.

## Resource Renaming & PVC Retention Strategy

When upgrading an existing installation that previously ran MinIO:
- The previous MinIO `StatefulSet` was named `<release>-provenance-hub-minio` and bound to PVCs matching the volume claim template `export-<release>-provenance-hub-minio-0`.
- The new RustFS `StatefulSet` is named `<release>-provenance-hub-rustfs` and binds to new PVCs named `rustfs-data-<release>-provenance-hub-rustfs-0`.
- **PVC Preservation**: Kubernetes StatefulSets do not delete PersistentVolumeClaims upon deletion or renaming. The original MinIO PVC (`export-...`) remains intact and accessible in the namespace.
- **Migration & Rollback**: Source data in the old PVC is preserved for migration tooling (`scripts/migrate_object_storage.py` under RF-060) or rollback procedures. Old data is never overwritten or deleted by chart upgrade.

## Hook and Readiness Ordering (No `--wait` Deadlock)

Previous releases utilized a `post-install,post-upgrade` hook for bucket creation. Under `helm install/upgrade --wait`, Helm waited for all Deployment and StatefulSet pods to achieve the `Ready` status before executing post-install hooks. If application pods require bucket availability or readiness probes check S3, this creates a circular dependency deadlock.

In this chart:
- `job-s3-init.yaml` is deployed as an idempotent standard `Job` during the release phase (named with the release revision `<release>-s3-init-<revision>` and `ttlSecondsAfterFinished: 120`).
- The job executes bounded retry loops (up to 30 attempts, 60s total) waiting for the S3 endpoint to become responsive before creating the declared platform buckets:
  - `platform-artifacts`
  - `datasets`
  - `official-models`
  - `evaluations`
  - `mlflow-artifacts`
- **InitContainer Dependency Guarantee**: To guarantee execution order without hook deadlocks, `platform-api` and `mlflow` pods include a `wait-for-s3-buckets` initContainer. The initContainer repeatedly polls `head_bucket` on required buckets before the main containers start. If `job-s3-init` fails or is delayed, the initContainer times out and fails, preventing the pods from becoming Ready and causing `helm --wait` to fail cleanly and informatively.

## lakeFS External Storage Configuration

- **lakeFS**: When connecting lakeFS to RustFS S3 blockstore, set `blockstore.type: "s3"`, `blockstore.s3.endpoint: "http://<release>-provenance-hub-rustfs:9000"`, `blockstore.s3.force_path_style: true`, and inject credentials from `s3.existingSecret`.

## Values Configuration Reference

| Parameter | Description | Default |
|---|---|---|
| `global.airGapped` | Enforces zero public egress and local registry | `true` |
| `global.production` | When true, enforces `s3.existingSecret` and rejects sample credentials | `false` |
| `global.imageRegistry` | Private container registry prefix | `registry.provenancehub.local/provenance-hub` |
| `rustfs.enabled` | Deploy bundled internal RustFS StatefulSet | `true` |
| `rustfs.image.repository` | RustFS container repository | `rustfs/rustfs` |
| `rustfs.image.tag` | RustFS version tag | `1.0.0` |
| `rustfs.image.digest` | Pinned image SHA-256 digest | `sha256:8cc9801755448b71a786705ce76692c77e14936cccd87cf2fc31842e58f4d1ff` |
| `rustfs.persistence.size` | PVC capacity for RustFS data | `500Gi` |
| `rustfs.buckets` | Platform buckets to initialize idempotently | 5 core platform buckets |
| `externalS3.endpoint` | External S3 endpoint if rustfs.enabled is false | `""` |
| `s3.existingSecret` | Mandatory in production: Pre-existing Secret for S3 keys | `""` |
| `s3.publicEndpointUrl` | Browser-reachable S3 API origin; must use the S3 path root for SigV4 | `""` (bundled mode uses `https://s3.ai.provenancehub.local`) |
| `s3.corsAllowedOrigins` | Explicit browser UI origins permitted for presigned GET/PUT | `["https://ai.provenancehub.local"]` |
| `ingress.s3Host` | Dedicated bundled RustFS API hostname; DNS and TLS certificate must cover it | `s3.ai.provenancehub.local` |
| `ingress.tls.s3SecretName` | TLS Secret for the dedicated S3 hostname | `provenance-hub-s3-tls` |

The bundled S3 Ingress routes `/` at `ingress.s3Host` directly to RustFS. Do not add an `/s3` path rewrite: it changes the request path used by SigV4. The S3 init Job sets CORS only when a bucket has no CORS configuration; an incompatible existing configuration fails visibly and must be reviewed. Before production use, verify the hostname, certificate, CORS preflight, and presigned PUT/GET from the actual UI origin.
