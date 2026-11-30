---
name: quality-gate
description: "Run the quality sweep over a branch - refactor, auto-review, planned tests, scouts, metrics - in parallel, writing missing tests, optionally auto-solving the rest. Triggers: /quality-gate, 'run the quality gate', 'full review pass', batch-end."
cap-developer-minutes: 124
cap-developer-minutes-runs: 7
cap-harness-minutes: 2488
cap-harness-minutes-runs: 7
---

# Quality Gate

Run every review lens over one branch in parallel, then write the planned tests the plan is missing. By default, also apply what a judge rules Fix.

Seven legs, each a fresh-context reviewer; §4.1 merges them into one verdict in CWD, `verdict_quality-gate_<branch>_<ts>.md`:

| Leg | Lens | Entries in the merged file |
|---|---|---|
| `metrics` | measured size, complexity, coverage, dependency direction; judged splits and tests | first, tagged `[metrics]` |
| `refactor` | structure, duplication, dead code, naming | `[refactor]` |
| `auto-review` | correctness, edge cases, contract and spec conformance | `[auto-review]` |
| `test-sdd` | planned tests the plan declared but the repo lacks | `[test-sdd]` |
| `scout` | pending `[Scout]` tasks that belong to this branch, judged fresh | `[scout]` |
| `agents-md-compliance` | the diff against the repo's CLAUDE.md and AGENTS.md rules at the base commit | its own findings file |
| `verification-evidence` | checkers and the tier's real run, run by the leg itself | its own findings file |

The §3 legs target 30 minutes or less, never a reason to cut a gate short; judge, apply and total sit outside that.

Main records each phase with `scripts/quality-gate-clock.py mark <RUN_DIR> <phase> start|end`, using labels like `3-refactor`, `4.1-judge`, `6-apply-1`.

An `end` mark exits 2 and writes nothing unless the same label already has a `start` mark, so a mislabeled end fails at the mark rather than leaving its phase unclosed at `report` time.

The phases are each §3 leg with its own end, §4.1, §4.2, and §6 with each `/address-verdicts` dispatch. `<RUN_DIR>` is minted at the top of §3.

§7 is not a phase: its report stops the clock, so a §7 mark would read unclosed.

## Usage

```
/quality-gate [spec] [plan] [--tasks <ids>] [--base-ref <ref>] [--intent-dir <dir>] [--runs <n>] [--risk-tier-file <path>] [--auto] [--report-only]
```

- `spec` / `plan` - paths in either order, recognised by their `spec_`/`plan_` filename prefix. Omit either to discover it in CWD.

- `--tasks <ids>` - comma-list of plan task ids (`1,2,5`) for the `test-sdd` leg.
  - Omitted, §3 derives the ids from the plan's PR entry for the current branch.

- `--base-ref <ref>` - review from this ref instead of `origin/HEAD` (branch, tag, or SHA).

- `--intent-dir <dir>`, `--runs <n>` and `--risk-tier-file <path>` - their rules, and the rule for any flag this list does not name, are in [`references/run-count-and-flags.md`](references/run-count-and-flags.md) "Extra flags"; read it first.

- `--auto` - never prompt: §1 takes its default (auto-solve) unless `--report-only` answers it, and every other question takes its default or stops with an error naming it.
  - Auto-solve means a judge rules each `refactor`, `auto-review`, `metrics` and `scout` finding Fix or Skip, and every Fix applies.

- `--report-only` - skip the interview the other way; only `test-sdd` findings apply.
  - A skill caller that already asked its human passes it, so §1 never stalls a batch.

- `--auto-solve` is retired: stop before any work, change no file, dispatch no finding, and write no queue record, with the error `--auto-solve is retired; use --auto`.
  - A caller still passing the old name learns the new one at once, not as an unknown extra flag.

See [`references/more-examples.md`](references/more-examples.md) for example invocations when a flag case is unclear.

## Run count by tier

