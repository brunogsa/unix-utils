---
name: quality-gate
description: "Run the quality sweep over a branch - refactor, auto-review, planned tests, scouts, metrics - in parallel, writing missing tests, optionally auto-solving the rest. Triggers: /quality-gate, 'run the quality gate', 'full review pass', batch-end."
---

# Quality Gate

Run every review lens this setup has over one branch, in parallel, then write the planned tests the plan is missing. By default, also apply what a judge rules Fix.

Seven legs, each a fresh-context reviewer; §4.1 merges them into one verdict in CWD, `verdict_quality-gate_<branch>_<ts>.md`:

| Leg | Lens | Entries in the merged file |
|---|---|---|
| `metrics` | measured size, complexity, coverage, dependency direction; judged splits and tests | first, tagged `[metrics]` |
| `refactor` | structure, duplication, dead code, naming | `[refactor]` |
| `auto-review` | correctness, edge cases, contract and spec conformance | `[auto-review]` |
| `test-sdd` | planned tests the plan declared but the repo lacks | `[test-sdd]` |
| `scout` | pending `[Scout]` tasks that belong to this branch, judged fresh | `[scout]` |
| `claude-md-compliance` | the diff against the repo's CLAUDE.md and AGENTS.md rules at the base commit | its own findings file |
| `verification-evidence` | checkers and the tier's real run, run by the leg itself | its own findings file |

The §3 legs target 30 minutes or less, never a reason to cut a gate short; judge, apply and total sit outside.

Main records each phase with `scripts/quality-gate-clock.py mark <RUN_DIR> <phase> start|end`, using labels like `3-refactor`, `4.1-judge`, `6-apply-1`.

The phases are each §3 leg with its own end, §4.1, §4.2, and §6 with each `/address-verdicts` dispatch. `<RUN_DIR>` is minted at the top of §3.

§7 is not a phase: its report stops the clock, so a §7 mark would read unclosed.

The marks outlive the session, so the user can see where time goes across runs.

## Usage

```
/quality-gate [spec] [plan] [--tasks <ids>] [--base-ref <ref>] [--issue <ref>] [--runs <n>] [--auto-solve | --report-only]
```

- `spec` / `plan` - paths in either order, recognised by their `spec_`/`plan_` filename prefix. Omit either to discover it in CWD.

- `--tasks <ids>` - comma-list of plan task ids (`1,2,5`) for the `test-sdd` leg.
  - Omitted, §3 derives the ids from the plan's PR entry for the current branch.

- `--base-ref <ref>` - review from this ref instead of `origin/HEAD` (branch, tag, or SHA).

- `--issue <ref>` - a Jira or Linear URL or key, forwarded to every `auto-review` leg run as the pipeline's `Issue ref` input, replacing the automatic extraction of issue references.
  - Why: a caller whose PR text lacks the issue link, such as `/pr-review --issue`, points the review at the right issue.

- `--runs <n>` - how many times the defect-hunting legs run, instead of the tier default in "Run count by tier".
  - `<n>` is an integer from 1 to 3, never clamped.
    - Anything else (`-1`, `0`, `4`, `2.5`, `two`) exits non-zero with an error naming the allowed range 1-3.

    - It does so before any leg starts.

  - The developer's own command may go below the tier default.

  - An unattended caller's value below the tier default is rejected once the rating sets the default, before any defect-hunting run starts.
    - The legs already running stop, with no retry and no leg-failure finding.

    - The run exits non-zero with a verdict naming the passed count and the tier default.

- Any flag this list does not name exits non-zero with an error before any leg starts.
  - A flag the skill does not know is never dropped silently, since the developer would believe it took effect.

- `--auto-solve` - skip the interview; a judge rules each `refactor`, `auto-review`, `metrics` and `scout` finding Fix or Skip, and every Fix applies.

