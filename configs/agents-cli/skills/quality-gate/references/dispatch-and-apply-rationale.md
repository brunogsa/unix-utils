# Dispatch and apply rationale

`SKILL.md` defines the routing and assembly rules. Read this file only for questions about why a leg, the merge or the apply step works as it does.

## Why each leg never spawns a nested reviewer

Each review runs in its own worker with fresh context. Sending the same review to another agent would repeat the work.

A nested reviewer would use one of four available levels of agent nesting (main, leg, pipeline, lens) to repeat a review.

The coordinator releases discovery workers and requests independent confirmation from a fresh sibling. This frees a slot even on a full machine.

## Why applying belongs to `/address-verdicts`

Quality-gate gives `/address-verdicts` an exact selection and review history. The fixer verifies authorized repairs against that history.

Repeating that loop here would create two versions of lens routing, commit rules and annotation format. Readers could lose track of which version produced their report.

## Why `/address-verdicts` runs in this session, not a subagent

This skill sits in `/implement`'s main session for the same reason.

`/address-verdicts` runs in this session, never in a subagent, because only the main session shows permission prompts. The subagents that apply fixes for each lens already have fresh context.

Another subagent would use one of four nesting levels without making a decision.

## Why planned tests bypass fix selection

Plan approval justifies adding a confirmed omission when the caller authorizes that edit.

The unplanned-tests finding lists tests the branch already added. Only human review remains.

`[Done]` on it means the developer reviewed those tests, which only the human can do, so `/address-verdicts` never dispatches or annotates it.

`get-test-sdd-dispatch-list.py` matches the finding's exact title, so the test-sdd report format and that script must change together.

The script treats a heading without any `LENS_TAGS` tag as test-sdd. Add each new lens to both `LENS_TAGS` and the merge check in `merge-and-verify-verdict.md`.

## Why selection follows confirmation

An independent ruling establishes a defect. Triage ranks eligible repairs by risk and records why each was chosen or deferred. A second validity vote could reverse the evidence without explanation.

## Why corrections need focused checks

An edit can move a defect into a caller. Checking each open ID against the repair and its effects exposes that regression. Keeping [one history](../../dispatch-and-verify-agent/SKILL.md) across application and verification limits repeated attempts and keeps unresolved corrections visible at publication.

## Why standalone report-only adds missing planned tests

The approved plan authorizes these tests. PR review and colleague reviews only report them. All modes confirm findings independently.

## Why the metrics tooling problems go first

After the stamp, the merged file copies `tooling_metrics_*.md` verbatim. Readers can see which measurements are unavailable. Advisory gaps leave the decision unchanged. [Missing required results](../../../formats/review-report.md#local-check-results) block approval.

Only deferred metrics, requests to fix tooling and accepted exceptions get numbers `1` to `k` without severity tags. Renumbering them would break the links between exceptions and their split diffs.

The full report's raw records stay in `<RUN_DIR>`. The judge dismisses each record or writes a finding citing its `**Record**:` key, giving each problem one number.

Number other findings starting at `k+1` so `/address-verdicts` can identify each by one number.

## Why main assembles with `cat`

The merge agent writes only `<RUN_DIR>/merged-findings.md`. Main then runs `cat <tooling> <RUN_DIR>/merged-findings.md | write-atomically.py <merged path>`.

This preserves the script's tooling file byte for byte without relying on a model to reproduce it. An interrupted atomic write leaves no partial merged verdict in CWD.

The `compare-plan-and-tests` leg writes its verdict in `<RUN_DIR>` so the current directory contains only the merged verdict. A quality-gate run leaves no `review_test-sdd_*` file there.

## Why the merge count is checked as an equality

An upper bound can hide missing findings, so the main agent counts the inputs independently and checks the [merged count](merge-and-verify-verdict.md#verify-the-merged-file).

## Why the §3 legs have a 30-minute target and per-phase marks

For timing questions, read `phase-timing-rationale.md`.
## Why the scout leg runs beside the others

Running the Scout leg in parallel includes in-goal Scouts in the same merge and judge pass. Scouts found during application wait in the tasklist until the next run to avoid loops.
