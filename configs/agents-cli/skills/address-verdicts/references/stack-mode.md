---
# user-approved 2026-11-03: trims bottom out ~1260 words; a split fails because every no-argument run reads all of it
words-budget: 2048
---

# Stack mode - `[AI!]`-marked findings across a branch tree

A parent branch can have several child PRs. A linear stack is a tree with no fork, so the same rules apply.

See [`design-rationale.md`](design-rationale.md) for the reasons behind these rules.

## Select the marked findings

Read every `verdict_quality-gate_*.md` in CWD, including older files for the same lens.

- Other verdict files are outside this selection. Ignore `[AI!]` and `[AI!: <message>]` marks in standalone `verdict_test-sdd_*` or other standalone lens files.
  - Quality-gate writes no `verdict_test-sdd_*` in the working directory. It puts planned-test findings in the merged verdict under `[test-sdd]`, where marks do count.
  - List each such ignored tag in §6's report, so the human knows it never ran.

  - To select such a finding, name it in an explicit list. This works only on the current branch.

- Use [parse-ai-markers](../../parse-ai-markers/SKILL.md) on verdict headings outside code fences because a finding may quote a heading. Include notes, questions and reopened findings under [marked selection](marked-selection.md).

- If no file has a marked finding, stop and tell the user to tag a heading `### N. [AI!][...]` first.
- If two files review the same branch, process both because the human marked both.

## Decisions without edits

Send answers and other decisions without edits through §4.1 and §5. A question about a prior ruling leaves that outcome intact. Never publish a change for these decisions.

## Scouts files

Also read every `verdict_scouts*.md` in CWD, with the same heading selection as above.
Findings use `### N. [AI!...]<farol> [<Severity>][scout #id] <target>` under `## ... \`<branch>\`` section headings.
The farol and severity pairs are 🔴 `[Important]`, 🟡 `[Recommended]` or 🟢 `[Nit]`.

- Read the branch between backticks in the enclosing `##` heading. Ignore the filename.
  - One scouts file covers several PRs, so its name cannot identify the branch.

- For a PR body or title, have the fresh §4.1 reviewer check the proposed edit against the live text before writing. Skip checkout, commit and local reviews.
  - Only for an authorized edit the judge verified, use `gh api -X PATCH repos/<owner>/<repo>/pulls/<n>`.
  - The PR body lives on GitHub, outside the checkout.

- For a local section without a branch, leave changes uncommitted. Use the working-tree diff in §4.1 and for selected follow-up reviews.

- Each scouts branch is its own PR, so skip the tree walk and the merge forward from the parent branch.
  - Check out the branch, apply fixes through §3-§5, validate, then use the [fast-forward push form](../../commit-standards/SKILL.md).
  - Stop before pushing if §4.1 reports a failure. Skip the push and child merges unless this batch changed the branch.
  - Scouts branches are independent PRs. Merging a parent into one could introduce unrelated changes.

- Only if the developer requested a merge forward (§"Merge forward is opt-in"), run `gh pr list --base <branch> --state open` after the push. Scouts branches can themselves be stacked.
  - For each open direct child PR, merge the branch up into it, as the tree walk does.
  - Push the child with the same fast-forward form, naming the child branch.
  - If no child is open, this branch needs no further work.

- Quality-gate files keep the tree walk, opt-in merge-up, and CI watch in the rest of this file.

## Merge forward is opt-in

By default, include only branches with verdict files. Skip merges and steps 2-4 of §"Per branch, top-down".

- The lowest PR merges next. Each merge triggers another round of validation for the child, about 6 minutes on the integrator repo.

Only if the developer requested a merge forward in the invocation or conversation, add each verdict branch's direct children and run steps 2-4 on those children alone.
Never ask about merging or merge beyond one level. `--auto` never enables merging.

## Resolve each file's branch and the tree

Run `git fetch origin` once, first, so every branch check and remote comparison below is fresh.

Read the branch from the file's first line. The filename replaces `/` with `-`, so you cannot recover the branch name from it.

```bash
head -1 <file> | sed -nE 's/^# [^:]+: ([^ ]+) vs [^ ]+.*$/\1/p'
```

- If the command prints nothing or `git rev-parse --verify origin/<branch>` rejects the branch, stop and name the file.

Use one call to build the tree. Never run `gh pr list` or `gh pr view` separately for each branch.

```bash
gh pr list --state open --json number,headRefName,baseRefName --limit 1000
```

- Stop if the count reaches the limit. A truncated list could omit a PR in the middle and hide its descendants.

- A PR's `baseRefName` identifies its parent branch. If no open PR has that branch as its head, it is the trunk and the PR is a root.

- Include every branch with a verdict file. Add direct children only for a merge-forward request. Order parents before children using `baseRefName`.

- Siblings (one shared parent) are ordered by PR number, so a re-run walks the same order.

Stop and name the affected branches if either condition holds.

- A marked branch with no open PR.
- Roots based on two different trunks.

## Preflight, once, before the first checkout

- Record the starting branch, to return to on a clean finish.

- If `git worktree list` shows a branch in the tree checked out elsewhere, stop. Git would refuse that checkout.

- Run §2 once across all files, including the mandatory judge notice and separate review choices for local fixes. With `--auto`, use defaults without prompting.

  Save the review base per checkout after any merge and before its first edit. Run §5's selected reviews before leaving that checkout.

- Skip the learning run. Each finding's outcome sends a record to the learning store. Only a later `/improve-from-user` batch teaches those lessons.