- `--report-only` - skip the interview the other way; only `test-sdd` findings apply.
  - A skill caller that already asked its human passes one flag, so §1 never stalls a batch.

  - Both flags at once is a contradiction - stop and say so.

See [`references/more-examples.md`](references/more-examples.md) for example invocations, only when the flags above leave a case unclear.

The branch's risk tier comes from the `review-risk` skill, the one tier source. Rate with it over the whole branch diff and any concern text the developer passed, and add the line `Tier: <Low|Medium|High>` to `stamp.md`, the rating `review-risk` returned for `<REVIEWED>`, and write it in the §6.2 description refresh too. Never invent a tier here.

## Run count by tier

The defect-hunting legs are the eight lens legs (correctness and security among them) plus bug hunt, all run by the `auto-review` leg. They run N times, and every other leg runs once per review.

The `--runs` flag sets N; without it the tier sets N and the depth below:

| Tier | N | Evidence the review requires | Files `code-review-guide` lists |
|---|---|---|---|
| Low | 1 | CI's badges count for the checkers CI runs; any other checker is pasted verbatim | none |
| Medium | 2 | one real run of the changed path, pasted verbatim | at most 2 |
| High | 3 | a prod-like E2E run of every scenario, external services mocked | at most 4 |

- The defect-hunting legs and the verification-evidence leg wait for the rating, since it sets N and the evidence depth. The other legs that run once start without waiting.

- Each run is its own fresh invocation of the pipeline. The run count never reaches `code-review-pipeline`.

- A branch with no PR still gets the verdict: it holds the findings and no read list, and that is not a failure and raises no finding.
  - The read list belongs to `code-review-guide`, which needs a PR number.

## 1. Ask about auto-solve - first, before anything else

**The question covers the `refactor`, `auto-review`, `metrics` and `scout` lenses.**

**Skip this step entirely when either `--auto-solve` or `--report-only` was passed.** The flag is the answer.

Otherwise ask one `AskUserQuestion`, before resolving files or dispatching anything:

- **Auto-solve** (recommended default) - a fresh judge rules each finding Fix or Skip, every Fix applies.

- **Report only** - only `test-sdd` findings apply; the human decides the rest, by hand or by tagging headings `[AI!]` for `/address-verdicts`.

## 2. Resolve the spec and the plan

Use any path given in the arguments as-is. For each of `spec` and `plan` not given, glob CWD, top-level only:

```bash
ls -1 spec_*.md plan_*.md 2>/dev/null
```

- **Exactly one spec and one plan** → use both; print the resolved paths, no prompt.
- **Zero of a kind** → proceed without it, and say so.
  - No spec: the `auto-review` leg runs without spec-conformance context.
  - No plan: the `test-sdd` leg does not run at all.

- **More than one of a kind** → prompt with a numbered list and let the user pick; never guess.

- **Under `--auto-solve` or `--report-only`, never prompt on a multi-match** → proceed without that kind, as a zero match resolves.

Also resolve `<BASE_REF>`:

```bash
~/.claude/scripts/resolve-base-ref.sh
```

If detection fails, ask which branch to diff against; under either flag, stop and print what failed, since a missing base has no safe default.

**No git repo encloses CWD** → skip this resolution and never stop: see [`metrics-leg.md`](../metrics-review/references/metrics-leg.md) §3.

## 3. Dispatch the legs in parallel

First mint the run directory: `RUN_DIR=$(mktemp -d <scratchpad>/quality-gate.XXXXXX)`. §4.1 reuses it.

`<SESSION_ID>` is the path segment just above `scratchpad` in the main session's scratchpad path.

Record the reviewed commit now, before any leg or fix can move HEAD: `REVIEWED=$(git rev-parse HEAD)`, the full SHA. §4.1 stamps it and §6.2 reads it.
- Why: every fix commit §6 lands moves HEAD, so a SHA read later would stamp a commit the legs never saw.

- With no git, there is no commit to record: skip the stamp and §6.2.

