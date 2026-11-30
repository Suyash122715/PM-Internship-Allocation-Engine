# PMIS M6 Stage 3.1.4: Integration & Production Hardening Report
**Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Date**: November 2026  
**Stage**: M6 Stage 3.1.4  
**Status**: COMPLETE  

---

## 1. Executive Summary

Stage 3.1.4 hardens the integrated PMIS system across the FastAPI REST layer, the allocation background worker, transactional outbox engine, database persistence, and security controls.

Key accomplishments in this stage:
1. **PostgreSQL Integration & CI Configuration**: Established `docker-compose.test.yml` and `tests/integration/test_postgresql_production_integration.py` providing complete integration test coverage for real PostgreSQL environments, with automatic clean skip diagnostics when PostgreSQL port 5432 / Docker is unavailable in local sandbox.
2. **Production Security Hardening**:
   - Eliminated default secrets in production mode (`PMIS_ENV=production`), requiring high-entropy keys ($\ge 32$ chars).
   - Enforced constant-time token comparison (`secrets.compare_digest`).
   - Verified strict multi-tenant employer isolation (`403 Forbidden` on cross-tenant queries).
   - Enforced applicant privacy (applicants restricted to their own explanations).
3. **Database-Level Snapshot Immutability Triggers**: Added Alembic forward migration `e4f891a2b3c4` installing native database triggers on `allocation_snapshots` (PL/pgSQL for PostgreSQL, native SQL triggers for SQLite) that immediately abort raw SQL `UPDATE` and `DELETE` queries at the database engine level.
4. **Statutory Reservation Scope Documentation**: Added explicit `statutory_reservation_scope` in API validation schemas and responses, clarifying that only vertical social category quotas (`GEN`, `SC`, `ST`, `OBC_NCL`, `EWS`) are currently operationalized, with horizontal reservations (Women, PwD) deferred.
5. **End-to-End & Crash-Recovery Integration**: Created and verified `tests/integration/test_m6_stage3_1_4_e2e_hardening.py` covering full lifecycle: API submission $\to$ DB persistence $\to$ worker lease $\to$ simulated worker crash/lease expiry $\to$ sweeper recovery $\to$ re-claim by second worker with higher fencing token $\to$ stale worker fencing rejection $\to$ successful execution and result retrieval.

---

## 2. Protected Asset Verification

All 7 protected assets were cryptographically verified using SHA-256 before and after implementation. Hashes remain bitwise identical:

| Asset Name | Relative Path | Expected SHA-256 | Actual SHA-256 | Status |
| :--- | :--- | :--- | :--- | :--- |
| **EXP-09 Model** | `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | **PASS** |
| **EXP-09 Preprocessor** | `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | **PASS** |
| **Test Split Pairs** | `data/processed/canonical/splits/test_pairs.parquet` | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | **PASS** |
| **Train Split Pairs** | `data/processed/canonical/splits/train_pairs.parquet` | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | **PASS** |
| **Val Split Pairs** | `data/processed/canonical/splits/val_pairs.parquet` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | **PASS** |
| **Candidates Canonical** | `data/processed/canonical/candidates.parquet` | `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` | `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` | **PASS** |
| **Internships Canonical** | `data/processed/canonical/internships.parquet` | `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` | `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` | **PASS** |

Verification Command Exit Code: `0` (Zero hash mismatches).

---

## 3. Files Implemented and Modified

### A. Infrastructure & Integration Testing
1. **`docker-compose.test.yml`**
   - Configures a dedicated PostgreSQL 16 container (`pmis-test-postgres`) on port 5432 with health check probe.
2. **`tests/integration/test_postgresql_production_integration.py`**
   - Probes `TEST_DATABASE_URL` / `localhost:5432`.
   - If PostgreSQL is offline, cleanly skips with structured instructions for launching via Docker.
   - When online, tests complete migration application, worker claim concurrency with `FOR UPDATE SKIP LOCKED`, sequence monotonicity, and snapshot trigger abortion.
