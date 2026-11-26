---
# performance-check budget override, not batch-end content.
# This file merges what used to be two references plus SKILL.md's own §8
# condensed bullets, read as one sequence on every run - only §8.2's
# quality-gate tail and §8.3's repo-green gate are conditional, each on its
# own §1.2 gate choice. Splitting would still fragment that shared sequence.
# Doubled from the 1024w bundled default.
words-budget: 2048
---
# Batch-end - push, PR, quality gate, repo-green & package

SKILL.md's `§8.1 → §8.2 → §8.3 → §8.4` is the running order and the only place it's written down; this file expands each step without restating it.

## Push, branch record & the draft PR (§8.1)

**Entry: unconditional - batch end's first step, before either gate.**

Delivered work reaches the remote before anything that can stall gets a turn - two audited batches once stalled unpushed for ~40 hours.

1. **Push the branch on every batch end, regardless of `pr.wanted`.**
   - Use `git push -u origin <branch>`, with the name `git branch --show-current` printed; the git guard blocks `HEAD`.
   - **`~/.claude/skills/implement/scripts/get-push-route.py` printing `by-hand` (main/master, which `hooks/claude-git-guard.py` blocks) skips every §8 push, never halting.**
     - The package prints `git rev-list --count @{u}..HEAD` (`<BATCH_BASE_SHA>..HEAD` when `@{u}` does not resolve) and `git push -u origin HEAD`.

   - A pushed branch with no PR is an ordinary outcome.
   - **On a stacked run**, [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md) replaces this step.
   - **Any push failure is a [`failure-and-halt.md`](failure-and-halt.md) §5.5 halt** - no remote, a rejected non-fast-forward, missing credentials.
     - Name the failure, keep the state file, print nothing further.

1a. **Run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>` until it exits 0** - right after the push and before the PR dispatch, committing and re-pushing a fix for each line it prints.
   - The rule is owned by [`../SKILL.md`](../SKILL.md) §8.

2. **Record the branch, then open the draft PR** - mechanics in [`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md) and [`batch-end-pr.md`](batch-end-pr.md).
   - The `Branch:` clause and PR-level `[Done]` marker land on a PR-label run; the `pr-creator` dispatch runs only on `pr.wanted: true`.
   - **Any failure there is a §5.5 halt too**, per that file's own closing rule.
   - `pr.wanted: false` is not a failure - proceed to §8.2 with no PR outcome to report.

`phase` stays `gates` throughout: `hooks/claude-implement-stop-hook.sh` blocks on `gates`, so publishing early never ends the run.

## The quality-gate tail (§8.2)

**Entry: only when `quality_gate.wanted: true` (§1.2).** Otherwise skip to the repo-green gate (§8.3); the package then says exactly: "hard metrics not run (quality gate skipped by request)". No retroactive re-run; invoke `/quality-gate` manually later.

This runs before §8.3's repo-green gate so that gate gets the last word, measuring a tree that already carries the `test-sdd` leg's written tests.

§1.2's auto-fix answer picks the flag: yes passes `--auto`, no `--report-only`.

**Invoke the skill in this session** - `/quality-gate [<spec>] <plan> --tasks <this unit's task-ids> --base-ref <BATCH_BASE_SHA> --risk-tier-file risk-tier_<branch-slug>.md <--auto | --report-only>`.

Pass `<spec>` only when §1.1 resolved one - `/quality-gate` matches each path by its `spec_`/`plan_` prefix, so a missing argument needs no placeholder.

Its `auto-review` leg then runs without spec-conformance context, by design.

`--base-ref` stops it resolving `origin/HEAD` and reviewing a range this batch never touched.

It runs here, not in a subagent, for two reasons:

- Its `test-sdd` leg's write-permission prompt only renders in the main session.
- Four of its five legs are fresh-context subagents and the metrics leg runs in main - wrapping it would spend a nesting level deciding nothing.

**One of the two flags is always passed, never omitted** - omitting both makes `/quality-gate` run its own opening interview, stalling the batch on a prompt nobody is watching.

The tail skips no leg; the gate skips only the scout leg, when its export prints `0`.

`--tasks` scopes only the planned-test leg to **this** unit's task-ids - on a PR-label run, keeping PR-2's tail from reporting PR-3's unwritten tests as misses.

What `/quality-gate` owns, and this skill does not restate: its verdict files, the Fix-or-Skip judge, the per-finding apply/commit/`[Done]` loop, and its closing report.

