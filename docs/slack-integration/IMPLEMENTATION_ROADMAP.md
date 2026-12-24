# Slack Integration Roadmap and Shared Contracts

## Phase status

| Phase | Owner | Scope | Status |
|---|---|---|---|
| 1 | Suyash | Slack app/workspace setup, Socket Mode token | Setup reported complete |
| 2 | Suyash | Local Python bot skeleton and environment | Process starts; mention response not verified |
| 3 | Hansika | Slash command registration, routing and help/status responses | Pending |
| 4 | Stuthi | Read-only FastAPI integration and Slack statistics | Pending |
| 5 | Impana | Safe allocation submission and run-status/results integration | Pending |

Do not describe Phase 2 as fully functionally tested until the mention behavior is fixed or explicitly declared out of scope and the bot's Socket Mode connection is confirmed in logs.

## Recommended command surface

Keep the first version deliberately small:

- `/pmis help` — command help.
- `/pmis status` — API health/readiness summary (distinguish service liveness from readiness).
- `/pmis candidates` — candidate summary only if an authorized aggregate endpoint exists.
- `/pmis internships` — internship/vacancy summary only if an authorized aggregate endpoint exists.
- `/pmis allocate` — guarded allocation submission; no production execution during development.

Optional future command: `/pmis run <run_id>` or `/pmis allocation-status <run_id>`. Do not overload system health status with allocation-run status.

## Existing API discovery

The versioned router is mounted under `/api/v1`. The repository contains:
- health/readiness router in `src/api/routers/v1/health.py`;
- allocation router in `src/api/routers/v1/allocations.py`;
- student router in `src/api/routers/v1/students.py`;
- company router in `src/api/routers/v1/companies.py`.

The allocation router defines handlers for submission, run status, run results, candidate explanation, validation, offer status/audit, vacancies and replacement processing. Before coding, inspect the decorators and Pydantic request/response schemas in the current branch and verify the live `/openapi.json` / `/docs`. Do not guess endpoint paths, HTTP methods, request bodies, response fields, or authentication headers.

The student and company routers are primarily user-scoped and may require authentication. Do not call them using fabricated user identities. If aggregate candidate/internship statistics are not available, either:
1. show a truthful “aggregate endpoint not currently available” response, or
2. propose a narrowly scoped admin statistics endpoint to the project coordinator for approval.
Do not query the database directly from Slack.

## Shared Python contracts (agree before integration)

Keep the Slack app's HTTP client in one module, e.g. `slack_bot/api_client.py`. Suggested interface only; adapt to actual response schemas:

- `get_health()`
- `get_readiness()`
- `get_candidate_summary()` (only if a supported aggregate endpoint exists)
- `get_internship_summary()` (only if a supported aggregate endpoint exists)
- `submit_allocation(payload, idempotency_key)`
- `get_allocation_status(run_id)`
- `get_allocation_results(run_id)`

Use explicit typed return models or validated dictionaries. Set finite connection/read timeouts. Raise typed client exceptions for network, HTTP, authorization, and schema failures. Do not swallow errors or return fake success.

## Slack command handling rules

- Acknowledge slash commands immediately (within Slack's deadline).
- For work that may take longer, acknowledge and respond/update asynchronously using supported Bolt response mechanisms.
- Keep messages concise and formatted with Slack Block Kit only where useful.
- Return safe error messages; put diagnostic details in structured server logs without secrets.
- Restrict allocation to an allowlist or role mapping configured server-side. Do not trust user-supplied role text.
- Use idempotency or a duplicate-submission guard for allocation triggers.
- Keep allocation execution in existing workers; Slack should only submit and monitor.

## Suggested environment variables

Use names, never actual values, in docs:
- `SLACK_BOT_TOKEN`
- `SLACK_APP_TOKEN`
- `PMIS_API_URL`
- `PMIS_SLACK_API_KEY` or another approved service credential, if the backend auth design requires it.
- `PMIS_SLACK_ALLOCATOR_IDS` or equivalent authorized Slack user IDs, if an allowlist is adopted.

The current user's local config uses `PMIS_API_URL` defaulting to `http://localhost:8000`. Confirm this is the correct API host and path before integration. The repository's API entrypoint is `python -m src.api.main` or `uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload`.

## Definition of integrated completion

- Every command is registered in Slack and handled by the running bot.
- Health/readiness results reflect the real API.
- Candidate/internship summaries use supported, authorized aggregate data or clearly state the endpoint is unavailable.
- Allocation submission returns the actual accepted run identifier/status.
- Status/results commands read the actual run state.
- Unauthorized users cannot trigger allocation.
- Duplicate delivery cannot create unintended duplicate runs.
- Worker owns execution; Slack never executes the matching algorithm.
- Tests cover success, invalid input, API offline, timeout, authorization failure and duplicate submission.
