# Merge the legs' files and verify the verdict

Use the stamp procedure alone for an empty re-review diff without a new finding. Otherwise follow the full procedure for leg files, failures or new intent findings.

## Merge and assemble

Confirm each leg's file per [`confirmation-pass.md`](confirmation-pass.md) before merging available sources.

Record the source paths in the current directory.

Use all source paths assigned at dispatch, including specialist, proof, Scout and metrics judge outputs. Include `<RUN_DIR>/detector-edits.md` if the main agent wrote it.

Include `<RUN_DIR>/intent-context.md` if present. Count each finding once and preserve its severity, `[auto-review]` and `[Intent]` tags.
This file can be the only source on a re-review without code legs. The prepared source record supplies its evidence, so skip code-site confirmation for it.

For an intent-only checkpoint, give the merge agent that checkpoint and the earlier complete code verdict selected by [Re-review](re-review.md).
Use the earlier file to deduplicate code findings and identify pending code posts. Use the latest file for the intent finding and its publication state.
Use prior findings for comparison only. Exclude them from the current source count.

Ignore headings inside code fences when counting findings. A finding may quote a `### 1.` line. Use ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /' <file> | wc -l``.
- Run it on each source. For k, count only `<tooling>`, the `tooling_metrics_*.md` file beside the rendered verdict. Count numbered deferrals, tooling requests and exceptions. Use 0 if absent.

### Write the stamp file

