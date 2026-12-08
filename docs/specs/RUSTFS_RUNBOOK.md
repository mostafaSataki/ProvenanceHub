# MinIO to RustFS Migration — Operational Runbook (RF-080)

**Document ID:** RUNBOOK-RF080-CUTOVER-ROLLBACK  
**Target Environment:** ProvenanceHub Enterprise Platform (Local Compose / Air-Gapped Kubernetes)  
**Security Boundary:** Air-Gapped On-Premises, Zero External Network Egress  
**Prerequisites:** Completed RF-000 through RF-070 qualification; successful strict preflight check

---

## 1. Overview and Operational Principles

This runbook specifies the precise, step-by-step procedures for transitioning object storage from legacy MinIO to enterprise RustFS S3, as well as deterministic rollback procedures.

### Core Safety Rules
1. **Never mutate source data during maintenance window:** Source MinIO storage volume (`docker_minio_data` / source PVC) is mounted in **read-only mode (`:ro`)** during cutover via `docker-compose.minio-source.yml`.
2. **Discrete environment credentials & Compose binding:** Source and target access keys and secrets must be segregated in separate environment variables. `TARGET_S3_*` must be bound to `S3_ROOT_*` so that the Compose RustFS service launches with identical credentials.
3. **Target volume persistence:** Data must sync directly into the persistent target volume (`docker_rustfs_data`), never into ephemeral or anonymous containers.
4. **Complete write freeze:** All write paths (Platform API, MLflow, lakeFS, workers) must be quiesced before data transfer begins.
5. **3-Database atomic backup:** Atomic backups of `platform_db`, `mlflow_db`, and `lakefs_db` must be verified in `backups/` before any metadata or storage mutation.
6. **Dual-phase verification:** No cutover is permitted without a matching cryptographic SHA-256 hash and metadata verification pass.
7. **Dedicated writable rollback path:** If post-write rollback is required, `docker-compose.minio-rollback.yml` is used to provide read-write (`:rw`) access for reverse sync.

---

## 2. Environment Variables & Secret Handling

Set the migration variables in the operator shell:

```bash
# Source (MinIO) Configuration - shifted to port 9010 in read-only mode during cutover
export SOURCE_S3_ENDPOINT_URL="http://localhost:9010"
export SOURCE_S3_REGION="us-east-1"
export SOURCE_S3_ACCESS_KEY_ID="${SOURCE_S3_ACCESS_KEY_ID:-minioadmin}"
export SOURCE_S3_SECRET_ACCESS_KEY="${SOURCE_S3_SECRET_ACCESS_KEY:-minioadmin_secret}"

# Target (RustFS) Configuration - active on port 9000 mounted to persistent rustfs_data volume
export TARGET_S3_ENDPOINT_URL="http://localhost:9000"
export TARGET_S3_REGION="us-east-1"
export TARGET_S3_ACCESS_KEY_ID="${TARGET_S3_ACCESS_KEY_ID:-platform_admin}"
export TARGET_S3_SECRET_ACCESS_KEY="${TARGET_S3_SECRET_ACCESS_KEY:-platform_secret_change_in_prod}"

# Mandatory Compose Credential Alignment:
# The 'rustfs' service in docker-compose.dev.yml initializes using S3_ROOT_*
export S3_ROOT_ACCESS_KEY_ID="${TARGET_S3_ACCESS_KEY_ID}"
export S3_ROOT_SECRET_ACCESS_KEY="${TARGET_S3_SECRET_ACCESS_KEY}"

# Platform Database Configuration
export DATABASE_URL="${DATABASE_URL:-postgresql+asyncpg://postgres:postgres_dev_secret@localhost:5432/platform_db}"
```

---

## 3. Maintenance Window Cutover Procedure

### Step 0: Preflight Safety Check
Run the strict preflight validation script:
```bash
python3 scripts/preflight_cutover_check.py --mode strict-preflight
```
*Gate:* All preflight gates must display `[PASS]` and exit with code `0`.

---

### Step 1: Complete Write Freeze Protocol
Halt all platform write pathways and verify quiescence:

1. **Stop Platform API:**
   ```bash
   pkill -f "services.platform_api.src.main:app" || true
   # In Kubernetes: kubectl scale deployment platform-api --replicas=0
   ```

2. **Stop MLflow Server:**
   ```bash
   docker stop provenancehub_mlflow
   # In Kubernetes: kubectl scale deployment mlflow --replicas=0
   ```

3. **Stop lakeFS Server:**
   ```bash
   docker stop provenancehub_lakefs
   # In Kubernetes: kubectl scale deployment lakefs --replicas=0
   ```

4. **Verify Database Quiescence (Zero Active Write Queries):**
   ```bash
   docker exec -i provenancehub_postgres psql -U postgres -c \
     "SELECT pid, datname, client_addr, state, query FROM pg_stat_activity \
      WHERE state = 'active' AND query NOT LIKE '%pg_stat_activity%' \
      AND datname IN ('platform_db', 'mlflow_db', 'lakefs_db');"
   ```
   *Gate:* Must return 0 active queries. If any query is active, cutover must halt.

5. **Physical Storage Write Freeze:**
   Stop `sovereign_minio` on port 9000 and restart it as read-only on port 9010:
   ```bash
   docker stop sovereign_minio
   docker compose -f infrastructure/docker/docker-compose.minio-source.yml up -d
   ```
   *Verification:* MinIO is mounted with `:ro`. The kernel enforces hardware-level write rejection.

---

