# PMIS M6 Stage 3.1.5 — PostgreSQL CI & Release Candidate Validation Report
**Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Date**: November 2026  
**Stage**: M6 Stage 3.1.5  
**Status**: RELEASE CANDIDATE READY (CI PostgreSQL Pipeline Configured; Live PG16 Execution Pending CI Runner / Docker Activation)

---

## 1. Executive Summary

Stage 3.1.5 prepares the PMIS allocation platform as a reproducible release candidate with automated PostgreSQL 16 CI validation, operational observability, release configuration separation, and an end-to-end synthetic demonstration workflow.

### Key Deliverables
1. **Automated PostgreSQL 16 CI Pipeline (`.github/workflows/ci.yml`)**:
   - **Job 1 (`lint`)**: `flake8` and `mypy` checks on `src/` and `tests/`.
   - **Job 2 (`unit-tests`)**: Isolated SQLite unit test suite.
   - **Job 3 (`postgres-integration`)**: Live `postgres:16-alpine` service container, `alembic upgrade head` from clean DB, execution of `test_postgresql_production_integration.py` and `test_m6_stage3_1_5_pg_concurrency.py`, and an **explicit zero-skip gate** (`skipped == 0`) so PostgreSQL tests can never silently skip in CI.
   - **Job 4 (`full-regression`)**: Full `pytest tests/` suite against live PostgreSQL 16.
   - **Job 5 (`hash-verification`)**: SHA-256 verification of all 7 protected assets.
   - **Job 6 (`demo-validation`)**: End-to-end execution of `scripts/demo_end_to_end.py --assert-pass` against live PostgreSQL.
2. **PostgreSQL Concurrency & Integrity Suite (`tests/integration/test_m6_stage3_1_5_pg_concurrency.py`)**:
   - 22 test cases covering clean Alembic migration, idempotent re-runs, `sync_fencing_sequence()`, concurrent worker claims (`FOR UPDATE SKIP LOCKED`), monotonic sequence tokens, stale worker fencing rejection, DB-level snapshot immutability triggers, outbox claim/dispatch, atomic single-transaction commits & rollbacks, `RecoverySweeper` lease-expiry recovery, and `clock_timestamp()` vs `NOW()` semantics.
   - Fails loudly (`RuntimeError`) if `TEST_DATABASE_URL` / `CI=true` is set and PostgreSQL is unreachable.
3. **Structured Logging & Health/Readiness (`src/logging_config.py`, `src/workers/allocation_worker.py`, `src/api/routers/v1/health.py`)**:
   - Structured JSON (production) and console (dev) logging promoting `run_id`, `worker_id`, `fencing_token`, and `failure_category`.
   - Automatic `[REDACTED]` masking of secrets (`admin_api_key`, `password`, `database_url`, etc.) and candidate PII (`candidate_name`, `email`, `phone`, `aadhar`, `income`).
   - Layered `/health` (liveness) and `/ready` (readiness, returning HTTP `503` if DB is unreachable or required tables are missing) endpoints.
4. **Release Configuration & Operations Runbook (`.env.example`, `requirements.txt`, `docs/DEPLOYMENT_AND_OPERATIONS.md`)**:
   - Explicit separation of `development`/`test` vs `production` configuration, migration & startup order, separate API/worker process commands, and incident recovery SQL/procedures.
5. **Reproducible End-to-End Synthetic Demo (`scripts/demo_end_to_end.py`)**:
   - Verified `health/ready` $\to$ `POST /api/v1/allocations/runs` $\to$ `AllocationWorker.claim_next_run()` $\to$ `execute_run()` $\to$ `GET results`, `validation`, and `explanation` using clearly labeled `DEMO-SYNTHETIC-*` data.

---

## 2. Live PostgreSQL Execution Status (Honest Reporting)

- **Local Sandbox Environment**: Docker daemon and TCP port `5432` are unavailable in the local Windows sandbox, so live PostgreSQL runtime execution could **not** be executed directly from this host.
- **CI Execution Readiness**: The GitHub Actions workflow (`.github/workflows/ci.yml`) provisions a real `postgres:16-alpine` service, runs `alembic upgrade head`, executes all 26 PostgreSQL integration tests (`test_postgresql_production_integration.py` + `test_m6_stage3_1_5_pg_concurrency.py`), and enforces a `skipped == 0` XML gate.
- **What Ran Locally**:
  - Full regression test suite (`python -m pytest tests/ -v`): **196 passed, 27 skipped, 0 failed** in `18.10s` (exit code `0`). The 27 skips correspond exclusively to live-PostgreSQL-only tests (`4` in `test_postgresql_production_integration.py`, `22` in `test_m6_stage3_1_5_pg_concurrency.py`, `1` in `test_m6_stage3_1_2_3_sequence_safety.py`).
  - End-to-end synthetic demo (`python scripts/demo_end_to_end.py --assert-pass`): **PASSED** (exit code `0`, 3/3 synthetic candidates allocated, `valid=True`, `quota_compliant=True`, `stable=True`).

---

## 3. Protected Asset Hash Verification

All 7 protected assets remain bitwise identical (exit code `0`):
- **EXP-09 Model**: `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` — **PASS**
- **EXP-09 Preprocessor**: `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` — **PASS**
- **Test Split Pairs**: `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` — **PASS**
- **Train Split Pairs**: `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` — **PASS**
- **Val Split Pairs**: `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` — **PASS**
- **Candidates Canonical**: `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` — **PASS**
- **Internships Canonical**: `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` — **PASS**

---

## 4. Remaining Blockers & Recommended Next Stage

1. **Live PostgreSQL 16 CI Run**: Trigger `.github/workflows/ci.yml` on GitHub Actions (or run `docker compose -f docker-compose.test.yml up -d` in an environment with Docker) to obtain the first live PostgreSQL 16 test run artifact (`pg-integration-results.xml`).
2. **Horizontal Statutory Reservations**: Women and PwD horizontal reservations remain deferred; `statutory_reservation_scope` continues to report vertical social category quotas only.
3. **Recommended Next Stage**: **M7 — Frontend Administrative Dashboard** (React 18 + TypeScript + Tailwind UI consuming `/api/v1` endpoints) or **CI Run Verification** on push to `main`.