What this skill does with the result:

- Record each verdict file **path** into `.quality_gate.reports`, never its content.
- Carry its closing report into the package (§8.4), showing which findings landed, skipped, and why.
- Never file a finding it left unapplied as a `[Scout]` - it stays in its verdict file, which the package names by path.
  - The human reviews the verdict files directly, so a `[Scout]` per finding only copies them into the tasklist, and one 11-PR series once filed 85 such copies.

- Treat the `claude-done: quality-gate` line it prints last as the end of its own run only, never of this skill's run: carry on with the next step.
  - A run ends only at the marker naming its owning skill, and this skill prints no marker of its own.

With the tail behind it, set `phase: "tails"` - the Stop hook blocks on `tails` too, so the run cannot end before Finalize.

The `Batch-end` reminder §2.2 seeded (only when `quality_gate.wanted`) tracks this step - flip that one entry. `/quality-gate` seeds its own per-finding entries underneath; don't duplicate them.

## Repo-green GATE, run by the repo-green-runner agent (§8.3)

**Entry: only when `repo_green_gate.wanted: true` (§1.2).** Otherwise skip to Finalize (§8.4); the package then says the gate was skipped by request, with no repo-green result.

Dispatch ONE fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)`, handing it `mode: gate`, the repo's full lint + full test commands repo-wide, and the state file's `baseline.failures` + `baseline.log_path` + `baseline.inventory`.

Same contract as §4 - background, its 30-minute `Monitor` cap, its `TaskStop`-on-expiry timeout path - with model omitted so the agent file's own pin applies.

That dispatch increments `gate_dispatches`, never `attempts[]` - those entries are task-keyed, and a repo-green failure has no task id.

`~/.claude/agents/repo-green-runner.md` owns the gate's internals - classifying red, the per-failure fix loop and its 3-cycle budget, and the rule that pre-existing red is reported and never fixed.

Never hand-fix a failure the runner handed back.

**A gate run needs §1.6's baseline.** §1.2's single repo-green gate choice makes a gate-without-baseline unreachable by construction - yes runs both, no runs neither.

This still guards a baseline dispatch that halted or timed out, leaving both keys empty despite a yes gate choice.

**What this section does with the verdict it gets back:**

- `GREEN` - proceed to Finalize (§8.4).
- `GREEN-WITH-EXCEPTIONS` - proceed to §8.4, carrying the runner's Scout list AND its Unclassifiable list into the package, so nothing it declined to fix, or couldn't classify, disappears.

- `HALT` - [`failure-and-halt.md`](failure-and-halt.md)'s §5.5, halt, with the runner's surviving red set named. The human clears it, not this run.

Then call `implement-loop-state.py --budget <state-file>`: `exhausted: true` on any verdict but `GREEN`/`GREEN-WITH-EXCEPTIONS` is a §5.5 halt too.

That budget is the outer bound over the whole run; the runner's own 3-cycle-per-signature budget is an inner one and never replaces it.

## The review package (§8.4)

The package is the single async pass the human reviews, replacing the per-task handshake:

A unit only reaches this package with every task `[Done]` - anything unfinished halted at §5.5 instead, so the package is never partial:

- **Per-task outcomes** - every task, all `done`, with its commit SHAs.
- **Dropped full-suite checks** (only when §8.3 was skipped) - any plan-declared full-suite/repo-wide command §4.1 stripped from a task's dispatch that the gate would otherwise have re-covered.

- **Every verdict file path** `/quality-gate` produced (the merged `verdict_quality-gate_<branch>_<ts>.md`, carrying the metrics and test-sdd entries, or the separate leg files when its merge failed).
  - Plus any leg it flagged as failed.

- **The quality-gate outcome** - one line per finding, never a bare id or count, plus its outcome and a one-line recap.
  - A merged finding reads `quality-gate#N [<lens>] (<file>:<lines>)`.

  - A finding on the fallback path reads `<lens>#N (<file>:<lines>)`.

  - Outcome is applied (with its commit SHA), ruled Skip (with its `**Standards check**` line), or failed to apply (with what it needs to retry).

- **Missing planned tests** - the `test-sdd` leg's misses, called out on their own line, not buried in the finding list; the gap this batch exists to close, attempted every run.

- **Every recorded `[Scout]` note**, pre-existing issues surfaced along the way (§4.3, §8.3) - this run never fixes one.
  - Off-goal ones stay in the tasklist for the human; the gate's scout leg turns an in-goal one into a `[scout]` finding.
  - Find it in the merged verdict by its `**Scout task**: #<id>` line; the gate may apply it and delete the task.