Then follow [`references/re-review.md`](references/re-review.md) to find the previous stamp and choose a full review or a diff-only re-review before any leg starts.
- Why: a branch reviewed once needs only its new commits reviewed, and a stamp outside the branch's history needs a full review instead.

Then follow [`references/intent-sources.md`](references/intent-sources.md) to read every intent source the PR has and learn the plan rules the `auto-review` leg applies; a named ticket whose fetch fails stops the run before any leg starts.
- Why: a verdict written without the ticket would judge the PR against an intent the run never read.

Then export the pending scouts: `~/.claude/scripts/export-open-scouts.py <SESSION_ID> <RUN_DIR>/open-scouts.md`. It prints the count of pending `[Scout]` tasks.

With no git, skip the export. Settle each outcome per [`scout-leg.md`](references/scout-leg.md) "Export outcomes".

Before starting each leg, retry or checker run, run `~/.claude/scripts/check-machine-headroom.sh`.

- Start nothing while it does not exit 0 (GO); wait 60 seconds and re-run it, up to 30 minutes, then start the held leg or run.
  - Still not GO after 30 minutes: count the held leg or run as one failed run, so §4 records it.

  - Why: this runs on the developer's daily-driver machine, and a leg started on a saturated one stalls their work and the run alike.

- A GO covers every leg spawned in the same turn.

Spawn each leg as its own agent, all in the **same turn**, all in the background.

- `agent(subAgent=code-reviewer, title=Refactor-lens review)` - invokes and executes the `refactor` skill with `<BASE_REF>` as its `--base-ref`.

- `agent(subAgent=code-reviewer, title=Auto-review pipeline)` - invokes the `auto-review` skill with `<BASE_REF>`, the resolved spec/plan paths, the `--issue` ref when given, the intent sources' text, and `<SESSION_ID>` pushed in.
  - Spawn it N times per "Run count by tier", once the rating has set N, each run its own agent.
  - Only the first run gathers Wave 1's repo-wide checks; later runs reuse its output files, the way `Metrics: off` already skips a second metrics run.

- **Scope the test-sdd leg** (plan resolved, no `--tasks`): main runs `git branch --show-current` as its own call, then `~/.claude/scripts/get-plan-tasks-for-branch.py <plan> <branch>` with the branch name written literally.
  - **Non-empty output** → pass it as the leg's `--tasks`.
  - **Empty output, exit 0** → no `--tasks`; §7 reads `test-sdd: every plan task (no PR entry names <branch>)`.
  - **Non-zero exit** → dispatch no test-sdd leg; §7 reads `test-sdd leg: FAIL (task scoping exited <rc>: <its stderr>)`, a failing outcome, never a clean one.

- `agent(subAgent=test-reviewer, title=Planned-test presence check)` - invokes and executes the `test-sdd` skill, with the plan path, `<BASE_REF>`, its `--tasks` ids, and `--out-dir <RUN_DIR>` pushed in; dispatch only when a plan resolved.

- `agent(subAgent=code-reviewer, title=Scout-lens review)` - follows [`references/scout-leg.md`](references/scout-leg.md), with `<RUN_DIR>`, `<BASE_REF>`, the spec and plan paths, and the export path pushed in.
  - Dispatch it only when the export printed a count above 0.

- Run the `metrics-review` skill ([`../metrics-review/SKILL.md`](../metrics-review/SKILL.md)) in this session, in parallel with the other legs, with `<RUN_DIR>`, `<BASE_REF>`, HEAD and `<SESSION_ID>` pushed in; dispatch whether or not a plan resolved.
  - Main runs it, since the inspector dispatch and tooling asks are main's; the skill dispatches the `code-reviewer` that follows [`metrics-lens.md`](../metrics-review/references/metrics-lens.md) in the background.

  - Never pass the `refactor` and `auto-review` legs a `--metrics` flag: this leg already measures, so a second measurement would duplicate it.

