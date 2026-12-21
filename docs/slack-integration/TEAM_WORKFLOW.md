# Team Workflow — PMIS Slack Integration

## Owners

| Person | Phase | Branch |
|---|---|---|
| Hansika | 3 — Slash commands | `feature/phase-3-slack-commands` |
| Stuthi | 4 — Backend read integration | `feature/phase-4-backend-integration` |
| Impana | 5 — Allocation submission/monitoring | `feature/phase-5-allocation-integration` |
| Suyash | Coordinator, Slack app owner, reviews | `main` protected by PR workflow |

## Git workflow

Each teammate:
```bash
git clone https://github.com/Suyash122715/PM-Internship-Allocation-Engine.git
cd PM-Internship-Allocation-Engine
git switch main
git pull origin main
git switch -c <assigned-branch>
```

Before pushing:
```bash
git status
git add <only-your-phase-files>
git commit -m "feat(slack): <phase-specific summary>"
git push -u origin <assigned-branch>
```
Then open a PR into the default branch. Do not push directly to `main`.

## Provisional file ownership

- Hansika: Slack command registration/routing and tests (likely `slack_bot/commands.py`), plus shared Slack dashboard slash command.
- Stuthi: shared HTTP API client and read integration (likely `slack_bot/api_client.py`).
- Impana: allocation submission/monitoring integration and tests; coordinate before touching shared command/client files.
- Suyash: app bootstrap/configuration and integration review (likely `slack_bot/app.py`, `slack_bot/config.py`).

The inspected GitHub `main` branch did not contain `slack_bot/`. Confirm Suyash's local Phase 2 files are pushed before creating/replacing these files. Avoid concurrent edits to the same file.

## Integration order
1. Hansika agrees command routing and registers `/pmis`.
2. Stuthi agrees the HTTP client contract and implements read methods.
3. Impana adds allocation methods and guarded command behavior.
4. Suyash reviews and integrates PRs.
5. Run full tests and one end-to-end test with one designated Socket Mode process.

## Shared rules
- Use one API client module and configured base URL.
- Keep synchronous Bolt `App` paired with synchronous `httpx.Client`, unless a separately reviewed migration is approved.
- Acknowledge Slack commands immediately.
- Use typed errors and safe user-facing messages.
- Only Phase 5 implements allocation submission.
- Existing worker remains the execution owner.

## Secrets and Slack dashboard
- Suyash remains Slack app owner.
- Hansika may be an app collaborator to create/configure `/pmis`; grant only the least privileged role that can do so.
- Stuthi and Impana do not need dashboard access for local API/client work.
- Do not share Suyash's token values. Rotate credentials exposed in screenshots. Each developer uses authorized local credentials or an approved secret manager.
- Keep `.env` ignored. Commit placeholder names only in `.env.example`.
- Only one designated developer should run the shared Socket Mode app during coordinated live testing.

## PR checklist
- [ ] Scope matches assigned phase.
- [ ] No unrelated PMIS core changes.
- [ ] No secrets, PII, local DB files or model artifacts.
- [ ] Tests added/updated and passing.
- [ ] Error and timeout paths covered.
- [ ] API paths/schemas verified from source/OpenAPI.
- [ ] PR includes test commands and results.
- [ ] Suyash reviews before merge.
