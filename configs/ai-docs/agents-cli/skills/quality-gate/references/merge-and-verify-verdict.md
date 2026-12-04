# Merge the legs' files and verify the verdict

Read this in §4.1 after a leg produced a file or intent preparation produced a finding.

## Merge and assemble

**No leg file, new intent finding or failed leg to report** → skip this step. Otherwise confirm each leg's file first, per [`confirmation-pass.md`](confirmation-pass.md), then merge the available sources.

Record the source paths and the merged path in CWD. Run `git branch --show-current` as its own call and replace each `/` in the name with `-`.
Run `date "+verdict_quality-gate_<branch-slug>_%Y-%m-%d_%H:%M.md"` with that slug written literally.

Use the exact source paths declared at dispatch, including specialist, proof, Scout, and metrics judge outputs. Include `<RUN_DIR>/detector-edits.md` when main wrote one.

Include `<RUN_DIR>/intent-context.md` when intent preparation wrote it. Count each finding in it once and preserve its severity, `[auto-review]` and `[Intent]` tags. The file can be the only source on a no-code-leg re-review. Its evidence is the prepared source record, so code-site confirmation leaves it alone.

When the latest checkpoint is intent-only, pass it and the earlier complete code verdict selected by [Re-review](re-review.md) to the merge agent. Use the earlier file for code deduplication and still-pending code posts. Use the latest file for the intent finding and its publication state. Prior findings are comparison data and stay outside the count of current sources.

Count findings fence-aware, since a finding may quote a `### 1.` line in a fence: ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /' <file> | wc -l``.
- Run it on each source, and on `<tooling>` for k (0 with none): the `tooling_metrics_*.md` beside the rendered verdict, numbered as it numbers its deferred, tooling-ask and exception entries.

Dispatch ONE `reviewer` (fresh context, foreground) with exactly those source paths, confirmed exclusion evidence, k, N, `<RUN_DIR>/merged-findings.md`, and [`merge-review-verdicts.md`](merge-review-verdicts.md). It writes only that file, numbered from k+1.

When N is above 1, or §4 found a leg with no finished run, give the merge agent the extra rules in [`failed-runs-and-multi-run-merge.md`](failed-runs-and-multi-run-merge.md) "Merge rules for several runs".

Then assemble in `<RUN_DIR>` first: `cat <RUN_DIR>/stamp.md <tooling> <RUN_DIR>/leg-failures.md <RUN_DIR>/merged-findings.md | ~/unix-utils/configs/ai-docs/agents-cli/scripts/write-atomically.py <RUN_DIR>/assembled.md`, so the human reads only the stamp, tooling problems and failed runs above `## Findings`. Leave `leg-failures.md` out of the `cat` when no run failed.

Then write `<RUN_DIR>/assembled.md`'s content to `<merged path>` with the Write tool.
- Why: the merged path sits in CWD, and `check-shell-file-writes.sh` blocks every Bash write into a repo work tree, while a Write-tool write passes it.

Write `<RUN_DIR>/stamp.md` first, per [`reviewed-commit-and-stamp.md`](reviewed-commit-and-stamp.md) "Write the stamp file", and when the assemble write fails, follow its "A failed verdict write".

## Verify the merged file

Verify without reading the merged file into main:

- It exists and is non-empty, and the verdict body check and the [`merge-review-verdicts.md`](merge-review-verdicts.md) prose checkers exit 0 on `<RUN_DIR>/merged-findings.md` alone.
  - A prose hit first re-dispatches the merge agent once with that output.
  - The body check also fails a code finding whose **Anchor** line is malformed, or missing after 2026-12-25.

  - Write the stamp before dispatching the merge, since the merge agent pins each Anchor to its `Reviewed commit`.

- The merged count, fence-aware, equals k plus the sources' summed findings, plus one per leg with no finished run, minus findings absorbed or excluded.

- Every heading carries exactly one of `auto-review|refactor|test-sdd|metrics|scout`, so this prints 0: ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /{if(gsub(/\[(auto-review|refactor|test-sdd|metrics|scout)\]/,"&")!=1)b++} END{print b+0}' <merged path>``.

**Pass** → keep worker verdicts in their run directories. Hand `/address-verdicts` the merged file with its exact path.

Then drop the unconfirmed findings. Write each leg's findings to `<RUN_DIR>/legs.json` as `{"legs": [[finding, ...], ...], "skipped": [...], "off_diff": [...]}`.

- Omit findings excluded in the merge from the aggregation input.

Run `python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/get-confirmed-findings.py <RUN_DIR>/legs.json --verdict <merged-path>` after confirming candidates. This aggregation step returns the kept and dropped data and writes the dropped section.

- Each finding carries `title`, `severity`, `confidence` and `sites` (`path`, `line`, `content`).

- Add `verdict: drop` when its confirmation dropped it, and `item` such as `#30` when it came from a TaskList item.

- Set `pre_existing: true` when the finding heading carries `[Pre-Existing]`.

- If the Nit cap binds, drop pre-existing Nits first so defects introduced by the PR get the available slots.

- The script prints the kept and dropped findings as JSON and appends the `## Dropped` section to the verdict file.

- `get-fix-apply-list.py` leaves out any `## Findings` entry whose title a `## Dropped` bullet lists, so a dropped finding is never applied.

- A dropped item-derived finding's line ends with its `**Item**: #<id>` line.

- A re-run passes the same `--verdict` file, so a Nit the nit cap dropped earlier stays dropped. A missing verdict file counts as no prior verdict.

Then append two sections after `## Dropped`, in this order, each as its own `##` heading. The `## Human attention` section also holds the Harness commit line from [`harness-fixes.md`](harness-fixes.md).

- `## Human attention`: one line per flag, each naming a path from the diff, and no flag is a finding, carries a severity or takes a nit-cap slot.
  - Flag as risky code any path whose change touches auth, payments, data deletion, migrations or secrets, such as a migration that drops a column.
  - Flag as pattern-setting code any path that adds a new module, public interface, dependency or convention, such as a new third-party dependency.

- `## What the checks miss`: one line per check category that did not run or could not see the change.
  - Example categories: live-service behavior a payment call needs, or a leg that failed.
  - Write the single line `none` when every check ran.

Then settle the scout tasks as [Scout settlement](../../scout-review/SKILL.md) says: queue in-goal items for the item lifecycle to delete only after required offload and exact outcome verification, complete each already fixed, keep the rest, and write `<RUN_DIR>/scout-outcomes.md`.

**Fail** → follow [`merge-check-failure.md`](merge-check-failure.md), which restores the sources and leaves the scout tasks pending.
