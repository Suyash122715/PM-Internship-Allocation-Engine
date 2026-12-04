# PMIS — Production Readiness Audit Report (Batch 11)

**Document ID:** `PMIS-DOC-PROD-AUDIT-11`  
**Audit Baseline:** Commit `8510deff539921ca479c998502055c8881a1652e` + Batch 11 hardening fixes  
**Target Topology:** Vercel (React/Vite Frontend) + Render Web Service (FastAPI) + Render Managed PostgreSQL 16 + Render Background Worker (`python -m src.workers.main`)  
**Policy Scope Note:** Case C replacement operates strictly under `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` ([ADR_ALLOC_11_CASE_C_REPLACEMENT.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ADR_ALLOC_11_CASE_C_REPLACEMENT.md)); NOT official MCA/PMIS government policy clearance.

---

## 1. Case C Audit Summary (`CONSTRAINED_QUOTA_REFILL`)

| Audit Check | Verified Mechanism | Evidence | Status |
| :--- | :--- | :--- | :---: |
| **Concurrent declines, expiry, accept & replacement** | Transaction T1 (`OfferRepository`) locks `(run_id, internship_id)` offers in `offer_id ASC FOR UPDATE` order; Transaction T2 (`CaseCReplacementRepository`) acquires strict DAG locks `allocation_runs -> offer_vacancies -> allocation_offers (offer_id ASC)`. | [offer_repository.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/database/offer_repository.py), [replacement_repository.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/database/replacement_repository.py), [test_pg_case_c_replacement.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/tests/integration/test_pg_case_c_replacement.py) | PASS |
| **`ACCEPTED` & `OFFERED` immutability (`POL-C-01`, `POL-C-04`)** | Waitlist restricted to candidates with zero prior `AllocationOffer` rows in `run_id`; held `OFFERED`/`ACCEPTED` rows and compartments are never modified or superseded. | `test_tc_c06_pol_c01_batch_submarket_and_pol_c05_onboarding_recheck`, `test_pg16_case_c_lifecycle_quotas_expiry_and_rollback` | PASS |
| **Vertical compartment preservation (`POL-C-02`)** | Submarket DA constructs exact open compartment capacities `{GEN, OBC_NCL, SC, ST, EWS}` from `effective_quotas` / snapshot quotas. Unfillable reserved vacancies mark `EXHAUSTED`; Case B is never auto-invoked inside Case C. | `test_tc_c04_c05_reserved_compartment_and_case_b_rules`, `test_pg16_case_c_lifecycle_quotas_expiry_and_rollback` | PASS |
| **Simultaneous batch evaluation** | Open `PENDING` vacancies in a `run_id` are evaluated together via `QuotaDeferredAcceptanceEngine` over `{Unmatched × OpenCompartmentSlots}`, never sequentially by row UUID. | `test_pg16_concurrent_declines_workers_and_capacity_safety` | PASS |
| **Duplicate prevention** | DB `uq_offer_vacancies_source_offer_id` prevents multiple vacancies per offer; `uq_allocation_offers_run_cand` prevents multiple active offers per candidate per run. | [models.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/database/models.py) | PASS |
| **Worker retry & crash recovery** | Uncommitted Transaction T2 failures roll back atomically leaving `OfferVacancy.status = "PENDING"`; worker restart / next poll reclaims and fills cleanly; Batch 11 added per-run exception isolation in `AllocationWorker.process_case_c_vacancies()`. | [allocation_worker.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/workers/allocation_worker.py), `test_worker_crash_isolation_and_restart_recovery` | PASS |
| **Cutoff & wave limits (`POL-C-03`)** | Enforces `next_wave <= max_replacement_waves (2)`, `replacement_ttl_hours (72h)` clamped to `replacement_cutoff_at`, `422` rejection on missing/past cutoff at submission, and `EXHAUSTED` beyond cutoff. | [allocation.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/schemas/allocation.py), `test_disabled_default_and_cutoff_validation` | PASS |

---

## 2. Prioritized Findings & Batch 11 Fixes Applied

