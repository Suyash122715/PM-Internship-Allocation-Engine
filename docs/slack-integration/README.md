# PMIS Slack Integration — Team Handoff

**Repository:** [PM-Internship-Allocation-Engine](https://github.com/Suyash122715/PM-Internship-Allocation-Engine)  
**Handoff branch:** `docs/slack-team-handoff`  
**Coordinator:** Suyash  
**Phase 3 owner:** Hansika  
**Phase 4 owner:** Stuthi  
**Phase 5 owner:** Impana

## Purpose

Build a small Slack interface for the existing PMIS platform. Slack is an additional control/visibility surface; it is not a replacement for the FastAPI backend, database, ML scoring, allocation engine, or workers.

## Read in this order

1. [Project context](PROJECT_CONTEXT.md)
2. [Implementation roadmap and shared contracts](IMPLEMENTATION_ROADMAP.md)
3. [Phase 3 — Hansika: Slack commands](PHASE_3_HANSIKA.md)
4. [Phase 4 — Stuthi: backend read integration](PHASE_4_STUTHI.md)
5. [Phase 5 — Impana: allocation integration](PHASE_5_IMPANA.md)
6. [Team workflow](TEAM_WORKFLOW.md)
7. [ChatGPT handoff prompts](CHATGPT_HANDOFF_PROMPTS.md)

## Current state — read carefully

The Slack app and Socket Mode app-level token have been created in the Slack dashboard. A local Python Slack Bolt process has been reported to start successfully and load environment variables.

However, the initial bot mention test did not receive a reply, and Slack reported that `/pmis` is not a valid command. Therefore:

- The local process starting is verified by the user's terminal report.
- Slash command registration and handler behavior are **not yet verified**.
- App mention event subscription and handling are **not yet verified**.
- The Slack bot source shown in the user's local VS Code has not been confirmed in the repository's inspected `main` branch. The repository root inspected for this handoff did not contain a `slack_bot/` directory. Hansika must check the latest local branch/commit before assuming those files are on GitHub.
- No live allocation should be triggered until authorization, idempotency, and test-batch safety are established.

## Non-goals

- Do not rebuild or replace the ML model.
- Do not implement a second allocation algorithm.
- Do not move worker execution into the Slack process.
- Do not create a second database.
- Do not expose candidate PII or protected-category details in public Slack channels.
- Do not commit tokens, `.env`, database files, model artifacts, or private candidate data.

## Branches

- `feature/phase-3-slack-commands`
- `feature/phase-4-backend-integration`
- `feature/phase-5-allocation-integration`

All work must be submitted as pull requests into the repository's default branch. Do not push directly to `main`.
