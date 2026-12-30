# Merge the legs' files and verify the verdict

Use only the stamp for empty comparisons without new findings or unfinished reviews. Otherwise merge all results.

## Merge and assemble

Finish [confirmation](confirmation-pass.md) before deduplication. Reconcile the source inventory with every run, retry, empty result, failure and supplemental finding. Track IDs through exclusions, merge and renumbering. Keep counts and source paths in CWD.

Include every dispatched path (specialists, proof, Scout, metrics judge) and any `<RUN_DIR>/detector-edits.md`.

Include existing `<RUN_DIR>/intent-context.md` once. Confirm against preparation evidence even without code legs. Keep severity, `[auto-review]` and `[Intent]`.

For intent-only checkpoints supply both [prior verdicts](re-review.md) for comparison outside current counts.

Use earlier code for deduplication and pending posts, latest intent for finding and publication status.

Count each source outside fences to avoid quoted `### 1.` headings. Use ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /' <file> | wc -l``.

For k count only numbered deferrals, tooling requests and exceptions in `<tooling>`, the rendered verdict's sibling `tooling_metrics_*.md` or 0 if absent.

### Write the stamp file

Follow [report layout](../../../formats/review-report.md#merged-quality-gate-report) through completion.

Run `git branch --show-current` separately. Replace slashes with hyphens. Substitute literally into `date "+review_quality-gate_<branch-slug>_%Y-%m-%d_%H:%M.md"` for CWD `<merged path>`.

Before dispatch pin Anchors to [§3](../SKILL.md#record-the-reviewed-commit) by starting `<RUN_DIR>/stamp.md` with `Reviewed commit: <REVIEWED>`, blank line, then [tier](../SKILL.md#risk-tier) `Tier: <tier>` and `Runs: <N>`.

Read SHA exclusively from `Reviewed commit:` even after repairs.

With a [PR description stamp](../SKILL.md#determine-review-scope) require ancestry per [re-review](re-review.md) before updating.

Append `Unreviewed before this run: <short SHA> <subject>` per `git log --format='%h %s' <description stamp>..<REVIEWED>` commit.

Include these possible interrupted repairs in full and incremental reviews. Without stamp list nothing.

For future comparison add `Intent: <digest>` using `shasum -a 256` over PR title and description's `## Context` when available. On fetch failure reuse prior complete verdict's available `Intent:`.

Only for Important intent findings add [deduplication digest](re-review.md#2-nothing-to-review) `Intent context: <digest>` to stamp and local verdict.

Stamp `Review scope: intent only` for verdicts skipping code legs on unchanged heads or base merges alone. Preserve earlier code history and pending posts for next review.

### Dispatch the merge and assemble the verdict

After confirmation, assign one fresh foreground `reviewer` only assembly. Supply exact source paths, confirmed exclusions, k, N, `<RUN_DIR>/merged-findings.md` and [merge rules](merge-review-verdicts.md). It writes only that file, numbered from k+1.

For [local check results](../../../formats/review-report.md#local-check-results), pass the rendered report path returned by metrics-review, the expected checks and their recorded outcomes. Use these inputs as evidence only. Keep them out of the finding count.

For N > 1 or legs without finished runs supply [multi-run rules](failed-runs-and-multi-run-merge.md).

Assemble the verdict in `<RUN_DIR>` first with `cat <RUN_DIR>/stamp.md <tooling> <RUN_DIR>/leg-failures.md <RUN_DIR>/merged-findings.md | ~/unix-utils/configs/agents-cli/scripts/write-atomically.py <RUN_DIR>/assembled.md`.

Start `merged-findings.md` with the check table immediately before `## Findings`. It follows the stamp, tooling problems and failed runs in the assembled report. Omit `leg-failures.md` without failures.

Copy `<RUN_DIR>/assembled.md` into `<merged path>` with Write because `check-shell-file-writes.py` blocks shell writes.

### A failed verdict write

When that write fails, exit non-zero and print `<RUN_DIR>/merged-findings.md` to stdout.

## Verify the merged file

Keep merged text outside coordinator context.

- It exists and is non-empty, and the verdict body check and the [`merge-review-verdicts.md`](merge-review-verdicts.md) prose checkers exit 0 on `<RUN_DIR>/merged-findings.md` alone.
  - If a prose check fails, first send its output back to the merge agent once for correction.
  - The body check also fails a code finding whose **Anchor** line is malformed, or missing after 2026-12-25.

- Ignore fenced text. The merged count must equal k plus all source findings plus one per leg with no finished run, minus findings absorbed or excluded.

- Require one `auto-review|refactor|test-sdd|metrics|scout` tag per heading. This must print 0.

  ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /{if(gsub(/\[(auto-review|refactor|test-sdd|metrics|scout)\]/,"&")!=1)b++} END{print b+0}' <merged path>``.

**On Pass**, retain sources. Save [current approvals and checks](../../dispatch-and-verify-agent/SKILL.md) against cumulative rulings. Apply [reviewer standards](../../reviewer-standards/SKILL.md) to the reconciled results before deciding approval.

Record exclusions by ID. Write each leg to `<RUN_DIR>/legs.json` as `{"legs": [[finding, ...], ...], "skipped": [...], "off_diff": [...]}`.

- Exclude merged omissions from aggregation. Keep raw evidence masked. Check every selected ID against its ruling, including dropped and fallback headings.

Run `python3 ~/unix-utils/configs/agents-cli/scripts/review-verdict/get-confirmed-findings.py <RUN_DIR>/legs.json --verdict <merged-path>` after confirmation. Preserve mandatory findings beyond presentation limits. Enforce rulings on fallback.

- Each finding carries `title`, `severity`, `confidence` and `sites` (`path`, `line`, `content`).

- Use `verdict: drop` for rejections and `item` such as `#30` for TaskList sources. Link duplicates to retained IDs. Keep valid suggestions visible within report limits.

- Set `pre_existing: true` when the finding heading carries `[Pre-Existing]`.

- If there are too many Nits, drop pre-existing Nits first to leave room for defects the PR introduced.

- It prints retained and dropped JSON and appends `## Dropped`.

- `get-fix-apply-list.py` skips `## Findings` titles listed in `## Dropped` bullets.

- If a dropped finding came from a TaskList item, end its Dropped line with `**Item**: #<id>`.

- Reuse `--verdict` to preserve earlier Nit drops. Missing means no prior verdict.

Then append two sections after `## Dropped`, in this order, each as its own `##` heading. The `## Human attention` section also holds the Harness commit line from [`harness-fixes.md`](harness-fixes.md).

- `## Human attention` lists one flag per line, each naming a path from the diff. Flags are separate from findings, have no severity and do not count toward the Nit limit.
  - Flag as risky code any path whose change touches auth, payments, data deletion, migrations or secrets, such as a migration that drops a column.
  - Flag as pattern-setting code any path that adds a new module, public interface, dependency or convention, such as a new third-party dependency.

- `## What the checks miss` lists one line per check category that did not run or could not detect the change.
  - Examples include live-service behavior a payment call needs or a review leg that failed.
  - Write the single line `none` when every check ran.

Follow [Scout settlement](../../scout-review/SKILL.md) and [item handling](item-lifecycle.md). Keep inherited, uncertain and off-goal items pending. Queue only eligible in-goal items for deletion after required offload and exact outcome checks.

Complete eligible already-fixed items, keep the rest and write `<RUN_DIR>/scout-outcomes.md`.

**On Fail**, follow [`merge-check-failure.md`](merge-check-failure.md) to restore the sources and leave Scout tasks pending.
