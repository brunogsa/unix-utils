# Merge the legs' files and verify the verdict

Read this in §4.1, once at least one leg produced a file: how to name the merged file, dispatch the merge agent, assemble, verify and settle the scout tasks.

## Merge and assemble

**No leg produced a file** → skip this step. Otherwise merge whatever exists, so shape and tags are uniform on every run.

Record the source paths and the merged path in CWD. Run `git branch --show-current` as its own call, swap each `/` in the name for `-` yourself, then run `date "+verdict_quality-gate_<branch-slug>_%Y-%m-%d_%H:%M.md"` with that slug written literally, or `verdict_quality-gate_no-git_<ts>.md` with no git. Sources are the `refactor`, `auto-review`, `test-sdd` and `scout` files, the judge file, and `<RUN_DIR>/detector-edits.md` when main wrote one.

Count findings fence-aware, since a finding may quote a `### 1.` line in a fence: ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /' <file> | wc -l``.
- Run it on each source, and on `<tooling>` for k (0 with none): the `tooling_metrics_*.md` beside the rendered verdict, numbered as it numbers its deferred, tooling-ask and exception entries.

Dispatch ONE `code-reviewer` (fresh context, foreground) with exactly those source paths (never a glob), k, N, `<RUN_DIR>/merged-findings.md`, and [`merge-review-verdicts.md`](merge-review-verdicts.md). It writes only that file, numbered from k+1.

When N is above 1, or §4 found a leg with no finished run, give the merge agent the extra rules in [`failed-runs-and-multi-run-merge.md`](failed-runs-and-multi-run-merge.md) "Merge rules for several runs".

Then assemble: `cat <RUN_DIR>/stamp.md <tooling> <RUN_DIR>/leg-failures.md <RUN_DIR>/merged-findings.md | ~/.claude/scripts/write-atomically.py <merged path>`, so the human reads only the stamp, tooling problems and failed runs above `## Findings`. Leave `leg-failures.md` out of the `cat` when no run failed.

Write `<RUN_DIR>/stamp.md` first, per [`reviewed-commit-and-stamp.md`](reviewed-commit-and-stamp.md) "Write the stamp file", and when the assemble write fails, follow its "A failed verdict write".

## Verify the merged file

Verify without reading the merged file into main:

- It exists and is non-empty, and `check-finding-bodies.py` and the [`merge-review-verdicts.md`](merge-review-verdicts.md) prose checkers exit 0 on `<RUN_DIR>/merged-findings.md` alone.
  - A prose hit first re-dispatches the merge agent once with that output.

- The merged count, fence-aware, equals k plus the sources' summed findings, plus one per leg with no finished run, minus those absorbed.

- Every heading carries exactly one of `auto-review|refactor|test-sdd|metrics|scout`, so this prints 0: ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /{if(gsub(/\[(auto-review|refactor|test-sdd|metrics|scout)\]/,"&")!=1)b++} END{print b+0}' <merged path>``.

**Pass** → move (never delete) the `refactor` and `auto-review` files into `<RUN_DIR>`, so `/address-verdicts` can't apply one finding from both the merged file and its source. Record the moved paths for §7.

Then settle the scout tasks as [`scout-leg.md`](scout-leg.md) "Settle the tasks" says: delete each in-goal one the merged file carries, complete each already fixed, keep the rest, and write `<RUN_DIR>/scout-outcomes.md`.

**Fail** → follow [`merge-check-failure.md`](merge-check-failure.md), which restores the sources and leaves the scout tasks pending.
