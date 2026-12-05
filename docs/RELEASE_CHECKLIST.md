# PMIS — Pre-Deployment Release Checklist (Batch 11)

**Document ID:** `PMIS-DOC-RELEASE-CHECKLIST-11`  
**Baseline:** Commit `8510deff539921ca479c998502055c8881a1652e` + Batch 11 Hardening

---

## 1. Automated CI & Protected Artifact Gates (Required Before Any Deploy)

- [ ] CI `Lint / Type Check`: `flake8` (production packages & Batch 8/10 suites) and `mypy --explicit-package-bases` exit `0` with zero errors.
- [ ] CI `Protected Asset Hash Verification`: All 7 EXP-09 & canonical dataset SHA-256 hashes pass untouched (local check verified all 7 hashes).
- [ ] CI `Unit Tests (SQLite)`: Passes with `0` failures after fixing `LeaseWatchdog` `:memory:` cross-thread `SingletonThreadPool` race and `_DynamicStdoutHandler` stream closure (`Run #9` `47393201632` failed on `f2acbef`; raw step logs unavailable without GitHub auth; local post-fix suite `174 passed, 2 skipped` / full `219 passed, 32 skipped`).
- [ ] CI `PostgreSQL Integration Tests (live PG 16)`: Alembic `upgrade head` applies through `c4d8e1a2b901`; all PG tests execute with `PMIS_REQUIRE_PG=1` and JUnit XML gate reports `skipped=0, failures=0, errors=0`.
- [ ] CI `Full Regression Suite` & `End-to-End Demo Validation`: Pass cleanly against PostgreSQL 16.
- [ ] CI `Frontend Tests & Build`: `vitest run` (`8 passed | 1 skipped`) and `tsc -b && vite build` pass cleanly.

---

## 2. Security & Secret Configuration Check

- [ ] `PMIS_ENV=production` configured on both Render Web Service and Render Background Worker.
- [ ] `PMIS_ADMIN_API_KEY` generated cleanly (`>= 32` random characters; not any value in `KNOWN_INSECURE_SECRETS`).
- [ ] `PMIS_JWT_SECRET` generated cleanly (`>= 32` random characters; distinct from `PMIS_ADMIN_API_KEY`).
- [ ] `PMIS_CORS_ORIGINS` set strictly to explicit `https://` Vercel domain(s); zero wildcards `*`.
- [ ] `DATABASE_URL` points to managed PostgreSQL 16 (not SQLite!).
- [ ] Zero secrets placed in Vercel `VITE_*` variables (`VITE_API_BASE_URL` only).
- [ ] `/docs`, `/redoc`, and `/openapi.json` verified disabled (`404`) when `PMIS_ENV=production`.

---

## 3. Database, Migration & Runtime Verification Post-Deploy (Private Verification)

- [ ] Pre-deploy `python -m alembic current` confirms `c4d8e1a2b901 (head)` on Render PostgreSQL.
- [ ] `GET /health` returns `200` (`database_connected: true`, `dialect: "postgresql"`).
- [ ] `GET /ready` returns `200` (`ready: true`, `schema_ok: true`, `missing_tables: []`).
- [ ] Render Background Worker logs confirm `PMIS Allocation Worker started` with connected PostgreSQL engine.
- [ ] Case C remains `DISABLED` by default on standard run submissions unless explicitly enabled with `CONSTRAINED_QUOTA_REFILL` + future `replacement_cutoff_at`.
- [ ] Protected `EXP-09` SHA-256 check (`CompatibilityScoringService(verify_hashes=True)`) passes in runtime container.
- [ ] Smoke test `/api/v1/auth/me` (verify `401` on invalid credentials, `200` on valid scoped token) and confirm Vercel UI reaches Render API cleanly without CORS errors.
