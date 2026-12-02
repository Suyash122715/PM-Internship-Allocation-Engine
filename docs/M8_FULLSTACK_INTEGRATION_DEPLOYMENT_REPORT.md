# PMIS M8 — Full-Stack Demo Integration & Deployment Readiness Report
**Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Stage**: M8 — Full-Stack Demo Integration & Deployment Readiness  
**Date**: November 2026  

---

## 1. Authentication Security Findings & Fixes
- **Critical Vulnerability Found**: Previously, `src/api/security.py` accepted unsigned `X-User-Role` / `X-User-Id` / `X-Organization-Id` headers and unsigned `Bearer <role>:<user_id>[:org_id]` strings in all environments, allowing any client to self-assign `SCHEME_ADMIN`, impersonate any `APPLICANT`, or spoof any `EMPLOYER` `organization_id`.
- **Cryptographic Fix Implemented (`src/api/security.py`, `src/api/routers/v1/auth.py`)**:
  - Removed all unsigned role headers and unsigned `Bearer <role>:<user_id>` parsing.
  - Implemented standard **HMAC-SHA256 signed JWTs (HS256)** (`create_access_token`, `verify_access_token`) with mandatory `exp` expiration, constant-time `hmac.compare_digest` signature verification, and server-verified `role`, `sub` (`user_id`), and `org_id` claims.
  - Added `POST /api/v1/auth/token` (requires `SCHEME_ADMIN` via `X-API-Key` or admin JWT) to mint scoped JWTs and `GET /api/v1/auth/me` to inspect verified identity.
  - Updated `frontend/src/components/LoginView.tsx` so sign-in verifies `X-API-Key` or signed Bearer JWTs via `GET /api/v1/auth/me` and derives role/org strictly from the server response.
  - Added 6 dedicated cryptographic security & role-elevation prevention tests in `tests/unit/test_api_security_hardening.py`.

---

## 2. Full-Stack Integration & Demo Verification
- **Live Full-Stack Test (`frontend/src/__tests__/liveBackend.integration.test.ts`)**: Executed against live `uvicorn` (`src.api.main:app`) + live `python -m src.workers.main` + SQLite DB, verifying:
  1. `/health` and `/ready` probes.
  2. Rejection of invalid `X-API-Key` and unsigned `Bearer` tokens (`401`).
  3. Admin login (`/auth/me`) and synthetic allocation submission (`202 Accepted`, `Idempotency-Key` deduplication).
  4. Background worker claiming and completing the run (`COMPLETED`).
  5. Dashboard retrieval of committed results (`3/3` matched) and validation report (`statutory_reservation_scope` separating vertical quotas from deferred horizontal reservations).
  6. Scoped `APPLICANT` JWT minting, self-explanation retrieval, and peer-explanation rejection (`403`).
- **End-to-End Synthetic Demo (`scripts/demo_end_to_end.py --assert-pass`)**: **PASSED** (exit code `0`).

---

## 3. Deployment & Demo Packaging
- Added `src/workers/main.py` (standalone background worker + `RecoverySweeper` daemon).
- Added `Dockerfile.backend`, `frontend/Dockerfile`, `frontend/nginx.conf`, and root `docker-compose.yml` orchestrating `postgres` (PG 16), `migrate` (`alembic upgrade head`), `api`, `worker`, and `frontend` with health checks and environment-injected secrets (no hardcoded production secrets).

---

## 4. Test & Hash Summary
- **Backend Regression Suite (`python -m pytest tests/ -v`)**: **202 passed, 27 skipped, 0 failed** (`59.56s`, exit code `0`).
- **Frontend Unit Tests (`npm --prefix frontend run test`)**: **5 passed** (`Dashboard.test.tsx`), `1 skipped` (`liveBackend.integration.test.ts` when `PMIS_LIVE_API_URL` is unset).
- **Frontend Production Build (`npm --prefix frontend run build`)**: **PASSED** (`tsc -b && vite build`, exit code `0`).
- **Protected Asset Hashes**: All 7 SHA-256 hashes verified unchanged (exit code `0`).
- **PostgreSQL Live CI Status**: `.github/workflows/ci.yml` is present locally (unpushed); Docker/PG16 and GitHub remote access are unavailable in this local sandbox, so live PostgreSQL 16 execution remains unverified until pushed to GitHub Actions or run on a Docker-enabled host.
