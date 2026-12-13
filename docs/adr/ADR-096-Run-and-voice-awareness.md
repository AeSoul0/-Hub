# ADR-096: Run and voice awareness in Aurora

## Status

Accepted.

## Context

The Control Plane reads durable run state and current voice settings. Aurora's fixed app
context describes the pages, and users expect Aurora to answer questions about what those
pages show and act on requests such as “retry the last run” or “use Lessac Medium.”

## Decision

- The backend supplies a short status summary of the caller's latest earlier top-level run
  when the caller asks about it. It resolves workspace and owner from the authenticated
  principal. The summary contains the lifecycle status and a checker failure category when
  available.
- Explicit retry commands resolve to the original task of the latest unsuccessful run and
  execute as a fresh run in the same conversation. The worker receives bounded evidence about
  the failure and completed tool calls. An analysis-only request has no tools and can explain a
  checker failure independently. The checkpoint, event timeline and audit link to the source run.
  Retries and repairs use the normal tool policy, approvals, budgets and checker.
- The authenticated task text scopes app inspection tools to that run. Aurora can inspect
  current app and voice settings and request one-time approval for supported changes. Voice
  selection uses the existing audited settings service. Piper downloads its model on first use.
- The Nucleo's attachment picker sends bounded images or documents with their message. Documents
  are extracted locally. The model receives attachment content as untrusted reference data, and the
  run stores it for approval resume and explicit retry. The upload endpoint and the composer use
  the same three editable limits from Settings.
- Requests to create or edit files scope the corresponding tools to that operation in the current
  run. The file policy checks the target directory and the owner approves any replacement.
- A Pomodoro uses ordinary reminders for both phase endings. The backend schedules the alerts
  together, including for the instant command that starts the default 25-minute and 5-minute phases.

## Consequences

Aurora can use backend facts about the prior run and the voice. A retry can repeat previously
completed steps, subject to the same policy and approvals as any new run. The settings and
run history of a desktop installation are still local to that installation.
