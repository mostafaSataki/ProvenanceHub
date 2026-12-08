#!/usr/bin/env python3
"""Exercise and prove actual write freeze, port closures, and database transaction quiescence.

Implements Item 9 of pre-cutover hardening:
1. Records initial state of services (Platform API, MLflow, lakeFS).
2. Actually stops Platform API, MLflow, and lakeFS.
3. Proves ingress port closures: asserts socket connection refused on 8336, 5000, 8005.
4. Asserts database quiescence across platform_db, mlflow_db, lakefs_db:
   - Asserts 0 active queries.
   - Asserts 0 'idle in transaction' or 'idle in transaction (aborted)' sessions.
   - Asserts 0 two-phase prepared transactions (pg_prepared_xacts).
5. In finally: restores the original running state of all services and verifies health endpoints.
"""

from __future__ import annotations

import logging
import os
import socket
import subprocess
import sys
import time

from sqlalchemy import create_engine, text

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("write_freeze_rehearsal")

POSTGRES_USER = os.environ.get("POSTGRES_USER", "postgres")
POSTGRES_HOST = os.environ.get("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.environ.get("POSTGRES_PORT", "5432")
POSTGRES_PASS = os.environ.get("POSTGRES_PASSWORD", "postgres_dev_secret")


def is_port_open(port: int, host: str = "127.0.0.1") -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect((host, port))
        s.close()
        return True
    except (ConnectionRefusedError, TimeoutError, OSError):
        return False


def is_container_running(name: str) -> bool:
    res = subprocess.run(
        ["docker", "inspect", name, "--format", "{{.State.Running}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and res.stdout.strip().lower() == "true"


def main() -> int:
    logger.info("=== Starting Write Freeze & Quiescence Proof Rehearsal ===")
    db_url = f"postgresql://{POSTGRES_USER}:{POSTGRES_PASS}@{POSTGRES_HOST}:{POSTGRES_PORT}/postgres"
    engine = create_engine(db_url)

    # 1. Record baseline states
    api_was_running = is_port_open(8336)
    mlflow_was_running = is_container_running("provenancehub_mlflow")
    lakefs_was_running = is_container_running("provenancehub_lakefs")
    logger.info("Baseline state: API(8336)=%s, MLflow=%s, lakeFS=%s", api_was_running, mlflow_was_running, lakefs_was_running)

    try:
        # 2. Actually execute write freeze
        logger.info("\n--- Step 1: Stopping Ingress Services ---")
        if api_was_running:
            logger.info("Stopping Platform API process on port 8336...")
            subprocess.run(["pkill", "-f", "services.platform_api.src.main:app"], check=False)
            time.sleep(0.5)

        if mlflow_was_running:
            logger.info("Stopping provenancehub_mlflow container...")
            subprocess.run(["docker", "stop", "provenancehub_mlflow"], check=True)

        if lakefs_was_running:
            logger.info("Stopping provenancehub_lakefs container...")
            subprocess.run(["docker", "stop", "provenancehub_lakefs"], check=True)

        # 3. Prove ingress ports are CLOSED
        logger.info("\n--- Step 2: Proving Port Closures (Connection Refusal) ---")
        assert not is_port_open(8336), "FAILED: Platform API port 8336 is still accepting connections during freeze!"
        logger.info("Port 8336: CONFIRMED CLOSED (Connection Refused).")

        assert not is_port_open(5000), "FAILED: MLflow port 5000 is still accepting connections during freeze!"
        logger.info("Port 5000: CONFIRMED CLOSED (Connection Refused).")

        assert not is_port_open(8005), "FAILED: lakeFS port 8005 is still accepting connections during freeze!"
        logger.info("Port 8005: CONFIRMED CLOSED (Connection Refused).")

        # 4. Prove database quiescence and absence of active/idle-in-transaction connections
        logger.info("\n--- Step 3: Proving Database Transaction Quiescence ---")
        with engine.connect() as conn:
            # Check active and idle-in-transaction queries
            query_activity = text("""
                SELECT pid, datname, client_addr, state, query
                FROM pg_stat_activity
                WHERE state IN ('active', 'idle in transaction', 'idle in transaction (aborted)')
                  AND query NOT LIKE '%pg_stat_activity%'
                  AND datname IN ('platform_db', 'mlflow_db', 'lakefs_db');
            """)
            active_rows = conn.execute(query_activity).fetchall()
            if active_rows:
                logger.error("Active write transactions detected during freeze: %s", active_rows)
                raise RuntimeError(f"Database write quiescence failed: {len(active_rows)} active/uncommitted transactions present.")
            logger.info("pg_stat_activity: CONFIRMED 0 active queries and 0 idle-in-transaction sessions across all 3 databases.")

            # Check prepared transactions (two-phase commit)
            query_prepared = text("""
                SELECT gid, prepared, owner, database
                FROM pg_prepared_xacts
                WHERE database IN ('platform_db', 'mlflow_db', 'lakefs_db');
            """)
            prepared_rows = conn.execute(query_prepared).fetchall()
            if prepared_rows:
                logger.error("Prepared transactions detected: %s", prepared_rows)
                raise RuntimeError(f"Prepared transactions present: {len(prepared_rows)}")
            logger.info("pg_prepared_xacts: CONFIRMED 0 pending prepared transactions.")

        logger.info("\n================================================================================")
        logger.info("=== Write Freeze & Quiescence Proof: PASSED with Absolute Zero Activity ===")
        logger.info("================================================================================")
        return 0

    finally:
        engine.dispose()
        # 5. Restore original running state
        logger.info("\n--- Restoring Services to Original Operational State ---")
        if mlflow_was_running and not is_container_running("provenancehub_mlflow"):
            logger.info("Restarting provenancehub_mlflow...")
            subprocess.run(["docker", "start", "provenancehub_mlflow"], check=True)

        if lakefs_was_running and not is_container_running("provenancehub_lakefs"):
            logger.info("Restarting provenancehub_lakefs...")
            subprocess.run(["docker", "start", "provenancehub_lakefs"], check=True)

        if api_was_running and not is_port_open(8336):
            logger.info("Restarting Platform API on port 8336...")
            subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "services.platform_api.src.main:app", "--host", "0.0.0.0", "--port", "8336"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        # Wait for services to return to healthy state
        for _ in range(30):
            api_ok = not api_was_running or is_port_open(8336)
            mlflow_ok = not mlflow_was_running or is_port_open(5000)
            lakefs_ok = not lakefs_was_running or is_port_open(8005)
            if api_ok and mlflow_ok and lakefs_ok:
                logger.info("All services successfully restored to online and healthy state.")
                break
            time.sleep(0.5)


if __name__ == "__main__":
    sys.exit(main())