| ID | Severity | Finding | Fix Applied / Status |
| :--- | :---: | :--- | :--- |
| **AUD-01** | **High** | `/ready` probe (`_REQUIRED_TABLES` in [health.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/routers/v1/health.py)) checked only 4 early tables and omitted portal, offer lifecycle, and `offer_vacancies` tables, risking `200 OK` before full Alembic migration. | **Fixed:** Expanded `_REQUIRED_TABLES` to all 14 core schema tables (`student_profiles`, `internship_listings`, `student_preferences`, `allocation_offers`, `offer_audit_events`, `offer_vacancies`, etc.). |
| **AUD-02** | **High** | `APIConfig` & `logging_config` checked `env == "production"` only, so `PMIS_ENV=prod` bypassed >=32-char secret, CORS, JSON logging, and docs-disabled guards. `src/api/main.py` hardcoded `port=8000` and `reload=True`. | **Fixed:** Normalized `prod -> production` in [config.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/config.py) & [logging_config.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/logging_config.py); called `configure_logging()` in [app.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/app.py); updated [main.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/main.py) to read `PORT` and disable `reload` in production. |
| **AUD-03** | **Medium** | `DatabaseConfig.create_engine()` lacked explicit PostgreSQL pool sizing, `pool_recycle`, and `connect_timeout` needed for Render managed PostgreSQL TCP/idle proxy resilience. | **Fixed:** Configured PostgreSQL `pool_size` (default `5`), `max_overflow` (`10`), `pool_recycle` (`300s`), and `connect_timeout` (`10s`) alongside `pool_pre_ping=True` in [config.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/database/config.py). |
| **AUD-04** | **Medium** | Batch 10 CI `Lint / Type Check` had non-blocking errors (`mypy` exited `2` due to missing `--explicit-package-bases`, `Base = declarative_base()` typing, `CursorResult.rowcount`, `lease_expiry`, `_sanitize` dict typing; `flake8` exited `1` on unused imports, `>120`-char lines, and `E402`). | **Fixed:** Migrated `Base` to SQLAlchemy 2.0 `DeclarativeBase`, fixed all `mypy` errors cleanly (`exit 0`), cleaned production packages & active suites (`flake8` clean), removed `continue-on-error: true` on `mypy` and production-package `flake8` in [ci.yml](file:///c:/Users/suyas/OneDrive/Desktop/pmis/.github/workflows/ci.yml). |
| **AUD-05** | **Medium** | An unhandled exception on a single `run_id` inside `AllocationWorker.process_case_c_vacancies()` aborted sweeping remaining runs in the same tick. | **Fixed:** Added per-run rollback and isolated structured error logging (`CASE_C_REPLACEMENT_ERROR`) in [allocation_worker.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/workers/allocation_worker.py). |
| **AUD-06** | **Low** | Minor unused imports (`src/api/dependencies.py`, `src/api/schemas/common.py`, `src/workers/lease_manager.py`, `src/workers/outbox_relay.py`, `src/workers/snapshot_validator.py`) and lines `>120` chars (`E241`/`E501`/`E402`). | **Fixed:** Cleaned all production packages (`src/api/`, `src/database/`, `src/workers/`, `src/logging_config.py`) and Batch 8/10 test suites. |
| **AUD-07** | **Low (Accepted / Open)** | Horizontal reservations (Women 33%, PwD 4%) remain deferred; outbox dispatchers/email notifications (`OutboxRelay`) have no external SMTP/SMS webhook transport wired (events persist cleanly in `outbox_events`). | Documented in [DEPLOYMENT_GUIDE.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/DEPLOYMENT_GUIDE.md) and [RELEASE_CHECKLIST.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/RELEASE_CHECKLIST.md). |

---

## 3. Code Quality, Dead Code & Log Redaction Review

- **Dead code / unused endpoints:** All routers in [router.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/routers/v1/router.py) (`/health`, `/auth`, `/allocations`, `/students`, `/companies`) map to live UI views or documented operational probes. `src/allocation/replacement.py` (`ReplacementManager`) remains confined to offline M3.2 unit/audit benchmarks (`test_allocation.py`, `test_allocation_audit.py`), isolated cleanly from live offer Case C backfill (`CaseCReplacementRepository`).
- **Protected assets:** `EXP-09` model/preprocessor and canonical Parquet split hashes remain verified unchanged (`HASHES_OK`, CI `Protected Asset Hash Verification`).
- **Logging safety:** `create_app()` now invokes `configure_logging()`, activating `PMISJsonFormatter` in production (`PMIS_ENV=production`) with `_REDACTED_FIELDS` masking `admin_api_key`, `jwt_secret`, `password`, `token`, `authorization`, `database_url`, `candidate_name`, `email`, `phone`, `aadhar`, `pan`, and `income`. `pmis.api.errors` strips internal stack traces from `500` HTTP payloads.

---

## 4. Deployment Architecture Readiness Assessment

- **Frontend (Vercel):** Static Vite bundle (`npm run build`), reads `VITE_API_BASE_URL` pointing to Render API URL; keeps credentials solely in `window.sessionStorage` (zero bundled admin secrets).
- **Backend API (Render Web Service):** `Dockerfile.backend` or Python 3.12 runtime (`libgomp1` required for CatBoost) starting `uvicorn src.api.main:app --host 0.0.0.0 --port $PORT`; health probe configured to `/ready`.
- **PostgreSQL 16 (Render Managed PostgreSQL):** Migrations driven via pre-deploy `python -m alembic upgrade head`; `normalize_database_url` handles `postgres://` -> `postgresql://`; `pool_pre_ping=True` + `pool_recycle=300` handles Render proxy connection resets.
- **Background Worker (Render Background Worker):** Runs `python -m src.workers.main` continuously (`PMIS_WORKER_POLL_SECONDS=2.0`, `PMIS_WORKER_LEASE_SECONDS=60`); executes `RecoverySweeper`, `process_case_c_vacancies()`, and fenced `AllocationWorker.claim_next_run()` safely across restarts.
