# Dispatch and apply rationale

`SKILL.md` defines the routing and assembly rules. Read this file only for questions about why a leg, the merge or the apply step works as it does.

## Why each leg never spawns a nested reviewer

Each review leg runs its skill in its assigned fresh worker. A separate dispatch layer would repeat the work.

A nested reviewer would use one of four available levels of agent nesting (main, leg, pipeline, lens) to repeat a review.

The skills tell each leg to dispatch a reviewer. `SKILL.md` requires an explicit override in every leg's prompt to prevent that second dispatch.

## Why applying belongs to `/address-verdicts`

`/address-verdicts` applies fixes to every `verdict_*.md` on disk, regardless of author. Quality-gate selects findings for it to fix.

Repeating that loop here would create two versions of lens routing, commit rules and annotation format. Readers could lose track of which version produced their report.

## Why `/address-verdicts` runs in this session, not a subagent

This skill sits in `/implement`'s main session for the same reason.

`/address-verdicts` runs in this session, never in a subagent, because a permission prompt only renders in the main session. Its per-lens apply agents are already fresh-context subagents.

Another subagent would use one of four nesting levels without making a decision.

## Why every missing-planned-test finding applies without triage

Each names a test the plan declared and the repo lacks, so the human's plan approval already answered whether it is worth doing.

The unplanned-tests finding lists tests the branch already added. Only human review remains.

`[Done]` on it means the developer reviewed those tests, which only the human can do, so `/address-verdicts` never dispatches or annotates it.

`get-test-sdd-dispatch-list.py` keys on the finding's exact title, so the test-sdd report schema and that script must change together.

The script reads a heading with none of its `LENS_TAGS` tags as test-sdd, so a new lens goes in `LENS_TAGS` and in the merge check in `merge-and-verify-verdict.md` together.

## Why a fresh judge, not self-triage

Main assembled the merged file, which can bias its judgment. A fresh opus reviewer uses the standards to evaluate only the findings and code. Each Skip quotes the rule for human verification.

## Why the fix review never applies

An apply step after the review would need its own review, so the run would loop. Reporting only bounds the run at one review.

## Why report-only applies missing planned tests

A missing planned test is already approved by the plan, so it needs no judge. Every other finding needs the judge, and report-only runs none.

## Why the metrics tooling problems go first

The merged file starts with a verbatim copy of `tooling_metrics_*.md`. Readers see unmeasured metrics first, and those metrics never block the PR.

Only deferred metrics, tooling asks and accepted exceptions get numbers `1` to `k` without severity tags. Renumbering them would break the links between exceptions and their split diffs.

The full render's raw records stay in `<RUN_DIR>` as judge input. The judge dismisses each record or writes a finding citing its `**Record**:` key, giving each problem one number.

Number other findings starting at `k+1` so `/address-verdicts` can identify each by one number.

## Why main assembles with `cat`

The merge agent writes only `<RUN_DIR>/merged-findings.md`. Main then runs `cat <tooling> <RUN_DIR>/merged-findings.md | write-atomically.py <merged path>`.

This preserves the script's tooling file byte for byte without relying on a model to reproduce it. An interrupted atomic write leaves no partial merged verdict in CWD.

The `compare-plan-and-tests` leg's verdict lands in `<RUN_DIR>` for the same reason: a quality-gate run leaves no `verdict_test-sdd_*` file in CWD, only the one merged verdict.

## Why the merge count is checked as an equality

An upper bound can hide missing findings, so main counts the inputs independently and checks the [merged count](merge-and-verify-verdict.md#verify-the-merged-file).

## Why the §3 legs have a 30-minute target and per-phase marks

For timing questions, read `phase-timing-rationale.md`.
## Why the scout leg runs beside the others

Running the Scout leg in parallel includes in-goal Scouts in the same merge and judge pass. Scouts found during application wait in the tasklist until the next run to avoid loops.