### Step 2: Cold Volume Snapshot & 3-Database Backup
1. **Cold Volume Snapshot of `docker_minio_data`:**
   ```bash
   python3 scripts/backup_minio_volume.py
   ```
   *Gate:* Manifest generated at `backups/minio_cold_backup_manifest.json` with roundtrip verification.

2. **Dump all 3 databases:**
   ```bash
   mkdir -p backups
   TS=$(date +%Y%m%d_%H%M%S)

   docker exec provenancehub_postgres pg_dump -U postgres -d platform_db -Fc > "backups/platform_db_pre_cutover_${TS}.dump"
   docker exec provenancehub_postgres pg_dump -U postgres -d mlflow_db -Fc > "backups/mlflow_db_pre_cutover_${TS}.dump"
   docker exec provenancehub_postgres pg_dump -U postgres -d lakefs_db -Fc > "backups/lakefs_db_pre_cutover_${TS}.dump"

   # Verify archive integrity
   docker exec -i provenancehub_postgres pg_restore --list < "backups/platform_db_pre_cutover_${TS}.dump" > /dev/null
   docker exec -i provenancehub_postgres pg_restore --list < "backups/mlflow_db_pre_cutover_${TS}.dump" > /dev/null
   docker exec -i provenancehub_postgres pg_restore --list < "backups/lakefs_db_pre_cutover_${TS}.dump" > /dev/null
   ```
   *Gate:* All 3 dump archives pass verification.

---

### Step 3: Launch Production RustFS on Port 9000 (Persistent Volume)
Launch production RustFS on the primary port (9000) mounted to persistent volume `docker_rustfs_data`:
```bash
docker compose -f infrastructure/docker/docker-compose.dev.yml up -d rustfs s3-init
```
*Verification:*
```bash
curl -f http://localhost:9000/health
# Expected: HTTP 200 OK
```

---

### Step 4: Storage Migration (Plan -> Copy -> Verify)
Stream data from MinIO (`:9010`, read-only) directly to RustFS (`:9000`, persistent volume):

1. **Plan Mode:**
   ```bash
   python3 scripts/migrate_object_storage.py \
     --mode plan \
     --source-endpoint "http://localhost:9010" \
     --target-endpoint "http://localhost:9000" \
     --manifest "migration_manifest_live.json"
   ```

2. **Copy Mode:**
   ```bash
   python3 scripts/migrate_object_storage.py \
     --mode copy \
     --source-endpoint "http://localhost:9010" \
     --target-endpoint "http://localhost:9000" \
     --manifest "migration_manifest_live.json" \
     --concurrency 4 \
     --chunk-size-mb 8 \
     --multipart-threshold-mb 16
   ```

3. **Verify Mode:**
   ```bash
   python3 scripts/migrate_object_storage.py \
     --mode verify \
     --source-endpoint "http://localhost:9010" \
     --target-endpoint "http://localhost:9000" \
     --manifest "migration_manifest_live.json"
   ```
   *Gate:* `0 failed, 0 target orphans`. Exit code 0.

---

### Step 5: Metadata Provider Migration
Update platform database records from `minio` to `rustfs`:
```bash
python3 scripts/migrate_provider_metadata.py \
  --mode apply \
  --manifest "provider_migration_manifest.json" \
  --source-provider minio \
  --target-provider rustfs
```

---

### Step 6: Restart Dependent Services
Restart MLflow, lakeFS, and Platform API configured to use `http://rustfs:9000`:
```bash
docker compose -f infrastructure/docker/docker-compose.dev.yml up -d mlflow lakefs
```

---

### Step 7: Smoke Validation & Reopening Writes
1. Probe health endpoints (`/health` on RustFS, `/healthz` on Platform API, `/health` on MLflow, and `/_health` on lakeFS).
2. Download representative dataset version and model weights; confirm SHA-256 matches DB.
3. Reopen web console access and initiate 72-hour observation window.

---

## 4. Rollback Procedures

### Scenario A: Pre-Write Rollback (Abort before reopening platform writes)
If verification fails during migration:
1. Revert provider metadata:
   ```bash
   python3 scripts/migrate_provider_metadata.py --mode revert --manifest "provider_migration_manifest.json"
   ```
2. Stop RustFS:
   ```bash
   docker stop provenancehub_rustfs
   ```
3. Stop read-only MinIO companion:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.minio-source.yml down
   ```
4. Start legacy MinIO on port 9000:
   ```bash
   docker start sovereign_minio
   ```
5. Restart MLflow and lakeFS. MinIO data was never modified.

### Scenario B: Post-Write Reconciled Rollback (After new data was written to RustFS)
If an unrecoverable failure occurs after writes were reopened:
1. Freeze all writes immediately (Step 1).
2. Stop read-only MinIO companion:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.minio-source.yml down
   ```
3. Launch Writable MinIO Rollback configuration on port 9010 (`:rw` volume mount):
   ```bash
   docker compose -f infrastructure/docker/docker-compose.minio-rollback.yml up -d
   ```
4. Run reverse migration (RustFS -> Writable MinIO):
   ```bash
   python3 scripts/migrate_object_storage.py \
     --mode copy \
     --source-endpoint "http://localhost:9000" \
     --target-endpoint "http://localhost:9010" \
     --manifest "reverse_migration_manifest.json"
   ```
5. Revert provider metadata in DB for unchanged entities; retain new entity records.
6. Stop rollback MinIO on 9010, stop RustFS on 9000, and start production MinIO on 9000.
7. Switch endpoints back to MinIO.