- Run `../code-review-pipeline/scripts/find-change-coupling.py --repo . --base <BASE_REF>` in this session, in parallel with the other legs; it is the change-coupling leg and needs no agent.
  - Each `change-coupling:` line names a file that usually changes with a changed file but is missing here.

  - Its findings are report-only, since a coupling signal is not a code fix.

  - Exit 3 means the repo has no usable git history. Report it as `change-coupling leg: no usable git history`, never as a clean pass.

  - Exit 2, or any exit other than 0 and 3, is a failed leg: report `change-coupling leg: FAIL (<stderr>)`, never as a clean pass.

- `agent(subAgent=code-reviewer, title=CLAUDE.md compliance check)` - follows [`claude-md-compliance-leg.md`](../code-review-pipeline/references/claude-md-compliance-leg.md), with `<RUN_DIR>` and `<BASE_REF>` pushed in.
  - Its findings are judged and applied like the other legs' findings, except `[Pre-Existing]` ones.

  - A `[Pre-Existing]` finding never enters the apply list.

- `agent(subAgent=code-reviewer, title=Verification-evidence check)` - follows [`verification-evidence-leg.md`](../code-review-pipeline/references/verification-evidence-leg.md), with `<RUN_DIR>`, `<BASE_REF>`, the branch name and the risk tier pushed in.
  - Its findings are report-only, since a missing run or a red checker is not a code fix.

  - A `[Pre-Existing]` finding never enters the apply list.

  - The leg writes its evidence section to `<RUN_DIR>/evidence-section_<ts>.md`, because the `code-reviewer` agent cannot write the CWD.
    - Main then writes that section into the CWD `evidence_<branch-slug>.md`, where `<branch-slug>` is the branch name with each `/` turned into `-`.

    - Main writes only the leg's own section, naming the commit the leg ran at, replacing it on each run and keeping every other section, such as manual scenarios.

    - A run with `--report-only` that a `/pr-review` caller started writes no evidence file: the evidence stays in the verdict.

**Each leg performs its skill's reviewer role itself and never spawns a nested reviewer.** Carve-out: the auto-review leg's `code-review-pipeline` run may spawn its own lens agents (`agents/code-reviewer.md`).

Tell each leg this, since its skill describes dispatching a reviewer. The rationale for this, the multi-match rule in §2 and why main assembles in §4.1 is in [`references/dispatch-and-apply-rationale.md`](references/dispatch-and-apply-rationale.md).

The `check-reviewer-writes.sh` hook backs report-only; its terms are in [`code-reviewer-tail-pair.md`](../code-review-pipeline/references/code-reviewer-tail-pair.md).

Tell each leg the `/tmp` half too: a leg that believes only `verdict_*` is writable skips the `$work_dir` persistence its compaction-resume needs.

Run only shell commands whose flags exist in both the BSD (macOS) and GNU (Linux) versions, and none that only one OS ships.
- Why: the run must finish and write its verdict on both, and a GNU-only flag such as `date -d` or `readlink -f` fails on macOS.

## 4. Collect the reports

When each leg returns, confirm its file exists and is non-empty: `refactor` and `auto-review` in CWD, `test-sdd`, `scout` (`scout-leg_<ts>.md` and `scout-classification.md`, each counting), `claude-md-compliance` (`claude-md-compliance_<ts>.md`), `verification-evidence` (`verification-evidence_<ts>.md`) and `metrics` in `<RUN_DIR>` (`verdict_{metrics,quality-gate_no-git}_*.md` plus `metrics-judge_*.md`).
- **A leg's file is missing or empty** → re-dispatch once; still missing → flag it in the summary and let the other legs stand.

- A leg run that fails counts as one failed run: an error, a usage or API rate limit, the subagent turn cap, or no output for 30 minutes (never returned).
  - Re-dispatch that run once, alone: no other leg and no other run reruns.
    - Why: a rerun of the legs that finished spends time and tokens for findings already held.

  - When the retry finishes, its file joins the leg's other runs, and §4.1 merges all N.