Read the tier from the risk-tier file (re-rate with `review-risk` only when `check` fails) and set the run count N of the legs that repeat (defect-hunting, `refactor`, verification evidence) to 1 at every tier unless the developer explicitly passes `--runs` (a cost cap; the multi-run support stays), per [`references/run-count-and-flags.md`](references/run-count-and-flags.md) "Risk tier" and its "Run count by tier" table; read it before §3.

## 1. Ask about auto-solve - first, before anything else

**The question covers the `refactor`, `auto-review`, `metrics` and `scout` lenses.**

**Skip this step entirely when either `--auto` or `--report-only` was passed.** The flag is the answer.

Otherwise ask the user once (the glossary's "ask me"), before resolving files or dispatching anything:

- **Auto-solve** (recommended default) - a fresh judge rules each finding Fix or Skip, every Fix applies.

- **Report only** - only `test-sdd` findings apply; the human decides the rest, by hand or by tagging headings `[AI!]` for `/address-verdicts`.

## 2. Resolve the spec and the plan

Follow [`references/resolve-spec-plan-base.md`](references/resolve-spec-plan-base.md): it globs CWD for the spec and plan, sets what zero or multiple matches do under each flag, and resolves `<BASE_REF>`.

## 3. Dispatch the legs in parallel

First mint the run directory: `RUN_DIR=$(mktemp -d <scratchpad>/quality-gate.XXXXXX)`. §4.1 reuses it.

`<SESSION_ID>` is the path segment just above `scratchpad` in the main session's scratchpad path.

Record the reviewed commit now, before any leg or fix can move HEAD: `REVIEWED=$(git rev-parse HEAD)`, the full SHA, per [`references/reviewed-commit-and-stamp.md`](references/reviewed-commit-and-stamp.md) "Record the reviewed commit".

Then follow [`references/re-review.md`](references/re-review.md) to find the previous stamp and choose a full review or a diff-only re-review before any leg starts.
- Why: a branch reviewed once needs only its new commits reviewed; a stamp outside its history needs a full review.

Then follow [`references/intent-sources.md`](references/intent-sources.md) to read every intent source the PR has and learn the plan rules the `auto-review` leg applies; a named ticket whose fetch fails stops the run before any leg starts.
- Why: a verdict written without the ticket judges the PR against an intent never read.

Then export the pending scouts: `~/unix-utils/configs/ai-docs/agents-cli/scripts/export-open-scouts.py <SESSION_ID> <RUN_DIR>/open-scouts.md`, which prints their count.

With no git, skip the export. Settle each outcome per [`scout-leg.md`](references/scout-leg.md) "Export outcomes".

Before starting each leg, retry or checker run, wait for a GO from `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-machine-headroom.py --wait` per [`references/leg-dispatch-details.md`](references/leg-dispatch-details.md) "Machine headroom"; read that file now for it and the three legs after the metrics leg.

Spawn each leg as its own agent, all in the **same turn**, all in the background.

- `agent(subAgent=code-reviewer, title=Refactor-lens review)` - invokes and executes the `refactor` skill with `<BASE_REF>` as its `--base-ref`.
  - Spawn it N times per "Run count by tier", each run its own agent, after the rating.

- `agent(subAgent=code-reviewer, title=Auto-review pipeline)` - invokes the `auto-review` skill with `<BASE_REF>`, the resolved spec/plan paths, the intent sources' text, and `<SESSION_ID>` pushed in.
  - Spawn it N times per "Run count by tier", each run its own agent.
  - Only the first run gathers Wave 1's repo-wide checks; later runs reuse its output files.
  - Start runs 2..N once run 1's Wave 1 work dir holds `diff`, `changed-files.txt`, `commentable-lines.txt`, `static-lint.txt`, `static-typecheck.txt` and `tests-unit.txt`; never wait for run 1 to finish.
    - [Why] On 2026-11-26, waiting out run 1's 54 minutes, 25 past its Wave 1, cost a High-tier gate 25 minutes.

- **Scope the test-sdd leg** (plan resolved, no `--tasks`) before dispatching it: [`references/leg-dispatch-details.md`](references/leg-dispatch-details.md) "Scope the test-sdd leg".

- `agent(subAgent=test-reviewer, title=Planned-test presence check)` - invokes and executes the `test-sdd` skill, with the plan path, `<BASE_REF>`, its `--tasks` ids, and `--out-dir <RUN_DIR>` pushed in; dispatch only when a plan resolved.

- `agent(subAgent=code-reviewer, title=Scout-lens review)` - follows [`references/scout-leg.md`](references/scout-leg.md), with `<RUN_DIR>`, `<BASE_REF>`, the spec and plan paths, and the export path pushed in.
  - Dispatch it only when the export printed a count above 0.

- Run the `metrics-review` skill ([`../metrics-review/SKILL.md`](../metrics-review/SKILL.md)) in this session, in parallel with the other legs, with `<RUN_DIR>`, `<BASE_REF>`, HEAD and `<SESSION_ID>` pushed in; dispatch whether or not a plan resolved.
  - Main runs it, since the inspector dispatch and tooling asks are main's; it dispatches the `code-reviewer` that follows [`metrics-lens.md`](../metrics-review/references/metrics-lens.md) in the background.

  - Never pass the `refactor` and `auto-review` legs a `--metrics` flag: this leg already measures, so a second measurement would duplicate it.

- Three more legs spawn in the same turn: change-coupling (a script run in this session), AGENTS.md compliance and verification-evidence.
  - Their commands, exit codes, evidence file and `[Pre-Existing]` rule: [`references/leg-dispatch-details.md`](references/leg-dispatch-details.md) "Change-coupling, compliance and evidence legs".

**Each leg performs its skill's reviewer role itself and never spawns a nested reviewer.** Carve-out: the auto-review leg's `code-review-pipeline` run may spawn its own lens agents (`agents/code-reviewer.md`).

Push the developer's concern text into every leg as its focus, per [`references/run-count-and-flags.md`](references/run-count-and-flags.md) "Concern text".

Tell each leg this, since its skill describes dispatching a reviewer. The rationale, the §2 multi-match rule and why main assembles in §4.1: [`references/dispatch-and-apply-rationale.md`](references/dispatch-and-apply-rationale.md).

What to tell each leg about writes, the report-only hook and the `/tmp` half: [`references/leg-dispatch-details.md`](references/leg-dispatch-details.md) "What to tell each leg about writes".

Run only commands whose flags exist on both BSD (macOS) and GNU (Linux); see [`references/leg-dispatch-details.md`](references/leg-dispatch-details.md) "Shell portability".

## 4. Collect the reports

When each leg returns, confirm its file exists and is non-empty: `refactor` and `auto-review` in CWD, `test-sdd`, `scout` (`scout-leg_<ts>.md` and `scout-classification.md`, each counting), `agents-md-compliance` (`agents-md-compliance_<ts>.md`), `verification-evidence` (`verification-evidence_<ts>.md`) and `metrics` in `<RUN_DIR>` (`verdict_{metrics,quality-gate_no-git}_*.md` plus `metrics-judge_*.md`).
- **A leg's file is missing or empty** → re-dispatch once; still missing → flag it in the summary and let the other legs stand.

- A leg run that fails counts as one failed run; re-dispatch it once, alone, and record a lost run in `<RUN_DIR>/leg-failures.md`.
  - The retry rules, the no-finished-run finding and the `found by <m> of <N> runs` count: [`references/failed-runs-and-multi-run-merge.md`](references/failed-runs-and-multi-run-merge.md) "A failed leg run".

- **Never report from a leg's return message** - it truncates.

### 4.1. Merge the legs' files into one verdict

With no leg file, skip this step; otherwise follow [`references/merge-and-verify-verdict.md`](references/merge-and-verify-verdict.md): merge, assemble, verify, then settle the scout tasks on Pass.

On Pass, [`references/item-lifecycle.md`](references/item-lifecycle.md) then drains the run's Scout, Side and Harness TaskList items into findings or `SKIPPED (<reason>)` lines; read it for the lock, offload and delete rules.

### 4.2. Judge each finding Fix or Skip - auto-solve only

Runs on auto-solve when §4.1 passed. Report-only and §4.1's fallback skip it.

Main copies the merged file to `<RUN_DIR>/pre-judge.md`, then dispatches ONE `agent(subAgent=code-reviewer, title=Fix-or-Skip judge)` in the foreground with [`references/fix-judge.md`](references/fix-judge.md) §1, and runs that file's §3 checks.

The judge rules `[scout]` findings like the other lenses', so an in-goal scout is judged and, under auto-solve, applied.

That file's §3 also says how main files each `**Scout task**:` line as a `[Scout]` tasklist entry.

On §4.1's fallback under auto-solve, apply `test-sdd` only and report `judge: not run (merge fell back)`.

## 5. Assemble the apply list

### 5.1. Every missing-planned-test finding goes in, without triage

Every finding `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-test-sdd-dispatch-list.py <merged file>` prints enters the apply list (the `test-sdd` file on §4.1's fallback), in both modes; §7 reports the unplanned-tests finding it omits.

A prose-target planned test still enters the list but is never written: [`references/fix-judge.md`](references/fix-judge.md) "Prose-target planned tests".

### 5.2. Fix-ruled findings go in on an auto-solve run

Auto-solve adds the numbers `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-fix-apply-list.py <merged>` prints, per [`references/fix-judge.md`](references/fix-judge.md) §2. The tooling entries above `## Findings` never enter; only the judge's `[metrics]` findings do.

Report-only adds nothing else.

Print the composed list, one line per finding, before applying.

## 6. Hand the apply list to `/address-verdicts`

**An empty apply list skips straight to §7.**

**Applying is not this skill's job** - `/address-verdicts` applies every `verdict_*.md`. Resolve the repo's test command, then invoke **in this session**:

```
/address-verdicts <every finding identifier §5 assembled, with their verdict file paths - the merged file's path for merged findings> --auto --test-cmd <cmd>
```

**Pass the whole list in one invocation**, never one call per lens.

- **The list is explicit** - each finding named as its report names it.

- **`--auto` is mandatory here**, report-only or auto-solve alike: the AI judge rules an ambiguous finding instead of it becoming `SKIPPED`.

- **Pass `--test-cmd`**, so it has nothing to infer.

- **A scout found while applying goes to the tasklist**, and the next gate run exports it; the scout leg never re-runs in this run.

### 6.1. One fix review over every applied commit

**Disabled since 2026-11-17: skip this step, and §7 reports `fix review: disabled`.** It is off while the user finds what slows a run. Delete this notice once the user reviews §7's timings and re-enables it.

Once re-enabled, follow [`references/fix-review.md`](references/fix-review.md) for when to skip, the dispatch, and the checks.

### 6.2. List the fix commits as unreviewed and refresh the description

Runs after §6, or after §4.2 when §6 had nothing to apply, and only with a recorded `<REVIEWED>`. The developer's own `--auto` is the confirmation for pushing the fix commits and writing the description, so neither prompts. Follow [`references/unreviewed-commits-and-refresh.md`](references/unreviewed-commits-and-refresh.md).

## 7. Close with a report

**Open with the timing report**: mark the last open phase's `end` first, then paste the output of `scripts/quality-gate-clock.py report <RUN_DIR> --repo <repo name> --branch <branch>` verbatim. A non-zero exit reports `timing: not measured`, never an empty table, because a missing measurement must never read as a fast run.

Point the user to `scripts/quality-gate-clock.py history` for cross-run timings.

Then read [`references/final-report.md`](references/final-report.md) and report every item it lists: the verdict file paths, metrics results, findings by outcome, judge and fix-review status, the scout leg, and what `/address-verdicts` skipped or failed.

## 8. Done marker

After every other step, including applying fixes and §7's report, print this as the last line of your main-session output, alone on its own line:

`<!-- claude-done: quality-gate[ scope=<base>..<head>] -->`

Its scope, the print-nothing-after rule and the skill-name rule: [`references/final-report.md`](references/final-report.md) "Done marker rules".

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it: the steps above win; regenerate it when the flow changes.
