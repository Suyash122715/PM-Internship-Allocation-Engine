# Phase 3 — Hansika: Slack Slash Commands

## Goal

Make the PMIS Slack app accept and route a small set of slash commands. This phase owns Slack command configuration and command parsing, not backend business logic or allocation execution.

## Start here

1. Read [Project Context](PROJECT_CONTEXT.md) and [Roadmap](IMPLEMENTATION_ROADMAP.md).
2. Clone the repository and create branch `feature/phase-3-slack-commands`.
3. Check whether `slack_bot/` exists on the latest branch. The inspected `main` branch did not contain it. If Suyash has local uncommitted files, ask him to push/share those files first; do not recreate blindly.
4. Confirm dependencies in `requirements.txt`; Slack Bolt may need to be added in a separate focused dependency change.
5. Never request or commit Suyash's actual tokens. Use your own authorized local app credentials or test with mocked Slack client/Socket Mode fixtures.

## Slack dashboard tasks

The Slack app is shared. Coordinate with Suyash before changing it.

1. Open PMIS Bot in the Slack API dashboard.
2. Under **Slash Commands**, create `/pmis`.
3. With Socket Mode enabled, the command's Request URL is not used for Socket Mode delivery; do not invent a public URL.
4. Save the command and ensure the app is installed/reinstalled if Slack prompts for updated permissions.
5. Do not add unrelated event subscriptions/scopes.
6. Test in the intended workspace and `#pmis-admin`.

App mention events are separate from slash commands. If the team wants `@PMIS Bot` to respond, separately subscribe to `app_mention`, add `app_mentions:read`, reinstall, and implement/test the event handler. Do not confuse mention events with `/pmis`.

## Code tasks

1. Inspect current `slack_bot/app.py`, `commands.py`, `config.py` and existing command registration. Preserve working setup.
2. Implement one `/pmis` handler with robust parsing of `command["text"]`.
3. Implement:
   - `help`: list supported commands and short descriptions;
   - `status`: initially a clearly labelled bot-process status or delegate to the Phase 4 API client after interface agreement;
   - `candidates`, `internships`, `allocate`: route to clear “integration pending” messages until Phase 4/5 functions are merged. Do not fake data or claim allocation occurred.
4. Handle empty text, unknown subcommands and extra whitespace.
5. Call `ack()` promptly before work. Use the synchronous or asynchronous style consistently with the configured Bolt `App`; do not mix `await` into a synchronous handler.
6. Keep handlers thin. Put parsing/formatting in testable helper functions if appropriate.
7. Add unit tests for command parsing and response routing. Mock Slack interactions; tests must not require live tokens.
8. Add any missing dependencies to `requirements.txt` with compatible constraints after checking existing entries.

## Expected initial behavior

- `/pmis help` returns concise help.
- `/pmis status` returns an honest local bot status until API integration is complete.
- `/pmis candidates` and `/pmis internships` state that live statistics integration is pending.
- `/pmis allocate` must not trigger an allocation in Phase 3; it states that guarded allocation integration is pending.
- Unknown input returns usage/help.

## Acceptance criteria

- Slack recognizes `/pmis` (not “not a valid command”).
- The running bot receives the command over Socket Mode.
- `/pmis help` responds reliably.
- Empty/unknown commands are handled.
- Tests pass without live credentials.
- No real tokens, PII, or fake operational metrics are committed.
- PR targets the default branch and includes test evidence.

## Do not

- Modify `src/allocation/`, `src/workers/`, database models, or allocation APIs.
- Implement Phase 4/5 logic.
- Trigger real allocation.
- Commit `.env`.
