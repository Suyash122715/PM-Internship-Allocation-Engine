# PMIS Deployment, Release Configuration & Operational Runbook
**Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Stage**: M6 Stage 3.1.5 Release Candidate

---

## 1. Environment Separation (`development` vs `production`)

The service uses `PMIS_ENV` to enforce environment boundaries (`src/api/config.py`):

| Setting | `development` / `test` | `production` |
| :--- | :--- | :--- |
| **Secrets (`PMIS_ADMIN_API_KEY`, `PMIS_JWT_SECRET`)** | Optional (falls back to isolated test placeholders) | **Mandatory** ($\ge 32$ chars, rejects known insecure defaults on startup) |
| **Database (`DATABASE_URL`)** | Defaults to `sqlite:///pmis.db` | Explicit PostgreSQL 16+ connection string required |
| **OpenAPI Docs (`/docs`, `/redoc`)** | Enabled | Disabled by default |
| **Log Format (`src/logging_config.py`)** | Human-readable console format | Structured single-line JSON |

> [!CAUTION]
> Never commit real secrets, `.env` files, or production database credentials to version control. Use `.env.example` as a template and inject production secrets via your orchestrator or secret manager.

---

## 2. Migration & Startup Order

Always execute database migrations **before** starting API or worker processes:

1. **Ensure PostgreSQL 16+ is healthy**:
   ```bash
   pg_isready -h <pg_host> -p 5432 -U <db_user> -d <db_name>
   ```
2. **Apply Alembic schema migrations** (creates tables, `allocation_fencing_seq` sequence, sequence sync, and snapshot immutability triggers):
   ```bash
   export DATABASE_URL="postgresql+psycopg://<user>:<password>@<pg_host>:5432/<db_name>"
   python -m alembic upgrade head
   python -m alembic current
   ```
3. **Start the API process(es)** (after verifying `/ready` returns HTTP `200`).
4. **Start the Background Worker process(es)** (one or more stateless worker instances sharing PostgreSQL via `FOR UPDATE SKIP LOCKED`).

---

## 3. Running API and Worker as Separate Processes

### A. REST API Service (Uvicorn)
```powershell
# PowerShell (Production Example)
$env:PMIS_ENV = "production"
$env:DATABASE_URL = "postgresql+psycopg://<user>:<password>@<pg_host>:5432/<db_name>"
$env:PMIS_ADMIN_API_KEY = "<32-plus-char-cryptographic-secret>"
$env:PMIS_JWT_SECRET = "<32-plus-char-cryptographic-secret>"
python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --workers 4
```

### B. Background Allocation Worker
The allocation worker runs as an independent process polling PostgreSQL (`FOR UPDATE SKIP LOCKED`) and renewing leases via `LeaseWatchdog`.
```powershell
$env:PMIS_ENV = "production"
$env:DATABASE_URL = "postgresql+psycopg://<user>:<password>@<pg_host>:5432/<db_name>"
python -c "
import time
from src.logging_config import configure_logging
from src.database.config import DatabaseConfig, get_session_factory
from src.workers.allocation_worker import AllocationWorker, RecoverySweeper

configure_logging()
cfg = DatabaseConfig()
engine = cfg.create_engine()
SessionFactory = get_session_factory(engine)
worker = AllocationWorker(session_factory=SessionFactory)
sweeper = RecoverySweeper(session_factory=SessionFactory)

while True:
    sweeper.sweep_expired_leases()
    claimed = worker.claim_next_run(lease_seconds=60)
    if claimed:
        run_id, token = claimed
        worker.execute_run(run_id=run_id, fencing_token=token, lease_duration_seconds=60)
    else:
        time.sleep(5)
"
```

---

## 4. Health & Readiness Probes

- **`GET /health`** (Liveness): Returns HTTP `200` as long as the FastAPI process is responsive, reporting `status: "HEALTHY" | "DEGRADED"`, `database_connected`, and `dialect`.
- **`GET /ready`** (Readiness): Returns HTTP `200` only when PostgreSQL/SQLite is reachable **and** all required tables (`allocation_runs`, `allocation_snapshots`, `outbox_events`, `dead_letter_events`) are present. Returns HTTP `503` with diagnostic `missing_tables` or `Database unavailable` if unready. Also reports `outbox_queue` pending count and oldest pending age without exposing payloads.

---

## 5. Structured Logging & PII/Secret Protection

`src/logging_config.py` configures structured logging across `pmis.*` namespaces:
- Every worker claim, execution start, lease expiry sweep, deterministic failure, and stale fencing rejection logs: `run_id`, `worker_id`, `fencing_token`, and `failure_category`.
- `_REDACTED_FIELDS` automatically masks sensitive keys (`admin_api_key`, `jwt_secret`, `password`, `database_url`, `candidate_name`, `email`, `phone`, `aadhar`, `income`, etc.) with `[REDACTED]` before serialization.

---

## 6. Recovery Procedures for Stuck, Failed, or Dead-Lettered Runs

### A. Stuck `RUNNING` Run (Worker Crash / Network Partition)
1. **Automatic Recovery**: `RecoverySweeper.sweep_expired_leases()` detects `status = 'RUNNING'` where `leased_until < clock_timestamp()` and transitions the run back to `QUEUED` (`worker_id = NULL`, `leased_until = NULL`).
2. **Manual Inspection**:
   ```sql
   SELECT run_id, status, worker_id, fencing_token, leased_until, heartbeat_at
   FROM allocation_runs
   WHERE status = 'RUNNING' AND leased_until < clock_timestamp();
   ```
3. **Next Claim**: A healthy worker claims the `QUEUED` run with a strictly higher `fencing_token` from `allocation_fencing_seq`. Any late commit from the crashed worker is rejected with `StaleWorkerFencingError`.

### B. Failed Run (`status = 'FAILED'`)
1. Inspect `error_message` on `allocation_runs` and `failure_reason` on `dead_letter_events`:
   ```sql
   SELECT r.run_id, r.error_message, d.failure_reason, d.failed_at
   FROM allocation_runs r
   LEFT JOIN dead_letter_events d ON r.run_id = d.run_id
   WHERE r.status = 'FAILED'
   ORDER BY r.completed_at DESC;
   ```
2. **Resolution**: Deterministic failures (e.g., `SnapshotIntegrityError` or `PayloadDeserializationError`) indicate corrupted/invalid input snapshots and **must not** be retried in-place; submit a new run with valid inputs via `POST /api/v1/allocations/runs`.

### C. Dead-Lettered Outbox Events (`outbox_events.status = 'FAILED'`)
1. Query `dead_letter_events` to identify delivery failures after max retries.
2. Once downstream webhook/consumer availability is restored, replay by inserting a new `PENDING` outbox event or resetting `status = 'PENDING'`, `retry_count = 0` for the affected `event_id`.
