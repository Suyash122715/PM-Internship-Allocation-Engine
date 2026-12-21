# PMIS Project Context for Slack Integration

## 1. Project identity

- **Project:** SIH25033 — AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS).
- **Purpose:** An explainable, quota-aware, two-sided, many-to-one stable allocation platform. It is not merely a recommendation or candidate-shortlisting system.
- **Main repository:** https://github.com/Suyash122715/PM-Internship-Allocation-Engine

## 2. Existing architecture observed in the repository

The inspected repository documents and implements a tiered architecture:

1. **Compatibility scoring:** XGBoost/gradient-boosted compatibility estimation based on candidate–internship features. Protected demographic attributes are excluded from compatibility scoring.
2. **Preference and constraint construction:** Candidate-submitted ranked preferences, company-side priority, and hard eligibility/veto filters.
3. **Quota-aware allocation:** Candidate-proposing deferred acceptance / Gale–Shapley with internship capacity and reservation compartments, plus Case B vacancy conversion and Case C replacement/displacement handling.
4. **Explainability and audit:** SHAP feature attribution for compatibility plus allocation decision/audit records.
5. **Platform:** FastAPI, SQLAlchemy, database persistence, independent workers, and React administration UI.

The repository README reports a canonical dataset of 5,740 candidates, 4,347 internships, and 34,865 candidate–internship pairs/labels. These are dataset documentation figures, not necessarily live database counts.

## 3. Important repository paths observed

- `src/api/main.py`: Uvicorn entry point; creates the FastAPI app.
- `src/api/app.py`: application factory; includes root health router and the `/api/v1` router.
- `src/api/routers/v1/router.py`: mounts versioned routers.
- `src/api/routers/v1/health.py`: health and readiness endpoints.
- `src/api/routers/v1/allocations.py`: allocation submission, run status, results, candidate explanation, validation, offer/vacancy/replacement routes.
- `src/api/routers/v1/students.py`: student profile, catalog, eligibility, preferences, outcome and offer routes.
- `src/api/routers/v1/companies.py`: company internships and company allocation roster.
- `src/allocation/`: allocation schemas, eligibility, preference builder, priority engine, deferred acceptance, quota policy, replacement, validation, explanations, and service.
- `src/workers/main.py`: independent allocation worker process.
- `src/workers/allocation_worker.py`, `src/workers/lease_manager.py`, `src/workers/outbox_relay.py`: worker and recovery/outbox components.
- `src/database/`: SQLAlchemy configuration, models and repositories.
- `tests/unit/`, `tests/integration/`: existing test suites.
- `requirements.txt`: FastAPI, Uvicorn, Pydantic, SQLAlchemy, Alembic, psycopg, httpx and testing dependencies.

Use the actual code and OpenAPI schema as source of truth. Markdown architecture documents may describe intended design; route implementation and tests determine what is currently callable.

## 4. Slack integration design

A separate Python Slack Bolt app connects through Socket Mode:

```
Slack workspace
   |
   | slash command / interactive action
   v
Slack Bolt app (Socket Mode)
   |
   | authenticated HTTP request
   v
Existing PMIS FastAPI service (/api/v1/...)
   |
   +--> database / repositories
   |
   +--> durable allocation run submission
            |
            v
       existing PMIS worker
            |
            v
       existing allocation pipeline
```

Slack is a client. It must not import and execute the allocation engine directly.

## 5. Current Slack setup state

The user reports:
- Slack app named PMIS Bot created.
- Bot installed in a workspace and invited to `#pmis-admin`.
- Socket Mode enabled and app-level token generated with `connections:write`.
- Bot token and app token placed in a local `.env`.
- Local `python -m slack_bot.app` started and printed that the bot is running.
- Mention did not receive a reply.
- `/pmis` returned “not a valid command”.

Credential safety: previous screenshots exposed partial token values. Rotate/revoke those tokens and use fresh credentials. Never place real values in source, docs, screenshots, issues, or Git. `.env` must remain ignored. Share secrets only through an approved secret manager; each developer should use their own authorized local credentials.

The inspected GitHub `main` root did not show `slack_bot/`; confirm whether local Slack files are uncommitted or on another branch before integration.

## 6. Security and privacy constraints

- Verify Slack requests through Slack Bolt's supported verification mechanisms; Socket Mode still requires valid tokens.
- Use a dedicated PMIS API credential or narrowly scoped service identity. Do not reuse personal admin credentials.
- Do not log tokens, Authorization headers, candidate PII, or protected-category attributes.
- Use ephemeral/private responses for any candidate-specific output; avoid public channel disclosure.
- Only explicitly authorized Slack users may trigger allocation.
- Allocation submission must be idempotent or guarded against duplicate command delivery.
- Do not expose raw database records in Slack.
- Use safe test scenarios and test batches before production-like runs.
