# Phase 4 — Stuthi: PMIS FastAPI Read Integration

## Goal

Connect the Slack bot to the existing PMIS FastAPI service for truthful health/readiness and aggregate candidate/internship summaries where supported.

## Start here

1. Read [Project Context](PROJECT_CONTEXT.md) and [Roadmap](IMPLEMENTATION_ROADMAP.md).
2. Create branch `feature/phase-4-backend-integration`.
3. Inspect the current Slack bot source after Phase 3's files are available. Coordinate function signatures with Hansika and Suyash.
4. Run the existing API locally using the repository entrypoint:
   `python -m src.api.main`
   or
   `uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload`.
5. Inspect `/docs` and `/openapi.json`. Confirm actual API prefix, route paths, auth requirements and schemas.

## Repository facts to inspect

- App factory: `src/api/app.py`.
- Versioned router prefix: `/api/v1`.
- Health router: `src/api/routers/v1/health.py`.
- Students router: `src/api/routers/v1/students.py`.
- Companies router: `src/api/routers/v1/companies.py`.
- Allocation router: `src/api/routers/v1/allocations.py`.

The students/companies endpoints are user/company scoped. Do not treat them as global statistics endpoints unless code proves that they are. If aggregate admin counts are absent, document the gap and ask Suyash to approve a dedicated read-only admin summary endpoint. Do not bypass API auth or access the DB directly from the Slack bot.

## Implementation tasks

1. Create or complete `slack_bot/api_client.py` as the only HTTP boundary between Slack and FastAPI.
2. Use `httpx.Client` for the current synchronous Bolt `App` unless the app is deliberately migrated to `AsyncApp` in a separately reviewed change.
3. Configure base URL from `PMIS_API_URL`; validate it at startup.
4. Add finite connect/read/write/pool timeouts.
5. Implement `get_health()` and, if useful, `get_readiness()` against exact discovered routes.
6. Add candidate and internship summary functions only if an authorized aggregate API exists. Otherwise return a typed “not supported yet” result for the command layer to render.
7. Handle connection errors, timeouts, non-2xx responses, invalid JSON and schema mismatches distinctly.
8. Never log Authorization headers, tokens, candidate PII or protected-category data.
9. Add mocked unit tests for success, timeout, connection failure, 401/403, 5xx and malformed payloads.
10. Update `.env.example` with variable names only, if required. Never update `.env`.

## Acceptance criteria

- Slack status reflects real FastAPI health/readiness, not a hardcoded “online”.
- Candidate/internship summaries are based on actual authorized aggregate responses or explicitly report that such endpoint is not yet available.
- No fake counts.
- No database access from the Slack process.
- Tests pass without live secrets.
- PR documents exact routes and sample redacted response shapes.

## Do not

- Modify ML inference, SHAP, allocation algorithms, worker lifecycle or DB schema without explicit approval.
- Guess endpoint paths or response fields from architecture diagrams.
- Expose student-level data in public Slack channels.
- Implement allocation submission; that belongs to Phase 5.
