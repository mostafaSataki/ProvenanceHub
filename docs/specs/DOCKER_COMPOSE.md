# Local Development Infrastructure Specification
## Docker Compose Blueprint

**Objective:** Fully self-contained local stack simulating enterprise air-gapped on-premise components without any external Internet dependency.

---

# 1. Architecture Topology

```text
               +--------------------------------------------------+
               |                  Platform API                    |
               |                   (Port 8000)                    |
               +-----------------------+--------------------------+
                                       |
          +----------------------------+-----------------------------+
          |                            |                             |
          v                            v                             v
+--------------------+      +--------------------+         +--------------------+
|    PostgreSQL      |      |   RustFS (S3-API)  |         |   MLflow Tracking  |
|    (Port 5432)     |      |  (Ports 9000/9001) |         |    (Port 5000)     |
| - platform_db      |      | - mlflow-artifacts |         |                    |
| - mlflow_db        |      | - datasets         |         +--------------------+
| - lakefs_db        |      | - official-models  |                   |
+--------------------+      | - evaluations      |                   |
          ^                 +--------------------+                   |
          |                            ^                             |
          +----------------------------+-----------------------------+
                                       |
                            +--------------------+
                            |    lakeFS Server   |
                            |    (Port 8000)     |
                            +--------------------+
```

---

# 2. Port & Credential Allocations

| Service | Host Port | Internal Port | Environment Variables | Default Credentials |
| :--- | :--- | :--- | :--- | :--- |
| **PostgreSQL** | `5432` | `5432` | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `postgres` / `postgres_dev_secret` |
| **RustFS S3 API** | `9000` | `9000` | `RUSTFS_ACCESS_KEY`, `RUSTFS_SECRET_KEY` | Managed via environment / `.env` |
| **RustFS Console** | `9001` | `9001` | Web UI | Same as root user |
| **MLflow Server** | `5000` | `5000` | `MLFLOW_BACKEND_STORE_URI`, `MLFLOW_ARTIFACTS_DESTINATION` | Connected to Postgres + RustFS S3 |
| **lakeFS Server & Web UI** | `8005` | `8000` | `LAKEFS_DATABASE_TYPE`, `LAKEFS_EMAIL_SUBSCRIPTION_ENABLED` | `lakefs_access_key` / `lakefs_secret_key` |
| **Platform API** | `8336` | `8000` | Fast API Service (`PORT=8336`) | Local developer reload |
| **Web Console UI** | `3336` | `3336` | Vite / React frontend | Local developer dev server |

> *Note on Legacy MinIO:* MinIO was superseded by RustFS in Phase 8 (RF-000 to RF-100). Source MinIO access during migration is provided via `docker-compose.minio-source.yml` on port 9010.

---

# 3. Standard Buckets

The bootstrap script (`init-s3.py` via `s3-init` container) automatically creates:
1. `platform-artifacts` - reports, audit archives, temp outputs
2. `mlflow-artifacts` - experiment runs, weights, training logs
3. `datasets` - immutable dataset partitions and lakeFS underlying blockstore
4. `official-models` - Native platform approved release checkpoints
5. `evaluations` - evaluation benchmarks, test logs, confusion matrices

---

# 4. Multi-Database Initialization

The PostgreSQL container executes an initialization script (`init-db.sh`) creating distinct logical databases with isolation:
```sql
CREATE DATABASE platform_db;
CREATE DATABASE mlflow_db;
CREATE DATABASE lakefs_db;

GRANT ALL PRIVILEGES ON DATABASE platform_db TO postgres;
GRANT ALL PRIVILEGES ON DATABASE mlflow_db TO postgres;
GRANT ALL PRIVILEGES ON DATABASE lakefs_db TO postgres;
```