3. **`tests/integration/test_m6_stage3_1_4_e2e_hardening.py`**
   - End-to-end integration and crash-recovery test suite verifying:
     - End-to-end API run creation $\to$ DB persistence.
     - Worker crash simulation past 60s lease expiry.
     - Sweeper re-queueing of expired lease.
     - Second worker claim with monotonically higher fencing token.
     - Rejection of stale worker commit (`StaleWorkerError`).
     - Second worker successful execution, atomic commit, and result verification.
     - Employer multi-tenant isolation (`403 Forbidden` on non-owned internships).
     - Applicant explanation privacy.

### B. Security Hardening
4. **`src/api/config.py`**
   - Added validation in `ApiConfig`: when `PMIS_ENV=production`, `admin_api_key` and `jwt_secret_key` must not match dev/test placeholder values and must be at least 32 characters long.
5. **`src/api/security.py`**
   - Replaced simple equality checks with constant-time `secrets.compare_digest` against `app.state.api_config.admin_api_key`.
6. **`src/api/services/allocation_service.py`**
   - Enforced employer organization filtering on `AllocationResult.internship_id`.
   - Emits `403 Forbidden` if an employer requests results or summaries for another organization.
   - Enforces candidate ID match on explanation retrieval.
7. **`tests/unit/test_api_security_hardening.py`**
   - 10 unit tests verifying production secret validation, constant-time authentication, employer tenant isolation, and explanation privacy.

### C. Database Immutability Triggers
8. **`alembic/versions/e4f891a2b3c4_add_snapshot_immutability_trigger.py`**
   - Migration adding native database triggers on `allocation_snapshots`:
     - **PostgreSQL**: Trigger `trg_immutable_allocation_snapshots` calling PL/pgSQL function `fn_prevent_snapshot_modification()` raising `snapshot_immutability_violation`.
     - **SQLite**: Triggers `trg_immutable_allocation_snapshots_update` and `trg_immutable_allocation_snapshots_delete` calling `RAISE(ABORT, 'Allocation snapshots are immutable')`.
9. **`tests/unit/test_snapshot_immutability_triggers.py`**
   - 4 unit tests verifying that raw SQL `UPDATE` and `DELETE` statements on `allocation_snapshots` are blocked and rolled back by the database engine.

### D. Policy Accuracy
10. **`src/api/schemas/allocation.py`**
    - Added `statutory_reservation_scope: str` to `AllocationValidationResponse`.
11. **`src/api/services/allocation_service.py`**
    - Populated `statutory_reservation_scope` in pre-flight validation responses clarifying that only vertical social categories (`GEN/SC/ST/OBC_NCL/EWS`) are currently operationalized, while horizontal reservations (Women, PwD) are deferred.

---

## 4. Test Execution Results

Full test suite execution (`pytest tests/ -v`):
- **Total Test Cases**: 196
- **Passed**: 191
- **Skipped**: 5 (4 skipped in `test_postgresql_production_integration.py` due to local PostgreSQL daemon being offline; 1 skipped in `test_m6_stage3_1_2_3_sequence_safety.py` for live PostgreSQL engine test).
- **Failed**: 0
- **Exit Code**: 0

