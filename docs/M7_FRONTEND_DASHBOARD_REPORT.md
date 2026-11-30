# PMIS M7 — Frontend Administrative Dashboard Report
**Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Stage**: M7 — Frontend Administrative Dashboard  
**Date**: November 2026  

---

## 1. CI Status (Honest Reporting)
- `.github/workflows/ci.yml` is present locally as an untracked file and has not been pushed to `origin/main` yet; GitHub CLI (`gh`) and remote GitHub API access are unavailable in this local sandbox.
- Therefore, **CI status cannot be verified from this environment**, and **live PostgreSQL 16 CI execution has NOT yet been confirmed**.

---

## 2. Frontend Stack & Run Commands
- **Stack**: React 19 + TypeScript 5.7 + Vite 6 + Vitest 3 + React Testing Library.
- **Configuration**: Environment-based via `frontend/.env.example` (`VITE_API_BASE_URL`, defaulting to Vite dev proxy or same-origin). No API keys or secrets are embedded in source code.
- **Commands**:
  ```powershell
  cd frontend
  npm install
  npm run dev      # Starts Vite dev server on http://127.0.0.1:5173
  npm run test     # Runs Vitest unit tests
  npm run build    # Type-checks (tsc -b) and builds production bundle
  ```

---

## 3. Screens & Features Implemented
1. **Authentication (`LoginView.tsx`, `AuthContext.tsx`)**:
   - Supports `X-API-Key` and `Authorization: Bearer <role>:<user_id>[:org_id]` (`SCHEME_ADMIN`, `SYSTEM_AUDITOR`, `EMPLOYER`, `APPLICANT`).
   - Verifies credentials against the backend `authenticate_user` guard before establishing a `sessionStorage` session.
   - Automatically transitions to an explicit re-authentication banner on HTTP `401 Unauthorized`.
2. **Dashboard Overview (`OverviewView.tsx`)**:
   - Displays live `/health` (liveness) and `/ready` (readiness, DB dialect, schema status, outbox queue pending count & age).
   - Tracks session-submitted or manually looked-up Run IDs via `GET /api/v1/allocations/runs/{run_id}`, computing status counts with loading, empty, error, and retry states.
3. **Create Allocation Run (`CreateRunView.tsx`)**:
   - Restricted to `SCHEME_ADMIN`; validates weights summing to `1.0 ± 1e-4`, cutoff bounds, seed, and optional market JSON.
   - Includes a **Load Synthetic Demo Payload** button using unmistakable `DEMO-SYNTHETIC-*` IDs.
   - Requires confirmation dialog, sends `Idempotency-Key`, shows `202 Accepted` + `run_id`, and polls run status until `COMPLETED` or `FAILED`.
4. **Allocation Results (`ResultsView.tsx`)**:
   - Uses `GET /api/v1/allocations/runs/{run_id}/results` with summary cards, pagination, `quota_compartment` filter, and `internship_id` filter.
   - Locks `internship_id` to `organizationId` for `EMPLOYER` principals and restricts access for `APPLICANT` principals.
5. **Validation & Explanations (`ValidationAndExplanationsView.tsx`)**:
   - Displays `GET /api/v1/allocations/runs/{run_id}/validation`, explicitly separating **Vertical Social Category Quota Checks** (`GEN/SC/ST/OBC_NCL/EWS`) from **Deferred Horizontal Reservations** (`Women`, `PwD`) using `statutory_reservation_scope`.
   - Fetches candidate narratives via `GET /api/v1/allocations/runs/{run_id}/candidates/{candidate_id}/explanation` (locking `candidate_id` to `userId` for `APPLICANT` principals).

---

## 4. Backend/API Limitations Discovered
- **No Global Run-List Endpoint**: The backend currently exposes `GET /api/v1/allocations/runs/{run_id}` (single-run lookup) but no `GET /api/v1/allocations/runs` list endpoint. Accordingly, the Overview screen tracks runs submitted or looked up in browser storage and labels counts transparently as **Session-Tracked Allocation Runs**.
- **Horizontal Reservations Deferred**: As reported by `statutory_reservation_scope`, horizontal reservations (Women, PwD) are not operationalized.
