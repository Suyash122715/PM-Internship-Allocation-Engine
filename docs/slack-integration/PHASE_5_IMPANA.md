# Phase 5 — Impana: Allocation Submission and Monitoring

## Goal
Allow an authorized Slack user to submit an allocation run through the existing FastAPI API and monitor it. The existing PMIS worker executes the job.

## Inspect first
- `src/api/routers/v1/allocations.py` and its schemas/dependencies/OpenAPI.
- `src/workers/main.py`, `allocation_worker.py`, `lease_manager.py`.
- `src/allocation/` only to understand contracts; do not change algorithm modules.
- Coordinate the shared API client with Stuthi and command routing with Hansika.

## Tasks
1. Confirm exact allocation submission endpoint, method, payload, auth and response.
2. Confirm run status/results endpoints and response schemas.
3. Add submit/status/results functions to the shared `slack_bot/api_client.py`.
4. Implement guarded `/pmis allocate` submission; do not run matching in the Slack process.
5. Require a trusted Slack user allowlist or approved role mapping; deny by default.
6. Use backend-supported idempotency or a reliable duplicate-submission guard.
7. Return actual run ID and accepted/pending status. Never report completion on submission alone.
8. Add a status subcommand such as `/pmis run <run_id>`, agreed with Hansika.
9. Fetch results only after the backend reports successful terminal state.
10. Use private/ephemeral responses for sensitive details.
11. Test accepted, duplicate, unauthorized, timeout, backend rejection, pending/running/failed/completed and results cases.
12. Use a safe test scenario/batch only after Suyash approves.

## Acceptance
- Unauthorized users cannot submit.
- Duplicate delivery does not create unintended duplicate runs.
- Actual run ID/status are returned.
- Existing worker executes the allocation.
- Status/results reflect persisted backend state.
- Failures are reported truthfully.
- Quota, eligibility, audit, retry and worker behavior are unchanged.
- PR includes test commands and redacted evidence.

## Do not
- Import/call `QuotaDeferredAcceptanceEngine` directly from Slack.
- Bypass FastAPI or the worker queue.
- Change quota, matching, replacement, lease, retry or dead-letter logic.
- Trigger production allocation without approval.
- Expose candidate PII or protected-category attributes.
