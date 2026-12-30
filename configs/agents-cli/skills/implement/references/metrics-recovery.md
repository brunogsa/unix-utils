# Tool failures and claimed exceptions

## When a coder returns an Ask

### 2. Asks

The coder reports each tooling problem as an `ask` record in its Ask field. It never asks the human.

Follow [measure-code-changes](../../../internal-skills/measure-code-changes/SKILL.md) for repair and deferral. The main session fixes tools in every mode unless the user explicitly requests `defer`.

Never re-dispatch the same task. The coder committed its change to HEAD before sending the `ask`.

Fix the tool without asking. Create a follow-up task to rerun `--per-unit --files <those files>` on the committed task's files. Include the fix in its Context.

For explicit `defer`, run `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`. Use the `ask` record's exact `tool` value because the map matches strings literally.

A deferred metric receives a pessimistic score without blocking commits. Do not re-dispatch anything on `defer`.

### 3. Claimed exceptions

A coder that claims an exception names the file, function, metric, saved split diff path, and split value under its report's Exceptions claimed field and in its commit body.

The coder saves the diff in CWD. Include each claim in the `/quality-gate` prompt for batch-end assessment per [metrics-review](../../metrics-review/SKILL.md).