- Record `git status --porcelain`'s tracked modifications as the **never-stage list**.
  - Never stash them (the stash stack is shared across worktrees) and never discard them.

  - Apply the list in the main session and every worker prompt. Stage only explicit file paths. Never stage a directory such as `docs/` containing a listed file.

  - Stop if `git diff --quiet <first branch> <other branch> -- <files>` exits nonzero for any other branch. Checkout cannot carry a listed file that differs between branches.

- Run the repo's documented pre-test setup once (its CLAUDE.md names it, e.g. starting and migrating a test DB).

- Identify the **gate workflow** by checking which workflow lists the trunk under `on.pull_request.branches`.
  - A workflow with no `branches` filter is never the gate.

  - If no workflow qualifies, skip the CI watch and report why.

- Replace §3's one-entry-per-lens rule with entries for each branch. List parents before children and siblings in PR number order.
  - `Merge forward <branch>` on a requested merge forward only, then one entry per lens with marked findings on that branch, in §3's lens order.

  - Then `Validate, push, watch CI <branch>`, so the entry is not done before the push it names.

  - One closing `[Reminder]` for §6's report.

- As each branch advances, immediately save the pre-merge SHA, branch-start SHA, pushed SHA, CI run ID and result in its task `metadata`.
  - Steps 4 and 6 read their diff ranges back from there.

## Validate

To validate, lint each affected workspace and run its related tests over the changed files (e.g. `jest --findRelatedTests <files>`).

- A changed path no spec covers passes on lint alone.
- Stop if infrastructure fails, such as an unreachable database or missing build output. Report the cause separately from any failing test.

## Per branch, top-down

Visit parents before children and siblings in PR number order. Each stop below applies only to that branch and its descendants.
Skip the stopped subtree and continue with siblings and other subtrees.

1. `git checkout <branch>`, then `git merge --ff-only origin/<branch>`. A diverged branch stops its subtree.
   - Then run the repo's documented build steps (its CLAUDE.md names them, e.g. a library build and a generated client).

2. Only on request (§"Merge forward is opt-in"), run `git merge --no-edit <its parent branch>` on each added direct child.
   - Record HEAD before it as the pre-merge SHA.
   - The parent is at its new head by now, since the walk finished it first.

   - The trunk is never merged into the tree.

   - Stop the subtree on any merge failure. First list conflicting files with `git diff --name-only --diff-filter=U`.

   - Then `git merge --abort` when a merge is in progress.

   - Conflicts are the most common reason for a merge failure. Local changes can also prevent a merge.

3. When the merge touched paths the build steps cover, re-run them.

4. If the merge changed anything, validate `git diff --name-only <pre-merge-sha>..HEAD` through [the shared receipt procedure](validation-receipts.md). Stop if validation fails or is unavailable.

5. Apply this branch's marked findings through §3-§5. Stop its subtree if §4.1 reports a failure.
   - When an apply touched paths the build steps cover, re-run them before the next dispatch.

6. Validate `git diff --name-only <branch-start-sha>..HEAD` through the same procedure. Stop if validation fails or is unavailable.

7. Push.
   - Require a clean tree apart from the never-stage list. Stop if a failed apply left changes.

   - Use the fast-forward push form. The human authorized marked-mode pushes without a confirmation.

   - Skip the push unless this batch added a fix or requested merge. Also skip it when HEAD equals `origin/<branch>`. A rejected push stops the subtree.

8. Watch CI only if step 7 pushed and the PR targets the trunk that triggers the gate workflow. Never watch a PR targeting another branch.
   - Poll `gh run list --workflow <gate file> --commit <pushed sha> --json databaseId --jq '.[0].databaseId'` until it prints an id, timing out after 10 minutes.

   - Then run `gh run watch <id> --exit-status` with `run_in_background`, since a full gate outlives the Bash foreground cap.

   - Wait for that result before step 9. A failed run or a poll timeout stops the subtree.

9. Advance only when every unmerged ancestor PR needs action solely from a human. Hold the subtree while any agent work remains.

For a direct child added by a merge-forward request with no marked finding, run steps 1-4 and 7-8.
Merge the parent's fixes and push whenever the merge changes HEAD.

## Stop and finish

On any stop, leave no merge in progress, and record the branch, the step, the cause, and for a conflict the conflicting files.

- Keep earlier pushes intact. Leave the stopped branch's descendants untouched and list them as skipped.
- Siblings and other subtrees still run.

When the walk ends with no subtree stopped, `git checkout <starting branch>`.

If any subtree stopped, leave the repo on the last branch checked out. Do not return to the starting branch.

## Report lines

Name the verdict file on every finding line because `quality-gate#N` repeats across files. Use `quality-gate#N [<lens>] <verdict file> (<file>:<lines>) - ...`.

Use the following format for each branch in §6's report.

```
<branch> (#<pr>) - merged <parent branch> (<sha> | no-op | root | not asked) · <n> applied, <m> skipped · pushed <sha> | nothing to push · CI pass | fail | not run (<reason>)
```

Then give each stopped subtree one line with the branch, step, cause, any conflicting files and all skipped descendants.

```
STOPPED <branch> (#<pr>) at <step>: <cause> [conflicts: <files>] · skipped: <descendant branches>
```

List every `[AI!]` tag §"Select the marked findings" ignored, with its file and finding number.

Explain that the next marked run retries each remaining `[AI!]` tag. Deleting the tag drops the finding.

For findings with `SKIPPED` or `INVALID` lines, follow the [reopening rules](outcome-reopening-and-failures.md).
