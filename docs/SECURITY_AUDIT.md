# PMIS — Security Audit & Hardening Summary (Batch 11)

**Document ID:** `PMIS-DOC-SECURITY-AUDIT-11`  
**Baseline Commit:** `8510deff539921ca479c998502055c8881a1652e` + Batch 11 hardening fixes  
**Scope:** FastAPI Auth, JWT, RBAC, Tenant Isolation, Validation, Secrets, CORS, Database & Logging

---

## 1. Authentication & Cryptographic Token Handling ([security.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/security.py))

- **Strict Credential Verification:** `authenticate_user` accepts **only** constant-time `X-API-Key` (`secrets.compare_digest` -> `SCHEME_ADMIN`) or HS256-signed Bearer JWT (`verify_access_token`). Unsigned headers (`X-User-Role`, legacy bearer strings) are ignored.
- **JWT Verification Guarantees:** `verify_access_token` validates 3-segment structure, enforces `header.get("alg") == "HS256"`, verifies HMAC-SHA256 signature via `hmac.compare_digest`, rejects missing or expired `exp` claims, requires valid `Role` enum and non-empty `sub`, and enforces generic `401` responses without leaking internal parse details.
- **Scoped Token Issuance (`POST /api/v1/auth/token`):** Protected by `require_roles(Role.SCHEME_ADMIN)`. Enforces TTL bounds (`60s <= expires_in_seconds <= 86400s`) and rejects `EMPLOYER` token minting without a non-empty `organization_id` (`400`).

---

## 2. RBAC & Multi-Tenant Organization Isolation

| Surface | Allowed Roles | Ownership / Scoping Check | Verified Status |
| :--- | :--- | :--- | :---: |
| `POST /api/v1/allocations/runs` | `SCHEME_ADMIN` | Global admin submission (`require_roles(Role.SCHEME_ADMIN)`) | Verified |
| `GET /api/v1/allocations/runs/{id}/results` & `/companies/me/allocations/{id}` | `SCHEME_ADMIN`, `SYSTEM_AUDITOR`, `EMPLOYER` | `EMPLOYER` restricted via `_get_allowed_employer_internship_ids(principal)`; cross-org or missing `organization_id` returns `403`. `APPLICANT` receives `403`. | Verified |
| `GET /api/v1/allocations/runs/{id}/candidates/{cid}/explanation` & `/students/me/allocations/{id}` | `APPLICANT`, `SCHEME_ADMIN`, `SYSTEM_AUDITOR` | `APPLICANT` blocked (`403`) if `principal.user_id != candidate_id`. | Verified |
| Student `/offer`, `/offer/accept`, `/offer/decline` | `APPLICANT` | Operates exclusively on `principal.user_id`; cross-student offer queries on `/runs/{id}/offers/{cid}` and `/audit` return `403`; non-applicants cannot accept/decline (`403`). | Verified |
| `POST /runs/{id}/offers/expire` & `POST /runs/{id}/replacement/process` | `SCHEME_ADMIN` | Strictly `SCHEME_ADMIN`; `APPLICANT`, `EMPLOYER`, and `SYSTEM_AUDITOR` rejected with `403`. | Verified |
| `GET /runs/{id}/vacancies` | `SCHEME_ADMIN`, `SYSTEM_AUDITOR` | Rejects `APPLICANT` & `EMPLOYER` with `403`. | Verified |
| `Student` profile/preferences & `Company` CRUD | `APPLICANT` / `EMPLOYER` | Scoped strictly to `principal.user_id` and `principal.organization_id`; cross-tenant listing updates return `403`. | Verified |

---

## 3. Input Validation, Error Handling & Data Immutability

- **Schema & Policy Validation:** Pydantic v2 validators enforce weight sum (`1.0 +- 1e-4`), cutoff range (`0.0..100.0`), preference continuity (`<= 5` choices), company quota ceiling (`sum(quotas) <= total_openings`), and Case C cutoff presence (`POL-C-03`: future UTC `replacement_cutoff_at` mandatory when `CONSTRAINED_QUOTA_REFILL` is selected).
- **Preference & Snapshot Locks:** Student preference mutations return `409 PREFERENCES_LOCKED` if bound to an active/completed run snapshot. Snapshot payloads are guarded by ORM/SQL listeners (`snapshot_validator.py`) and PostgreSQL `BEFORE UPDATE/DELETE` triggers (`e4f891a2b3c4`).
- **Sanitized Error Responses ([errors.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/errors.py)):** Unhandled exceptions log server-side correlation IDs and return generic `500 INTERNAL_SERVER_ERROR` bodies without tracebacks, SQL errors, or DB URIs.

---

## 4. Secrets, CORS, Database & Logging Security

- **Fail-Closed Production Config ([config.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/api/config.py)):** In `production` (now normalized from `prod` as well), `APIConfig` refuses startup if `PMIS_ADMIN_API_KEY` or `PMIS_JWT_SECRET` is missing, `< 32` characters, or in `KNOWN_INSECURE_SECRETS`, disables `/docs`, `/redoc`, and `/openapi.json` by default, and rejects wildcard `*` CORS origins or missing `PMIS_CORS_ORIGINS`.
- **Frontend Secret Hygiene:** `VITE_API_BASE_URL` contains only the backend URL. Admin/user credentials are kept in memory / `window.sessionStorage` (`AuthContext.tsx`) and cleared on logout/401/user-switch (`runHistory.ts`); zero secrets live in Vite client bundles.
- **Database Transaction Boundaries:** All offer mutations (`OfferRepository`), replacement passes (`CaseCReplacementRepository`), and worker commits (`AllocationRepository`) execute inside explicit single DB transactions with PostgreSQL row locks (`FOR UPDATE` / `SKIP LOCKED`) and atomic rollback on exception or stale fencing token.
- **Log Redaction ([logging_config.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/logging_config.py)):** `configure_logging()` is initialized by `create_app()` and `src.workers.main`, enforcing JSON redaction in production (`[REDACTED]`), and uses `_DynamicStdoutHandler` so swapped or closed `sys.stdout` buffers never trigger `ValueError: I/O operation on closed file` logging failures.

---

## 5. Security Advisories / Post-Student-Project Recommendations

1. **HTTPS & TLS Enforcement:** Terminate TLS on Vercel (Frontend) and Render (Backend API) and enforce PostgreSQL SSL (`sslmode=require`) when using external DB connections.
2. **Public User Authentication IdP:** `/api/v1/auth/token` requires a `SCHEME_ADMIN` credential to mint scoped JWTs. For a public multi-user production rollout beyond student project demos, place an OAuth2/OIDC Identity Provider or signed login service in front of `/auth/token` rather than sharing admin credentials with end users.
3. **Rate Limiting:** Configure Render Edge/Cloudflare IP rate limiting on `/api/v1/auth/token`, `/offer/accept`, and `/offer/decline` in public internet exposure.
