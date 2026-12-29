# Respond to coder metric reports

## Asks

Coders report each tooling problem as an `ask` record in the Ask field. They never ask the human.

Follow [measure-code-changes](../../measure-code-changes/SKILL.md) for repair and deferral. The main session fixes tools in every mode unless the user explicitly requests `defer`.

Never re-dispatch the task. The coder already committed to HEAD before the `ask`.

Fix the tool without asking. Assign a follow-up to rerun `--per-unit --files <those files>` on the committed files. Include the fix in its Context.

For explicit `defer`, run `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`. Use the `ask` record's exact `tool` value because the map matches strings literally.

A deferred metric receives a pessimistic score without blocking commits. Do not re-dispatch anything on `defer`.

## Claimed exceptions

A coder that claims an exception names the file, function, metric, saved split diff path, and split value under its report's Exceptions claimed field and in its commit body.

The coder saves the diff in CWD. Include each claim in the `/quality-gate` prompt for batch-end assessment per [metrics-review](../../metrics-review/SKILL.md).
