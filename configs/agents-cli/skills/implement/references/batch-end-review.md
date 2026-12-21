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

Follow the `§8.1 → §8.2 → §8.3 → §8.4` order defined only in SKILL.md. This file explains each step.

## Push & branch record (§8.1)

**Start every batch end here, before either gate.**

Push before later steps can stall. Two audited batches went about 40 hours without a push.

1. **Push the branch on every batch end, regardless of `pr.wanted`.**
   - Use the [commit-standards](../../commit-standards/SKILL.md) with `-u`
     and the literal name printed by `git branch --show-current`.
   - **If `~/.claude/skills/implement/scripts/get-push-route.py` prints `by-hand`, skip every §8 push and continue.** `hooks/check-git-commands.py` blocks pushes to main/master.
     - The package prints `git rev-list --count @{u}..HEAD` (`<BATCH_BASE_SHA>..HEAD` when `@{u}` does not resolve) and `git push -u origin HEAD`.

   - A pushed branch with no PR is an ordinary outcome.
   - **On a stacked run**, [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md) replaces this step.
   - **Halt on any push failure** per [`failure-and-halt.md`](failure-and-halt.md) §5.5. This includes a missing remote, a rejected non-fast-forward or missing credentials.
     - Name the failure, keep the state file, print nothing further.

1a. **Run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>` until it exits 0** immediately after pushing and before either gate. Commit and re-push a fix for each reported line.
   - See [`../SKILL.md`](../SKILL.md) §8 for the rule.

2. **Record the branch** per [`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md).
   - On PR-label runs, write the `Branch:` clause and PR-level `[Done]` marker.
   - **Halt at §5.5 on any failure here.**

Wait until Finalize to open the PR so its description includes evidence from both gates.

Keep `phase` at `gates`. The `hooks/check-unfinished-implement-units.py` hook blocks on `gates` so an early push cannot end the run.

## The quality-gate tail (§8.2)

**Run only when `quality_gate.wanted: true` (§1.2).** Otherwise skip to §8.3 and include "hard metrics not run (quality gate skipped by request)" verbatim in the package.
A later run requires a manual `/quality-gate` invocation.

Run this before §8.3 so the repo-green gate includes any tests `compare-plan-and-tests` writes.

Always pass `--auto` to prevent setup prompts. Add `--report-only` when §1.2's auto-fix answer was no.

Invoke the skill in this session with the paths §1.1 resolved. Pass `--spec none` if §1.1 found no spec.

```text
/quality-gate --spec <spec|none> --plan <plan> --tasks <this unit's task-ids>
              --base-ref <BATCH_BASE_SHA> --risk-tier-file risk-tier_<branch-slug>.md
              --auto [--report-only]
```

Pass `--base-ref` to prevent a review against `origin/HEAD` that includes unrelated changes.

Run the skill in the main session for two reasons.

- Only the main session displays the `compare-plan-and-tests` write-permission prompt.
- Review agents already use fresh context and metrics run in the main session. An extra dispatch would add a nesting level.

`--tasks` limits only the planned-test check to this unit's task IDs. This keeps PR-2's review from flagging tests due in PR-3.

Quality-gate handles verdict files, triage, the `/address-verdicts` handoff and the closing report.

Process the result as follows.

- Record each verdict file **path** into `.quality_gate.reports`, never its content.
- Include the closing report in §8.4's package. Identify applied and skipped findings and explain why.
- Save its `Publication gate` result to `.quality_gate.publication_gate` before advancing.

  For `held` or a missing result, record the reports and halt at §5.5. Link the failed verification or missing proof and the verdict.
  List local commit SHAs and leave the commits in place. Repo-green cannot clear this hold.
- Never create a `[Scout]` for an unapplied finding. The package links its verdict file.
  - The human reviews the file directly. Creating a `[Scout]` per finding once produced 85 duplicate tasklist entries in an 11-PR series.

After the tail completes and the publication gate clears, set `phase: "tails"`. The Stop hook blocks on `tails` until Finalize.

Update only the `Batch-end` reminder §2.2 created when `quality_gate.wanted` was true. `/quality-gate` creates its own per-finding entries. Never duplicate them.

## Repo-green GATE, run by the repo-green-runner agent (§8.3)

**Run only when `repo_green_gate.wanted: true` (§1.2).** Otherwise skip to Finalize (§8.4). Record whether local full-suite policy or the developer's choice prevented the run.

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)` with `mode: gate` and the repo's full lint and test commands.
Include `baseline.failures`, `baseline.log_path` and `baseline.inventory` from the state file.

Follow §4. Dispatch in the background with a 30-minute `Monitor` timeout. Call `TaskStop` on expiry. Omit the model to use the agent file's pin.

Increment `gate_dispatches` only. Each `attempts[]` entry requires a task ID, which repo-green failures lack.

`~/.claude/agents/repo-green-runner.md` defines failure classification and the three-cycle fix budget per failure. The runner reports pre-existing failures without fixing them.

Never fix a failure the runner returns.

**The gate requires §1.6's baseline.** §1.2 enables or disables both together. Check for missing baseline data even when enabled.
A halted or timed-out baseline dispatch can leave both keys empty.

**Follow the runner's verdict.**

- `GREEN` proceeds to Finalize (§8.4).
- `GREEN-WITH-EXCEPTIONS` proceeds to §8.4. Include both Scout and Unclassifiable lists so the package identifies every unfixed or unclassified failure.

- `HALT` stops the run per [`failure-and-halt.md`](failure-and-halt.md) §5.5. Name every remaining failure. Only the human can clear this halt.

Then call `implement-loop-state.py --budget <state-file>`. Halt at §5.5 on `exhausted: true` unless the verdict is `GREEN` or `GREEN-WITH-EXCEPTIONS`.

This budget covers the entire run. The runner must also meet its three-cycle limit per signature.

## The review package (§8.4)

The human reviews this package once every task is `[Done]`. Unfinished units halt at §5.5.

- **Delivery report** - link to the changelog and checked proofs.

- **Per-task outcomes** - every task, all `done`, with its commit SHAs.
- **Dropped full-suite checks** (only when §8.3 was skipped) - each full-suite or repo-wide command from the plan that §4.1 removed from a task's instructions because the gate would normally run it.

- **Every verdict file path** `/quality-gate` produced (the merged `verdict_quality-gate_<branch>_<ts>.md`, carrying the metrics and planned-test entries, or the separate leg files when its merge failed).
  - Plus any leg it flagged as failed.

- **The quality-gate outcome** - one line per finding, never a bare id or count, plus its outcome and a one-line recap.
  - A merged finding reads `quality-gate#N [<lens>] (<file>:<lines>)`.

  - A finding on the fallback path reads `<lens>#N (<file>:<lines>)`.

  - Include the outcome, the commit SHA if any, and the reason or proof needed to retry if skipped, invalid or unresolved.

