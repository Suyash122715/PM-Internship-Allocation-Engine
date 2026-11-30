# PMIS M6 — Stage 3.1.3: FastAPI Service & REST API Implementation Report

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Stage:** M6 Stage 3.1.3 (REST API Implementation & Worker Integration)  
**Status:** Completed & Regression Verified  

---

## 1. Executive Summary

Stage 3.1.3 delivers the FastAPI REST API service for the PMIS Smart Internship Allocation Engine, connecting the database foundation, immutable snapshot storage, asynchronous worker lifecycle, and queryable allocation outcomes.

- **FastAPI Endpoints:** 7 API routes operational under `/api/v1` and root health probes.
- **RBAC & Governance:** Strictly enforced across `SCHEME_ADMIN`, `SYSTEM_AUDITOR`, `EMPLOYER`, and `APPLICANT`.
- **Candidate Privacy:** Individual explanations guarded by caller identity checking (`candidate_id == jwt.sub`).
- **Test Suite Results:** **176 passed, 2 skipped, 0 failed** in 28.04s.
- **Protected Hashes:** All seven authoritative model, preprocessor, and data split files match bitwise identically.
- **PostgreSQL Runtime Status:** Port 5432 remains closed on the host environment; all PostgreSQL constructs are AST and dialect SQL compilation verified.

---

## 2. API Routes Implemented

| Method | Path | Role / Authentication | Description | Status Code |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Root health check verifying database connectivity and dialect | `200 OK` |
| `GET` | `/api/v1/health` | Public | Versioned health probe | `200 OK` |
| `POST` | `/api/v1/allocations/runs` | `SCHEME_ADMIN` | Submits an allocation run into the durable queue with snapshotting | `202 Accepted` |
| `GET` | `/api/v1/allocations/runs/{run_id}` | Authenticated | Retrieves run status, phase progress, and execution timings | `200 OK` |
| `GET` | `/api/v1/allocations/runs/{run_id}/results` | `SCHEME_ADMIN`, `SYSTEM_AUDITOR`, `EMPLOYER` | Retrieves paginated candidate-internship matching records | `200 OK` |
| `GET` | `/api/v1/allocations/runs/{run_id}/candidates/{cand_id}/explanation` | `APPLICANT` (self only), `SCHEME_ADMIN`, `SYSTEM_AUDITOR` | Retrieves candidate-facing explanation narrative and status | `200 OK` |
| `GET` | `/api/v1/allocations/runs/{run_id}/validation` | `SCHEME_ADMIN`, `SYSTEM_AUDITOR` | Retrieves formal mathematical stability and quota compliance report | `200 OK` |
| `GET` | `/docs`, `/redoc`, `/openapi.json` | Public | OpenAPI specification and interactive Swagger/Redoc documentation | `200 OK` |

---

## 3. Files Created and Modified

### Created Files
1. `src/api/__init__.py`: Package export (`create_app`).
2. `src/api/config.py`: Environment-driven API configuration (`APIConfig`).
3. `src/api/security.py`: RBAC principal extraction (`authenticate_user`, `require_roles`, `Role`, `UserPrincipal`).
4. `src/api/errors.py`: Sanitized exception handlers, standardized `ErrorResponse` formatting, and domain exceptions.
5. `src/api/middleware.py`: `RequestCorrelationMiddleware` injecting `X-Correlation-ID` and `X-Response-Time-Ms`.
6. `src/api/schemas/common.py`: Shared pagination, error, and health schemas.
7. `src/api/schemas/allocation.py`: Pydantic v2 schemas for submission, status, results, explanations, and validation.
8. `src/api/schemas/__init__.py`: Schema package exports.
9. `src/api/dependencies.py`: FastAPI dependency injection (`get_db_session`, `get_allocation_api_service`).
10. `src/api/services/allocation_service.py`: Application service encapsulating business rules, pagination, and queries.
11. `src/api/services/__init__.py`: Service package exports.
12. `src/api/routers/v1/allocations.py`: Allocation route handlers.
13. `src/api/routers/v1/health.py`: Health check route handlers.
14. `src/api/routers/v1/router.py`: v1 router aggregator.
15. `src/api/routers/v1/__init__.py` & `src/api/routers/__init__.py`: Router package exports.
16. `src/api/app.py`: FastAPI application factory with middleware, CORS, docs, and exception handlers.
17. `src/api/main.py`: Uvicorn server entrypoint.
18. `tests/unit/test_api_service_and_routes.py`: Comprehensive unit tests for health, RBAC, submission, idempotency, and lookups.
19. `tests/integration/test_api_worker_integration.py`: End-to-end integration test from HTTP submission to worker execution and results.