- A defect-hunting leg whose retry fails too merges its finished runs, and `found by <m> of <N> runs` counts only those.
  - Write the failed leg, its run number and why it failed into `<RUN_DIR>/leg-failures.md`, one line each.
    - Why: the human must see which run was lost, since its findings are missing from the count.

  - Every other defect-hunting leg still merges over all N runs.

- A leg with no finished run, its retry included, is an Important finding in the verdict naming the leg and saying its checks were not reviewed.
  - This is also the case at N=1 for a defect-hunting leg whose one run and retry both fail.
    - Why: the leg's checks never ran, and a verdict without that finding would read as if they passed.

  - Every other leg's findings still count, and the review does not fail while any leg finished.

- **Never report from a leg's return message** - it truncates long lists.

### 4.1. Merge the legs' files into one verdict

**No leg produced a file** → skip this step. Otherwise merge whatever exists, so shape and tags are uniform on every run.

Record the source paths and the merged path in CWD. Run `git branch --show-current` as its own call, swap each `/` in the name for `-` yourself, then run `date "+verdict_quality-gate_<branch-slug>_%Y-%m-%d_%H:%M.md"` with that slug written literally, or `verdict_quality-gate_no-git_<ts>.md` with no git. Sources are the `refactor`, `auto-review`, `test-sdd` and `scout` files, the judge file, and `<RUN_DIR>/detector-edits.md` when main wrote one.

Count findings fence-aware, since a finding may quote a `### 1.` line in a fence: ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /' <file> | wc -l``.
- Run it on each source, and on `<tooling>` for k (0 with none): the `tooling_metrics_*.md` beside the rendered verdict, numbered as it numbers its deferred, tooling-ask and exception entries.

Dispatch ONE `code-reviewer` (fresh context, foreground) with exactly those source paths (never a glob), k, N, `<RUN_DIR>/merged-findings.md`, and [`references/merge-review-verdicts.md`](references/merge-review-verdicts.md). It writes only that file, numbered from k+1.

When N is above 1, each run's `auto-review` file is a source, and the merge agent also gets this rule:
- It matches defect-hunting findings across runs by defect, never by line or wording, so one bug reported at two lines is one finding and two defects at one line stay two.

- It records on each such finding `found by <m> of <N> runs`, where m is how many runs found it, in the verdict and the inline comments.

- It shows no count for a finding from a leg that runs once, such as `metrics`, and none when N is 1.

Give the merge agent each leg §4 found with no finished run too: it writes one Important finding for each, naming the leg and saying its checks were not reviewed, tagged with that leg's tag.
- Why: the merge agent alone writes numbered findings, and the tag check below needs each one tagged.

Then assemble: `cat <RUN_DIR>/stamp.md <tooling> <RUN_DIR>/leg-failures.md <RUN_DIR>/merged-findings.md | ~/.claude/scripts/write-atomically.py <merged path>`, so the human reads only the stamp, tooling problems and failed runs above `## Findings`. Leave `leg-failures.md` out of the `cat` when no run failed.

Write `<RUN_DIR>/stamp.md` first, as the one line `Reviewed commit: <REVIEWED>` followed by a blank line.
- The line sits above every finding, so each finding in the file was reviewed at that commit.

- Why: a finding read next to a later head must show which commit it judged.

Read the PR description's stamp before the legs start, when an open PR exists (`gh pr view --json body`), and add the line `Unreviewed before this run: <short SHA> <subject>` to `stamp.md` for each commit `git log --format='%h %s' <description stamp>..<REVIEWED>` prints. Accept the stamp only when it is exactly 40 lowercase hex characters; any other value counts as a missing stamp.
- A full review re-reviews those commits, such as a crashed run's fix commits, and a re-review's new diff holds them.

