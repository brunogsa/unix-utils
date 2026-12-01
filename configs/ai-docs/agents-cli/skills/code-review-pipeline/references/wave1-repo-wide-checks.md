# Wave 1 - Supplied check evidence (local mode)

Wave 1 records available checker results for Wave 2 to consume alongside the diff.
The review owns judgment. Quality-gate or a standalone caller owns checker execution.

## Check receipts

- Read the supplied `Check run dir` receipts under `checks/*.json`. Match the resolved
  Git common directory, the reviewed commit and the scope and environment the caller declared.
  Read each receipt's `exit_code`, `problem` and full `log` path together.

- Write `$work_dir/check-evidence.md` with the receipt links and statuses for Wave 2.
  Keep red results visible. A missing receipt or unreadable log is unavailable evidence.
  If no run dir was supplied, record `not-available: no check receipts supplied`.

- Use the logged scope for each finding. A changed-file lint result applies only to those files.
  Use coverage output emitted by a supplied receipt's command without launching a coverage run.

- Wave 6 reports whether checker evidence was available. Standalone review proceeds without it.

## Measured quality metrics

The standalone `auto-review --metrics` caller prepares the local diff context from
[`wave1-context-prep.md`](wave1-context-prep.md#local-mode), then measures once.
The pipeline reads the prepared directory. Without supplied metrics, Wave 2 reports
the values as unmeasured.

After preparing the tool map, run the raw measuring script from the repo root.

```bash
base_rev=$(cat "$work_dir/base-rev.txt")
reviewed=$(cat "$work_dir/reviewed-commit.txt")
~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py \
  --diff "$base_rev...$reviewed" --session-id <session id> > "$work_dir/quality-metrics.json"
```

- Use the main session's ID to select its repository tool map. Omit the flag if unavailable.

- `--diff` measures only the code the diff changes, adds or removes, so an untouched over-limit function never appears.

- A function the diff removes is listed under `resolved` with its last score; no limit applies to removed code, so it is never a violation.

- Exit 0 is clean and exit 1 is a violation or an open ask, with valid JSON.

- Treat exit 2 or any other failure as unavailable. Preserve its output and exit status.

Wave 2's `code-design-clarity` lens reads this file and cites its values.

Wave 6 lists each `resolved` entry on its own line, `resolved: <function> (<path>), last <metric> <value>`, never as a finding or a violation.

### Tool map

Only the standalone `--metrics` caller builds the per-session tool map.

The main session follows section 1 of [`metrics-leg.md`](../../metrics-review/references/metrics-leg.md): it dispatches the read-only inspector only when `/tmp/quality-metrics_<session id>.json` has no entry for this repo and base ref.

Any ask or commit duty from a tooling problem belongs to the main session, as that file's section 2 and [`coder-metrics-check.md`](../../implement/references/coder-metrics-check.md) describe.