- **Missing planned tests**. On each run, list tests `compare-plan-and-tests` found missing on a separate line outside the finding list.

- **Every recorded `[Scout]` note** for pre-existing issues (§4.3, §8.3). Mark off-goal findings open. For in-goal findings, include the gate's recorded decision.
  - Leave items outside the goal in the tasklist for the human. The gate converts each item within the goal to a `[scout]` finding.
  - Locate the finding by `**Scout task**: #<id>` in the merged verdict. The gate may apply it and delete the task.

- **The literal diff range** - print `git diff BATCH_BASE_SHA..HEAD` with the SHA substituted.
- **"Unexpected extras"** - §8.3's runner's Fixed list: each commit it produced to reach green, with the failure that commit closed.
- **Repo-green result** - carries §8.3's verdict, its log path, and final pass/fail counts into the package.
  - Its Scout list of failures left unfixed because the batch didn't cause them.
  - List Unclassifiable failures separately when the suite inventory changed since baseline. Counting these as pre-existing could conceal a regression.

  - When §8.3 was skipped, state plainly that no repo-green pass ran this batch.

- **Worktree merge-back reminder** - only when a worktree exists (read its path + branch from the state file); omit when no worktree was requested.
  - Its path, its branch, and "nothing was merged or deleted - merge back and remove it yourself".

- **Tracker issues** - only when `notes.md` records a tracker outcome: each issue's URL and outcome, per [`issue-start.md`](issue-start.md)'s "Reporting".

## Degraded - modules that vanished mid-run

Compose the package's **Degraded** section from [`batch-end-degraded.md`](batch-end-degraded.md).

## The review notification - the package's closing block

Print this last to direct the reader to the work. Omit findings and all counts except the commit count.

Print, in this order:

- **Review starts at `<BATCH_BASE_SHA>`** - its short SHA plus that commit's subject line.
  - On a multi-PR run each unit prints its own base, the previous unit's tip, so each notification covers only its own unit.
  - On a single-unit run the base is where the invocation started.

- **One line for the unit just finished**, carrying its label, its pushed branch, its commit count, and the PR URL when there is one:

```
PR-2 - branch `feat/parser/pr2` - 4 commits to review - https://github.com/<owner>/<repo>/pull/17
```

- The label is this unit's `<this-PR-label>`, or `this batch` on a plain `<task-ids>` run that has none.
- Run `git rev-list --count <BATCH_BASE_SHA>..HEAD` for the count. Never estimate it from task outcomes.
- The URL appears only when Finalize's opt-in PR step opened a PR.
  - A run with no PR ends the line at the commit count.

## Finalize - the step order inside §8.4

When quality-gate ran, require `.quality_gate.publication_gate` to be `clear` before any Finalize step, including on resume. If held or missing, halt at §5.5 before splitting branches, re-pushing, or opening the PR.

1. **Split forced refactors off the feature PR - only when `pr.wanted: true`.** Follow [`forced-refactor-split.md`](forced-refactor-split.md), which also says why it runs first.

2. **Re-push gate fixes.** If `git rev-list --count '@{u}..HEAD'` is positive, push again with the same explicit refspec.

   - A push failure halts at §5.5. The `by-hand` route skips the push per §8.1.

3. **Write and check the [delivery report](delivery-evidence.md#write-the-delivery-report)** for final HEAD, including deliveries without a PR or gate commits.

4. **Open the PR - only when `pr.wanted: true`.** Follow [`batch-end-pr.md`](batch-end-pr.md), which lists gate commits under **"Unexpected extras"**.
   - **Any failure there is a §5.5 halt**, per that file's own closing rule.
   - For `pr.wanted: false`, report no PR in the package and continue.

5. **Check the authored PR evidence when step 4 opened a PR.** Confirm the shared evidence section in the description reflects the final snapshot.

6. **Print the package**, closing with the review notification.

7. **Finalize the phase.**
   - Set `phase: "presented"`, then dispose of the state file with `trash <state-file>`, never `rm`.
   - `check-file-removal-recoverability.py` blocks `rm` because Git cannot recover the file in `/tmp`.
   - When removing the last state file, also run `trash /tmp/implement_<session_id>.expected` if present. Leaving that marker blocks Stop.
   - The Stop hook releases at this phase. Never resume a presented batch.
   - **Write `presented` only here.**
   - An earlier write could let the run stop after §8.1's push without running the gates.