- A stamp that is missing lists nothing; one that is not an ancestor of `<REVIEWED>` is handled by `re-review.md`, never silently overwritten.

When an open PR exists, add the line `Intent: <digest>` to `stamp.md`, the `shasum -a 256` of the PR title and the description's `## Context` section.
- Why: the next run compares it to see whether the run's goal changed since this stamp.

When that write fails, exit non-zero and print `<RUN_DIR>/merged-findings.md` to stdout.
- Why: the findings are the run's whole product, so a CWD that rejects the verdict must not lose them or end the run with a success code.

Verify without reading the merged file into main:

- It exists and is non-empty, and `check-finding-bodies.py` and the [`merge-review-verdicts.md`](references/merge-review-verdicts.md) prose checkers exit 0 on `<RUN_DIR>/merged-findings.md` alone.
  - A prose hit first re-dispatches the merge agent once with that output.

- The merged count, fence-aware, equals k plus the sources' summed findings, plus one per leg with no finished run, minus those absorbed.

- Every heading carries exactly one of `auto-review|refactor|test-sdd|metrics|scout`, so this prints 0: ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\. /{if(gsub(/\[(auto-review|refactor|test-sdd|metrics|scout)\]/,"&")!=1)b++} END{print b+0}' <merged path>``.

**Pass** → move (never delete) the `refactor` and `auto-review` files into `<RUN_DIR>`, so `/address-verdicts` can't apply one finding from both the merged file and its source. Record the moved paths for §7.

Then settle the scout tasks as [`scout-leg.md`](references/scout-leg.md) "Settle the tasks" says: delete each in-goal one the merged file carries, complete each already fixed, keep the rest, and write `<RUN_DIR>/scout-outcomes.md`.

**Fail** → follow [`references/merge-check-failure.md`](references/merge-check-failure.md), which restores the sources and leaves the scout tasks pending.

### 4.2. Judge each finding Fix or Skip - auto-solve only

Runs on auto-solve when §4.1 passed. Report-only and §4.1's fallback skip it.

Main copies the merged file to `<RUN_DIR>/pre-judge.md`, then dispatches ONE `agent(subAgent=code-reviewer, title=Fix-or-Skip judge)` in the foreground with [`references/fix-judge.md`](references/fix-judge.md) §1, and runs that file's §3 checks.

The judge rules `[scout]` findings exactly like `refactor`, `auto-review` and `metrics` ones, so an in-goal scout is judged and, under auto-solve, applied.

On §4.1's fallback under auto-solve, apply `test-sdd` only and report `judge: not run (merge fell back)`.

## 5. Assemble the apply list

### 5.1. Every missing-planned-test finding goes in, without triage