Follow the [merged report layout](../../../formats/review-report.md#merged-quality-gate-report) for the stamp, sections and final completion marker.

Choose the verdict path in the current directory. Run `git branch --show-current` separately and replace each `/` with `-`.

Run `date "+review_quality-gate_<branch-slug>_%Y-%m-%d_%H:%M.md"` with that slug written literally. Record the result as `<merged path>`.

Before dispatch, write the stamp with the [reviewed commit](../SKILL.md#record-the-reviewed-commit) from §3 so the merge agent can pin each Anchor to it.

Write `<RUN_DIR>/stamp.md` first, starting with `Reviewed commit: <REVIEWED>` followed by a blank line.
- The line sits above every finding, so each finding in the file was reviewed at that commit.

- Readers looking at a later head need to know which commit the finding concerns.

Below that line, add `Tier: <tier>` and `Runs: <N>` per [Risk tier](../SKILL.md#risk-tier). Read the commit only from `Reviewed commit:` and ignore other lines.

Use the PR description stamp recorded in [review scope](../SKILL.md#determine-review-scope).

For each commit `git log --format='%h %s' <description stamp>..<REVIEWED>` prints, add `Unreviewed before this run: <short SHA> <subject>` to `stamp.md`.
- A full review checks those commits again. An incremental review includes them in the new diff. They may include fix commits from a run that crashed.

- List nothing for a missing stamp. If the stamp is not an ancestor of `<REVIEWED>`, follow `re-review.md`. Never silently overwrite it.

When the PR title and description are available, add `Intent: <digest>` to `stamp.md`. Compute `shasum -a 256` over the title and the description's `## Context` section.

If the fetch failed, carry forward the prior complete verdict's `Intent:` line when present.
- The next run compares the digest to see whether the goal changed since this stamp.

Add `Intent context: <digest>` for an Important intent context finding. Compute the digest as described in [Re-review](re-review.md#2-nothing-to-review). Omit it when intent is available and sufficient.

Save the digest in the local verdict so the next run can deduplicate the finding.

Write `Review scope: intent only` when the run writes a verdict after skipping code legs on the same head or a diff containing only base merges.

The next run uses this verdict's stamp for the range and retains the latest earlier code verdict for finding history and pending posts.

### Dispatch the merge and assemble the verdict

Dispatch ONE `reviewer` (fresh context, foreground) with exactly those source paths, confirmed exclusion evidence, k, N, `<RUN_DIR>/merged-findings.md`, and [`merge-review-verdicts.md`](merge-review-verdicts.md). It writes only that file, numbered from k+1.

When N is above 1, or §4 found a leg with no finished run, give the merge agent the extra rules in [`failed-runs-and-multi-run-merge.md`](failed-runs-and-multi-run-merge.md) "Merge rules for several runs".

Assemble the verdict in `<RUN_DIR>` first with `cat <RUN_DIR>/stamp.md <tooling> <RUN_DIR>/leg-failures.md <RUN_DIR>/merged-findings.md | ~/unix-utils/configs/agents-cli/scripts/write-atomically.py <RUN_DIR>/assembled.md`.

Only the stamp, tooling problems and failed runs precede `## Findings`. Omit `leg-failures.md` from `cat` when no run failed.

Then write `<RUN_DIR>/assembled.md`'s content to `<merged path>` with the Write tool.
- `check-shell-file-writes.py` blocks Bash writes in the repository worktree, including CWD. It allows the Write tool.

### A failed verdict write

When that write fails, exit non-zero and print `<RUN_DIR>/merged-findings.md` to stdout.
- Returning the findings and a failure status preserves the review even when the current directory rejects the file.

## Verify the merged file

Run these checks without loading the merged file into the main agent's context.

- It exists and is non-empty, and the verdict body check and the [`merge-review-verdicts.md`](merge-review-verdicts.md) prose checkers exit 0 on `<RUN_DIR>/merged-findings.md` alone.
  - If a prose check fails, first send its output back to the merge agent once for correction.
  - The body check also fails a code finding whose **Anchor** line is malformed, or missing after 2026-12-25.

- Ignore fenced text. The merged count must equal k plus all source findings plus one per leg with no finished run, minus findings absorbed or excluded.

- Require one `auto-review|refactor|test-sdd|metrics|scout` tag per heading. This must print 0.

  ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /{if(gsub(/\[(auto-review|refactor|test-sdd|metrics|scout)\]/,"&")!=1)b++} END{print b+0}' <merged path>``.

**On Pass**, keep worker verdicts in their run directories. Give `/address-verdicts` the exact path to the merged file.

Then drop the unconfirmed findings. Write each leg's findings to `<RUN_DIR>/legs.json` as `{"legs": [[finding, ...], ...], "skipped": [...], "off_diff": [...]}`.

- Omit findings excluded in the merge from the aggregation input.

Run `python3 ~/unix-utils/configs/agents-cli/scripts/review-verdict/get-confirmed-findings.py <RUN_DIR>/legs.json --verdict <merged-path>` after confirming candidates. This aggregation step returns the kept and dropped data and writes the dropped section.

- Each finding carries `title`, `severity`, `confidence` and `sites` (`path`, `line`, `content`).

- Add `verdict: drop` when its confirmation dropped it, and `item` such as `#30` when it came from a TaskList item.

- Set `pre_existing: true` when the finding heading carries `[Pre-Existing]`.

- If there are too many Nits, drop pre-existing Nits first to leave room for defects the PR introduced.

- The script prints the kept and dropped findings as JSON and appends the `## Dropped` section to the verdict file.

- `get-fix-apply-list.py` leaves out any `## Findings` entry whose title a `## Dropped` bullet lists, so a dropped finding is never applied.

- If a dropped finding came from a TaskList item, end its Dropped line with `**Item**: #<id>`.

- On a rerun, pass the same `--verdict` file so Nits dropped earlier to meet the limit stay dropped. A missing file counts as no prior verdict.

Then append two sections after `## Dropped`, in this order, each as its own `##` heading. The `## Human attention` section also holds the Harness commit line from [`harness-fixes.md`](harness-fixes.md).

- `## Human attention` lists one flag per line, each naming a path from the diff. Flags are separate from findings, have no severity and do not count toward the Nit limit.
  - Flag as risky code any path whose change touches auth, payments, data deletion, migrations or secrets, such as a migration that drops a column.
  - Flag as pattern-setting code any path that adds a new module, public interface, dependency or convention, such as a new third-party dependency.

- `## What the checks miss` lists one line per check category that did not run or could not detect the change.
  - Examples include live-service behavior a payment call needs or a review leg that failed.
  - Write the single line `none` when every check ran.

Follow [Scout settlement](../../scout-review/SKILL.md). Queue in-goal items for deletion only after completing the required offload and verifying each exact outcome.
Complete each already-fixed item, keep the rest and write `<RUN_DIR>/scout-outcomes.md`.

**On Fail**, follow [`merge-check-failure.md`](merge-check-failure.md) to restore the sources and leave Scout tasks pending.