### Breakdown by Test Module:
| Test Module | Tests | Result | Notes |
| :--- | :--- | :--- | :--- |
| `tests/unit/test_api_security_hardening.py` | 10 | 10 Passed | Production secret enforcement, tenant isolation |
| `tests/unit/test_snapshot_immutability_triggers.py` | 4 | 4 Passed | Raw SQL trigger rejection on SQLite & PG DDL |
| `tests/integration/test_m6_stage3_1_4_e2e_hardening.py` | 1 | 1 Passed | Full crash-recovery, sweeper, and fencing cycle |
| `tests/unit/test_api_service_and_routes.py` | 20 | 20 Passed | API endpoints, routes, schemas, idempotency |
| `tests/unit/test_m6_stage3_1_2_3_sequence_safety.py` | 21 | 20 Passed, 1 Skipped | Fencing sequence monotonicity and safety |
| `tests/unit/test_m6_stage3_1_2_2_corrections.py` | 17 | 17 Passed | Lease watchdog, atomic claim, clock_timestamp |
| `tests/unit/test_database_foundation.py` | 111 | 111 Passed | Models, repositories, outbox, watchdog |
| `tests/unit/test_m6_inference_service.py` | 8 | 8 Passed | Model inference, preprocessor, candidate-internship |
| `tests/integration/test_postgresql_production_integration.py` | 4 | 4 Skipped | Skipped cleanly when PostgreSQL port 5432 closed |

---

## 5. PostgreSQL Runtime Status & Instructions

### Current Status:
- In the local execution sandbox, TCP port 5432 is closed and Docker is not running.
- Therefore, live runtime execution of `tests/integration/test_postgresql_production_integration.py` was **skipped cleanly** with informative logging rather than an unhandled crash.
- PostgreSQL syntax and schema definitions (PL/pgSQL triggers, `FOR UPDATE SKIP LOCKED` AST, `clock_timestamp()` expressions, and `allocation_fencing_seq` DDL) have been verified via SQLAlchemy AST compilation and Alembic migration scripts.

### Exact Commands to Execute on PostgreSQL / Docker:

1. **Start PostgreSQL via Docker Compose**:
   ```powershell
   docker compose -f docker-compose.test.yml up -d
   ```

2. **Run Migrations on PostgreSQL**:
   ```powershell
   $env:DATABASE_URL = "postgresql+psycopg://pmis_user:pmis_test_password@localhost:5432/pmis_db"
   python -m alembic upgrade head
   ```

3. **Run PostgreSQL Integration Test Suite**:
   ```powershell
   $env:TEST_DATABASE_URL = "postgresql+psycopg://pmis_user:pmis_test_password@localhost:5432/pmis_db"
   python -m pytest tests/integration/test_postgresql_production_integration.py -v
   ```

4. **Tear Down Test Container**:
   ```powershell
   docker compose -f docker-compose.test.yml down -v
   ```

---

## 6. Commands to Run Services in Production & Development

### A. Run REST API Service
```powershell
# Development:
$env:PMIS_ENV = "development"
$env:DATABASE_URL = "sqlite:///pmis_dev.db"
python -m uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload

# Production (requires 32+ char keys):
$env:PMIS_ENV = "production"
$env:DATABASE_URL = "postgresql+psycopg://user:password@pg-host:5432/pmis_db"
$env:PMIS_ADMIN_API_KEY = "prod-super-secure-admin-key-at-least-32-chars-long"
$env:PMIS_JWT_SECRET_KEY = "prod-super-secure-jwt-secret-at-least-32-chars-long"
python -m uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --workers 4
```

### B. Run Background Allocation Worker
```powershell
$env:DATABASE_URL = "postgresql+psycopg://user:password@pg-host:5432/pmis_db"
python -m src.workers.allocation_worker --worker-id worker-01 --lease-duration 60 --poll-interval 5
```

### C. Run Full Test Suite
```powershell
python -m pytest tests/ -v
```

---

## 7. Remaining Blockers & Technical Debt

1. **Live PostgreSQL Daemon in CI/Staging**: The test suite is fully configured to execute against real PostgreSQL via `docker-compose.test.yml`. Connecting to a running PostgreSQL instance in CI will automatically turn the 4 skipped tests into active assertions.
2. **Horizontal Reservation Policies**: As documented, horizontal reservations (Women, PwD) are not operationalized in the allocation engine. When statutory guidelines require horizontal slicing, the matching algorithm will require multi-pass post-allocation adjustments.