### Modified Files
1. `src/workers/allocation_worker.py`: Populated `allocated_internship_id` from `exp.assigned_internship_id` during explanation persistence.
2. `src/database/repository.py`: Added `sync_fencing_sequence()` method to `AllocationRepository` (from Stage 3.1.2.3).

---

## 4. Architecture and Integration Summary

```
[HTTP Client]
      │
      ▼
[RequestCorrelationMiddleware] (Generates X-Correlation-ID, measures latency)
      │
      ▼
[FastAPI Router: /api/v1/allocations]
      │
      ├─► [Security / RBAC Dependency] (Validates credentials, enforces role scopes)
      │
      ▼
[AllocationApiService]
      │
      ├─► [AllocationRepository.create_run_with_snapshot]
      │         │
      │         ├─► allocation_runs (status: QUEUED)
      │         ├─► allocation_snapshots (Immutable JSON payload + SHA-256)
      │         └─► outbox_events (ALLOCATION_REQUESTED)
      │
      ▼
[Asynchronous Background Worker]
      │
      ├─► AllocationWorker.claim_next_run() (SKIP LOCKED on PG, acquire fencing token)
      ├─► AllocationWorker.execute_run() (Score EXP-09, DA Matching, Case B Rematch)
      ├─► LeaseWatchdog (Periodic renewal in background thread)
      └─► commit_allocation_results() (Atomic commit, asserts token & lease freshness)
            │
            ├─► allocation_results
            ├─► validation_reports
            ├─► candidate_explanations
            └─► outbox_events (ALLOCATION_COMPLETED)
```

---

## 5. Protected Artifact Hash Verification

| Asset Description | Authoritative SHA-256 | Measured SHA-256 | Status |
| :--- | :--- | :--- | :--- |
| **EXP-09 Model** (`experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm`) | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | **MATCH** |
| **EXP-09 Preprocessor** (`experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib`) | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | **MATCH** |
| **Test Split** (`data/processed/canonical/splits/test_pairs.parquet`) | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | **MATCH** |
| **Train Split** (`data/processed/canonical/splits/train_pairs.parquet`) | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | **MATCH** |
| **Validation Split** (`data/processed/canonical/splits/val_pairs.parquet`) | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | **MATCH** |
| **Candidates** (`data/processed/canonical/candidates.parquet`) | `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` | `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` | **MATCH** |
| **Internships** (`data/processed/canonical/internships.parquet`) | `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` | `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` | **MATCH** |

---

## 6. How to Run the API Locally

```bash
# 1. Start the FastAPI development server
uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload

# 2. View interactive OpenAPI Swagger UI
open http://localhost:8000/docs

# 3. Check Service Health
curl -s http://localhost:8000/health

# 4. Submit a Run (as SCHEME_ADMIN)
curl -X POST http://localhost:8000/api/v1/allocations/runs \
  -H "Content-Type: application/json" \
  -H "X-API-Key: pmis-admin-secret-key" \
  -d '{"scenario_id": "SCEN-NAT-2026", "objective_weight_compatibility": 0.5, "objective_weight_diversity": 0.3, "objective_weight_preference": 0.2}'
```
