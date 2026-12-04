# PMIS — Deployment Guide (Vercel + Render + PostgreSQL 16)

**Document ID:** `PMIS-DOC-DEPLOYMENT-GUIDE-11`  
**Target Architecture:**
- **Frontend:** Vercel (`frontend/` React 19 + TypeScript + Vite)
- **Backend API:** Render Web Service (FastAPI + CatBoost EXP-09 runtime)
- **Database:** Render Managed PostgreSQL 16
- **Background Worker:** Render Background Worker (`python -m src.workers.main`)

> **Important Pre-Deploy Notice:** Do **not** deploy publicly or expose secrets until every item in [RELEASE_CHECKLIST.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/RELEASE_CHECKLIST.md) is signed off. Case C replacement remains **`DISABLED` by default** unless an authorized admin submits a run with `CONSTRAINED_QUOTA_REFILL` and an explicit future `replacement_cutoff_at`.

---

## 1. Environment Variables Matrix

### 1.1 Render Backend API & Render Background Worker

| Variable | Web Service | Background Worker | Notes / Requirement |
| :--- | :---: | :---: | :--- |
| `PMIS_ENV` | `production` | `production` | Required. Enables strict `>= 32`-char secret checks, disables `/docs`, enforces CORS, activates JSON redacted logging. |
| `DATABASE_URL` | Internal PG URL | Internal PG URL | Render Managed PostgreSQL 16 URI (`postgresql://...` or `postgres://...`; normalized automatically). Add `?sslmode=require` if external. |
| `PMIS_ADMIN_API_KEY` | Strong `>=32` random secret | Not needed | Required (`secrets.token_urlsafe(48)`). Must NOT match any `KNOWN_INSECURE_SECRETS`. |
| `PMIS_JWT_SECRET` | Strong `>=32` random secret | Not needed | Required (`secrets.token_urlsafe(48)`). Independent secret from admin key. |
| `PMIS_CORS_ORIGINS` | `https://<vercel-app>.vercel.app` | Not needed | Required in production. Comma-separated explicit `https://` origin(s); wildcard `*` is rejected. |
| `PMIS_LOG_LEVEL` | `INFO` | `INFO` | Optional structured log verbosity. |
| `PMIS_DB_POOL_SIZE` | `5` (optional) | `3` (optional) | SQLAlchemy PostgreSQL pool size per service process. |
| `PMIS_DB_MAX_OVERFLOW` | `10` (optional) | `5` (optional) | Overflow connections above `pool_size`. |
| `PMIS_DB_POOL_RECYCLE` | `300` (optional) | `300` (optional) | Recycle interval (seconds) to avoid Render proxy idle TCP drops. |
| `PMIS_DEFAULT_OFFER_TTL_HOURS` | `168` (optional) | `168` (optional) | Initial Wave-1 offer TTL in hours (Worker reads during `commit_allocation_results`). |
| `PMIS_WORKER_POLL_SECONDS` | Not needed | `2.0` (optional) | Worker poll interval. |
| `PMIS_WORKER_LEASE_SECONDS` | Not needed | `60` (optional) | Fencing lease duration in seconds. |

### 1.2 Vercel Frontend

| Variable | Value | Security Constraint |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://<your-render-api>.onrender.com` | **Public URL only.** Never place `PMIS_ADMIN_API_KEY` or `PMIS_JWT_SECRET` in any `VITE_*` variable. |

---

## 2. Deployment Architecture & Startup Ordering

```
[1. Render Managed PostgreSQL 16 provisioned]
        |
        v  (Pre-Deploy Command on Render: python -m alembic upgrade head)
[2. Schema Migrated to Revision c4d8e1a2b901 (alembic current verified)]
        |
        +-----------------------------------+
        |                                   |
        v                                   v
[3a. Render Web Service]           [3b. Render Background Worker]
 python -m uvicorn ...              python -m src.workers.main
 Health check: GET /ready           Sweeps leases, executes QUEUED/PENDING runs,
 (200 only when 14 tables present)  and processes PENDING Case C vacancies
        |
        v
[4. Vercel Frontend Build]
 Root: frontend/ | Build: npm run build | Output: dist/
 VITE_API_BASE_URL=https://<render-api>
```

---

## 3. Exact Platform Deployment Configuration

### Step 1 — Provision Render Managed PostgreSQL 16
1. Create PostgreSQL **16** instance in the same Render region as Web & Worker services.
2. Copy the **Internal Database URL** for same-region Render services.

### Step 2 — Configure Render Web Service (FastAPI)
- **Runtime:** Docker (`Dockerfile.backend`) **OR** Python 3.12 (note Docker image installs required `libgomp1` for CatBoost `EXP-09`).
  - If using Render Native Python instead of `Dockerfile.backend`, confirm `libgomp1` is available or deploy via `Dockerfile.backend` (recommended).
- **Pre-Deploy Command:**
  ```bash
  python -m alembic upgrade head
  ```
- **Start Command:**
  ```bash
  python -m uvicorn src.api.main:app --host 0.0.0.0 --port $PORT
  ```
- **Health Check Path:** `/ready`
  - Returns `200` only after PostgreSQL connection succeeds and all 14 required tables (including `offer_vacancies`) exist.

### Step 3 — Configure Render Background Worker
- **Runtime:** Same repository / `Dockerfile.backend` environment as the Web Service (must include `src/`, `experiments/final_models/EXP-09-LLM-WEIGHT-025/`, and `data/processed/canonical/`).
- **Start Command:**
  ```bash
  python -m src.workers.main
  ```
- **Restart Behavior:**
  - `AllocationWorker` uses PostgreSQL sequence `allocation_fencing_seq` + lease expiration (`RecoverySweeper`). Crashed runs automatically transition `RUNNING -> QUEUED` after `leased_until < clock_timestamp()`.
  - Interrupted Case C batches roll back uncommitted `T2` work and remain `OfferVacancy.status = 'PENDING'`, resuming idempotently on restart.

### Step 4 — Deploy Frontend to Vercel
1. Connect GitHub repository in Vercel and set **Root Directory** to `frontend`.
2. Framework Preset: **Vite**.
3. Build Command: `npm run build` | Output Directory: `dist`.
4. Set Environment Variable `VITE_API_BASE_URL` = exact `https://<render-service>.onrender.com` URL (no trailing slash needed).
5. Ensure that exact `https://<vercel-domain>.vercel.app` (and any custom domain) is added to Render API `PMIS_CORS_ORIGINS`.

---

## 4. Connection Recovery & Operations Notes
- Do **not** scale `uvicorn` `--workers` above `1` without monitoring total RAM against CatBoost memory footprint on small Render plans (`>= 1 GB RAM` recommended for API + `EXP-09` scoring worker).
- Monitor `/ready` `components.outbox_queue.pending_events` and `oldest_pending_seconds` if attaching external dispatchers to `outbox_events`.