- **The literal diff range** - print `git diff BATCH_BASE_SHA..HEAD` with the SHA substituted.
- **"Unexpected extras"** - §8.3's runner's Fixed list: each commit it produced to reach green, with the failure that commit closed.
- **Repo-green result** - carries §8.3's verdict, its log path, and final pass/fail counts into the package.
  - Its Scout list of failures left unfixed because the batch didn't cause them.
  - Its Unclassifiable list of failures whose suite inventory changed since baseline, reported on its own line, distinct from Scout, so a false green never hides inside a pre-existing-red count.

  - When §8.3 was skipped, state plainly that no repo-green pass ran this batch.

- **Worktree merge-back reminder** - only when a worktree exists (read its path + branch from the state file); omit when no worktree was requested.
  - Its path, its branch, and "nothing was merged or deleted - merge back and remove it yourself".

- **Linear issues** - only when `notes.md` records a Linear outcome: each issue's URL and outcome, per [`linear-issue-start.md`](linear-issue-start.md)'s "Reporting".

## Degraded - modules that vanished mid-run

Compose the package's **Degraded** section from [`batch-end-degraded.md`](batch-end-degraded.md).

## The review notification - the package's closing block

Printed last, after every other package section - the pointer to the work, not a second summary of it: no findings, no counts beyond the commit count.

Print, in this order:

- **Review starts at `<BATCH_BASE_SHA>`** - its short SHA plus that commit's subject line.
  - On a multi-PR run each unit prints its own base, the previous unit's tip, so each notification covers only its own unit.
  - On a single-unit run the base is where the invocation started.

- **One line for the unit just finished**, carrying its label, its pushed branch, its commit count, and the PR URL when there is one:

```
PR-2 - branch `feat/parser/pr2` - 4 commits to review - https://github.com/<owner>/<repo>/pull/17
```

- The label is this unit's `<this-PR-label>`, or `this batch` on a plain `<task-ids>` run that has none.
- The count comes from `git rev-list --count <BATCH_BASE_SHA>..HEAD` - run it, never estimate it from the per-task outcomes.
- The URL appears only when §8.1's opt-in PR-creation step opened or updated a draft PR.
  - A run with no PR ends the line at the commit count.

## Finalize - the step order inside §8.4

1. **Split forced refactors off the feature PR - only when `pr.wanted: true`.** Follow [`forced-refactor-split.md`](forced-refactor-split.md), which also says why it runs first.

2. **Re-push and refresh the PR description - only when §8.2 or §8.3 landed commits.** Decide from the tree: `git rev-list --count @{u}..HEAD` above zero is the trigger.
   - **Nothing landed → skip both halves.** Never re-push an unmoved branch, and never rewrite a description whose diff is unchanged.

   - **Something landed → `git push -u origin <branch>` first**, so the remote carries the gate fixes before anything describes them.
     - Any push failure here is a §5.5 halt, and `by-hand` skips it, per §8.1.

   - **Then update the PR body**, only when `pr.wanted: true` and §8.1 opened one - via the `pr-creator` dispatch and REST-API path [`batch-end-pr.md`](batch-end-pr.md) owns.
     - The gate commits belong under its **"Unexpected extras"** section.

3. **Post the review guide when §8.1 opened a PR**, re-pushed or not: run `code-review-guide <number> --risk-tier-file risk-tier_<branch-slug>.md` in main, since `pr-creator` cannot post it as a subagent.
   - Why here: the guide snapshots one head commit, and the branch is now final.

4. **Assemble the package** (contents under "The review package") and **print it** to chat, closing with the review notification.

5. **Finalize the phase.**
   - Set `phase: "presented"`, then dispose of the state file with `trash <state-file>`, never `rm`.
   - It lives in `/tmp`, outside any git repo, the unrecoverable case `claude-rm-guard.sh` blocks `rm` on.
   - With the last unit's state file, also `trash /tmp/implement_<session_id>.expected` when it still exists.
   - Left armed, that marker makes the Stop hook block the batch-end Stop for lacking a state file.
   - The Stop hook releases on this phase; a presented batch is never resumed.
   - **`presented` is written here and nowhere earlier.**
   - Written before the gates, it would let a run stop with its gates unrun and its PR already open - the state §8.1's early push otherwise makes reachable.
</content>