Every finding `~/.claude/scripts/get-test-sdd-dispatch-list.py <merged file>` prints enters the apply list (the `test-sdd` file on §4.1's fallback), report-only and auto-solve alike; §7 reports the unplanned-tests finding it omits.

One exception: a planned test whose target is prose is never written, because CLAUDE.md forbids tests over non-code artifacts. It still enters the list, and `/address-verdicts` §4 annotates it `SKIPPED`.

### 5.2. Fix-ruled findings go in on an auto-solve run

Auto-solve adds the numbers `~/.claude/scripts/get-fix-apply-list.py <merged>` prints, per [`references/fix-judge.md`](references/fix-judge.md) §2. The tooling entries above `## Findings` never enter; only the judge's `[metrics]` findings do.

Report-only adds nothing else.

Print the composed list, one line per finding, before applying.

## 6. Hand the apply list to `/address-verdicts`

**An empty apply list skips straight to §7.**

**Applying is not this skill's job** - `/address-verdicts` applies every `verdict_*.md`.

Resolve the repo's test command first, then invoke, **in this session**:

```
/address-verdicts <every finding identifier §5 assembled, with their verdict file paths - the merged file's path for merged findings> --no-ask --test-cmd <cmd>
```

**Pass the whole list in one invocation**, never one call per lens.

- **The list is explicit** - each finding named as its report names it.

- **`--no-ask` is mandatory here**, report-only or auto-solve alike.

- **Pass `--test-cmd`**, so it has nothing to infer.

- **A scout found while applying goes to the TaskList** like any other, and the next gate run exports it; the scout leg never re-runs in this run.

### 6.1. One fix review over every applied commit

**Disabled since 2026-11-17: skip this step, and §7 reports `fix review: disabled`.** It is off while the user finds what slows a run. Delete this notice once the user has reviewed §7's per-phase timings and turns the review back on.

Once re-enabled, follow [`references/fix-judge.md`](references/fix-judge.md) §4 for when to skip, the dispatch, and the checks.

### 6.2. List the fix commits as unreviewed and refresh the description

Runs after §6, or after §4.2 when §6 had nothing to apply, and only with a recorded `<REVIEWED>`.

The unreviewed commits are the ones `git log --format='%h %s' <REVIEWED>..HEAD` prints, which are this run's own fix commits; with none, the list reads `none`.
- Why: the legs reviewed `<REVIEWED>`, so a commit landed after it has no review yet.

Append `## Unreviewed commits` with that list to the verdict, rewriting it through `~/.claude/scripts/write-atomically.py`.

Refresh the PR description only when all three hold: the developer started this run with their own `/quality-gate` command, not a skill caller, `/pr-review` runs included; an open PR exists for the branch (`gh pr view --json number,body`); and the developer confirms the write when asked.
- The refresh rewrites `## Unreviewed commits`: its first line `Reviewed commit: <REVIEWED>`, then the list. Every other section stays as it is, except the evidence rewrite below.

- Write it after the verdict file, never before, and take the REST command and read-back from the `gh-cli-usage` skill.
  - Why: a crash before the description write then leaves the old stamp, so the next run lists the crashed run's commits as unreviewed instead of trusting a review that never finished.

- The refresh also rewrites the leg output inside `## Evidences`: this run's own block, and each proof attached to a manual scenario.
  - Never touch create-pr's automated-coverage line or a manual scenario's own text, and leave the revert steps as create-pr wrote them.

- Re-read the description's stamp right before writing. When it differs from `<REVIEWED>` and `git merge-base --is-ancestor <REVIEWED> <stamp>` succeeds, a newer run stamped a later commit: leave the description untouched.
  - That covers the stamp, the unreviewed list, the evidence and the risk section alike, so they all stay as the newer run wrote them.

  - Why: an older run that finishes last would otherwise move the stamp back onto a commit the newer run already reviewed past.

- A skill caller's run, an absent PR or a declined confirmation writes no description, exits as it would anyway, and the verdict lists the pending refresh.

- A push by hand runs none of this, so the description's stamp keeps the old SHA and the PR head differing from it shows the stale state.

## 7. Close with a report

**Open with the timing report**: mark the last open phase's `end` first, then paste the output of `scripts/quality-gate-clock.py report <RUN_DIR> --repo <repo name> --branch <branch>` verbatim. A non-zero exit reports `timing: not measured`, never an empty table, because a missing measurement must never read as a fast run.

Point the user to `scripts/quality-gate-clock.py history` for cross-run timings.

Then read [`references/final-report.md`](references/final-report.md) and report every item it lists: the verdict file paths, metrics results, findings by outcome, judge and fix-review status, the scout leg, and what `/address-verdicts` skipped or failed.

## 8. Done marker

After every other step, including applying fixes and §7's report, print this as the last line of your main-session output, alone on its own line:

`<!-- claude-done: quality-gate[ scope=<base>..<head>] -->`

- Add `scope=<base>..<head>` when the reviewed commit range is known; otherwise leave it out.

- The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

- It names this skill, never a leg's: a run ends only at the marker of the skill that owns it.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it: the steps above win; regenerate it when the flow changes.
