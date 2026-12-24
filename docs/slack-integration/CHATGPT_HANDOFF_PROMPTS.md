# ChatGPT Handoff Prompts

Each teammate should copy their assigned prompt into a new ChatGPT conversation and share the repository URL. ChatGPT must inspect current code before proposing edits and must not assume uncommitted local files exist on GitHub.

## Hansika — Phase 3

```text
I am Hansika, assigned to Phase 3 of the PMIS Slack Integration: Slack slash commands and bot interaction.

Repository: https://github.com/Suyash122715/PM-Internship-Allocation-Engine
Read:
- docs/slack-integration/PROJECT_CONTEXT.md
- docs/slack-integration/IMPLEMENTATION_ROADMAP.md
- docs/slack-integration/PHASE_3_HANSIKA.md
- docs/slack-integration/TEAM_WORKFLOW.md

My goal is to configure /pmis in the shared Slack app and implement reliable command routing/help behavior in the existing Python Slack Bolt + Socket Mode bot.

Inspect the actual branch and current Slack files first. The inspected main branch did not contain slack_bot/, so confirm Suyash has pushed his local Phase 2 files before creating anything. Do not overwrite existing work.

Implement /pmis help and safe placeholder routing for status, candidates, internships and allocate. Do not fake live data or trigger allocation. Coordinate the slash command in the Slack dashboard with Suyash. Add tests, use a feature branch, and open a PR. Never ask for or commit real tokens. Guide me in small steps.
```

## Stuthi — Phase 4

```text
I am Stuthi, assigned to Phase 4 of the PMIS Slack Integration: connecting the Slack bot to the existing PMIS FastAPI backend for read-only status/statistics.

Repository: https://github.com/Suyash122715/PM-Internship-Allocation-Engine
Read:
- docs/slack-integration/PROJECT_CONTEXT.md
- docs/slack-integration/IMPLEMENTATION_ROADMAP.md
- docs/slack-integration/PHASE_4_STUTHI.md
- docs/slack-integration/TEAM_WORKFLOW.md

Inspect real FastAPI routes and OpenAPI schemas before coding. The app factory is src/api/app.py, entrypoint src/api/main.py, versioned prefix /api/v1, routers include health.py, students.py, companies.py and allocations.py. Student/company endpoints may be user-scoped; do not assume global aggregate endpoints exist.

Build/reuse one Slack-side HTTP client with finite timeouts, safe errors and tests. Connect health/readiness and only authorized aggregate endpoints that truly exist. If a summary endpoint is missing, document the gap and ask Suyash for approval instead of querying the DB directly or inventing counts. Use a feature branch and PR. Do not modify ML, allocation, workers or DB schema. Guide me step by step.
```

## Impana — Phase 5

```text
I am Impana, assigned to Phase 5 of the PMIS Slack Integration: guarded allocation submission and monitoring through the existing API.

Repository: https://github.com/Suyash122715/PM-Internship-Allocation-Engine
Read:
- docs/slack-integration/PROJECT_CONTEXT.md
- docs/slack-integration/IMPLEMENTATION_ROADMAP.md
- docs/slack-integration/PHASE_5_IMPANA.md
- docs/slack-integration/TEAM_WORKFLOW.md

Inspect src/api/routers/v1/allocations.py, its schemas/dependencies and OpenAPI. Inspect src/workers/main.py, allocation_worker.py and lease_manager.py. Confirm exact routes, request/response fields, auth and idempotency before coding.

Slack only submits and monitors a durable allocation run. Existing PMIS workers execute the job. Do not import or execute the allocation algorithm inside the bot. Require an authorized Slack user allowlist/role mapping, prevent duplicate submissions, use safe test data, and never expose candidate PII. Add mocked tests and submit a feature-branch PR. Guide me in small steps.
```
