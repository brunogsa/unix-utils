# Coder metrics check - what the orchestrator does around it

Load this at the first coder dispatch in either lane (§4.0). Both coders run `measure-quality-metrics.py --per-unit` themselves. The orchestrator handles the remaining steps.

## 1. Tool map

Coders cannot spawn the inspector, so the orchestrator builds the per-session tool map before the first dispatch that needs it.

Follow [measure-code-changes](../../measure-code-changes/SKILL.md) to dispatch the inspector only if `/tmp/quality-metrics_<session id>.json` lacks an entry for this repo and base ref.

Include `session-id: <your own session id>` in the Optional block of every coder dispatch in either lane.

- [Why] The orchestrator owns the map. A coder using its own id would fall back to global tools.

Use the directory name immediately above `scratchpad` in the main session's scratchpad path for the coders' session ID, the implement state file's `session_id` and `<SESSION_ID>`.

Read the map once per run, never per task. Follow that skill's instructions for verifying the inspector's report and editing the tool detector.

## 2. Asks

The coder reports each tooling problem as an `ask` record in its Ask field. It never asks the human.

Follow [measure-code-changes](../../measure-code-changes/SKILL.md) for repair and deferral. The main session fixes tools in every mode unless the user explicitly requests `defer`.

Never re-dispatch the same task. The coder committed its change to HEAD before sending the `ask`.

Fix the tool without asking. Create a follow-up task to rerun `--per-unit --files <those files>` on the committed task's files. Include the fix in its Context.

For explicit `defer`, run `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`. Use the `ask` record's exact `tool` value because the map matches strings literally.

A deferred metric receives a pessimistic score without blocking commits. Do not re-dispatch anything on `defer`.

## 3. Claimed exceptions

A coder that claims an exception names the file, function, metric, saved split diff path, and split value under its report's Exceptions claimed field and in its commit body.

The coder saves the diff in CWD. Include each claim in the `/quality-gate` prompt for batch-end assessment per [metrics-review](../../metrics-review/SKILL.md).
