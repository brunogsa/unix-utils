---
# user-approved 2026-11-03: trims bottom out ~1260 words; a split fails because every no-argument run reads all of it
words-budget: 2048
---

# Stack mode - `[AI!]`-marked findings across a branch tree

A parent branch can have several child PRs. A linear stack is a tree with no fork, so the same rules apply.

Why each rule holds: [`design-rationale.md`](design-rationale.md).

## Select the marked findings

Read every `verdict_quality-gate_*.md` in CWD, including older files for the same lens.

- Other verdict files are out of scope here: an `[AI!]` or `[AI!: <message>]` in a standalone `verdict_test-sdd_*` or lens file does not fire.
  - A quality-gate run writes no `verdict_test-sdd_*` in CWD: its test-sdd findings sit in the merged quality-gate file as `[test-sdd]` entries, where marks do fire.
  - List each such ignored tag in §6's report, so the human knows it never ran.

  - Name such a finding through an explicit list instead, which runs on the current branch only.

- List marked findings outside code fences because a finding may quote a heading. Exclude findings with a `SKIPPED` or `INVALID` line.

```bash
awk '/^[[:space:]]*[`][`][`]/{f=!f; next} f{next} /^##+ /{if(h!=""&&!k)print h; h=""; k=0} /^### [0-9]+\. \[AI!([: ][^]]*)?\]/{h=$0} /^SKIPPED \(/{k=1} /^INVALID \(/{k=1} END{if(h!=""&&!k)print h}' <file>
```

- If no file has a marked finding, stop and tell the user to tag a heading `### N. [AI!][...]` first.
- If two files review the same branch, process both because the human marked both.

## Scouts files

Also read every `verdict_scouts*.md` in CWD, with the same `[AI!]` heading test as above.
Findings use `### N. [AI!...]<farol> [<Severity>][scout #id] <target>` under `## ... \`<branch>\`` section headings.
The farol and severity pairs are 🔴 `[Important]`, 🟡 `[Recommended]` or 🟢 `[Nit]`.

- The branch a finding applies on is the backticked branch in its enclosing `##` heading, never the file name.
  - Why: one scouts file spans many PRs, so the file name carries no branch.

- A finding whose target is a PR body or title (e.g. "PR #2873 body, line 27") is applied from the live body, with no checkout and no commit.
  - Use `gh api -X PATCH repos/<owner>/<repo>/pulls/<n>`.
  - Why: a PR body lives on GitHub, so a checkout could not reach it.

- A finding in a section with no branch (e.g. "Local planning docs (uncommitted, no branch)") is applied in CWD and left uncommitted.

- Each scouts branch is its own PR, so skip the tree walk and the merge forward from the parent branch.
  - Check out the branch, apply through §3-§5, validate, then use the
    [fast-forward push form](../../commit-standards/SKILL.md).
  - Stop before pushing if §4.1 leaves a landed fix unresolved.
  - Scouts branches are independent PRs. Merging a parent into one could introduce unrelated changes.

- Only on a merge-forward request (§"Merge forward is opt-in"), after that push, run `gh pr list --base <branch> --state open`, since scouts branches can themselves be stacked.
  - For each open direct child PR, merge the branch up into it, as the tree walk does.
  - Push the child with the same fast-forward form, naming the child branch.
  - With no open child, nothing more.

- Quality-gate files keep the tree walk, opt-in merge-up, and CI watch in the rest of this file.

## Merge forward is opt-in

By default, include only branches with verdict files. Skip merges and steps 2-4 of §"Per branch, top-down".

- Why: in a stack the next PR to merge is the lowest one, and each merge re-validates its child (about 6 minutes on the integrator repo).

Only if the developer requested a merge forward in the invocation or conversation, add each verdict branch's direct children and run steps 2-4 on those children alone.
Never ask about merging or merge beyond one level. `--auto` never enables merging.

## Resolve each file's branch and the tree

Run `git fetch origin` once, first, so every branch check and remote comparison below is fresh.

Read the branch from the file's first line. The filename replaces `/` with `-`, so you cannot recover the branch name from it.

```bash
head -1 <file> | sed -nE 's/^# [^:]+: ([^ ]+) vs [^ ]+.*$/\1/p'
```

- Empty output, or a branch `git rev-parse --verify origin/<branch>` rejects → stop, naming the file.

Build the tree from one call, never one `gh pr list`/`gh pr view` per branch:

```bash
gh pr list --state open --json number,headRefName,baseRefName --limit 1000
```

- A result count equal to the limit → stop, since a cut-off list can drop a middle PR and cut a subtree off.

- A PR's `baseRefName` identifies its parent branch. If no open PR has that branch as its head, it is the trunk and the PR is a root.

- Include every branch with a verdict file. Add direct children only for a merge-forward request. Order parents before children using `baseRefName`.

- Siblings (one shared parent) are ordered by PR number, so a re-run walks the same order.

Stop, naming the branches, on any of these:

- A marked branch with no open PR.
- Roots based on two different trunks.

## Preflight, once, before the first checkout

- Record the starting branch, to return to on a clean finish.

- `git worktree list` showing a tree branch checked out in another worktree → stop, since git refuses that checkout.

- Ask every pre-flight question in one ask-me call: §2's questions for every marked finding across every file.

- Start no learn run: learnings reach the learning store through each finding's outcome record, and only `/improve-from-user`'s batch run teaches them.

- Record `git status --porcelain`'s tracked modifications as the **never-stage list**.
  - Never stash them (the stash stack is shared across worktrees) and never discard them.

  - The list binds main and every dispatch prompt alike: stage explicit file paths only, never a directory such as `docs/` that holds a listed file.

  - A listed file that differs between tree branches (`git diff --quiet <first branch> <other branch> -- <files>` exits non-zero for any other branch) → stop, since checkout refuses to carry it.

- Run the repo's documented pre-test setup once (its CLAUDE.md names it, e.g. starting and migrating a test DB).

- Resolve the **gate workflow**: the one whose `on.pull_request.branches` lists the trunk.
  - A workflow with no `branches` filter is never the gate.

  - If no workflow qualifies, skip the CI watch and report why.

- Seed the tasklist per tree branch, in walk order (parent before children, siblings by PR number), replacing §3's one-entry-per-lens rule:
  - `Merge forward <branch>` on a requested merge forward only, then one entry per lens with marked findings on that branch, in §3's lens order.

  - Then `Validate, push, watch CI <branch>`, so the entry is not done before the push it names.

  - One closing `[Reminder]` for §6's report.

- Record each branch's progress in its task `metadata` the moment it happens: pre-merge SHA, branch-start SHA, pushed SHA, CI run id and result.
  - Steps 4 and 6 read their diff ranges back from there.

## Validate

"Validate" below means: each touched workspace's lint, plus its related-tests runner over the changed files (e.g. `jest --findRelatedTests <files>`).

- A changed path no spec covers passes on lint alone.
- A red caused by infrastructure (an unreachable DB, a missing build output) stops with that cause named apart from a failing test.

## Per branch, top-down

Visit parents before children and siblings in PR number order. Each stop below applies only to that branch and its descendants.
Skip the stopped subtree and continue with siblings and other subtrees.

1. `git checkout <branch>`, then `git merge --ff-only origin/<branch>`. A diverged branch stops its subtree.
   - Then run the repo's documented build steps (its CLAUDE.md names them, e.g. a library build and a generated client).

2. Merge forward, only on request (§"Merge forward is opt-in"): each added direct child runs `git merge --no-edit <its parent branch>`.
   - Record HEAD before it as the pre-merge SHA.
   - The parent is at its new head by now, since the walk finished it first.

   - The trunk is never merged into the tree.

   - Any merge failure stops the subtree: first read the conflicting files with `git diff --name-only --diff-filter=U`.

   - Then `git merge --abort` when a merge is in progress.

   - Conflicts are the most common reason for a merge failure. Local changes can also prevent a merge.

3. When the merge touched paths the build steps cover, re-run them.

4. When the merge changed anything, validate `git diff --name-only <pre-merge-sha>..HEAD` through
   [the shared receipt procedure](validation-receipts.md). Failed or unavailable → stop.

5. Apply this branch's marked findings through §3-§5. Stop its subtree if §4.1 reports an unresolved landed fix.
   - When an apply touched paths the build steps cover, re-run them before the next dispatch.

6. Validate `git diff --name-only <branch-start-sha>..HEAD` through the same procedure. Failed or unavailable → stop.

7. Push.
   - Require a clean tree apart from the never-stage list. Stop if a failed apply left changes.

   - Use the fast-forward push form. The human authorized marked-mode pushes without a confirmation.

   - Skip the push when HEAD equals `origin/<branch>`. A rejected push stops the subtree.

8. Watch CI only if step 7 pushed and the PR targets the trunk that triggers the gate workflow. Never watch a PR targeting another branch.
   - Poll `gh run list --workflow <gate file> --commit <pushed sha> --json databaseId --jq '.[0].databaseId'` until it prints an id, timing out after 10 minutes.

   - Then run `gh run watch <id> --exit-status` with `run_in_background`, since a full gate outlives the Bash foreground cap.

   - Wait for that result before step 9. A failed run or a poll timeout stops the subtree.

9. Advance to a higher PR only after all lower unmerged PRs on its ancestry need human action alone. Hold the subtree while agent work remains.

For a direct child added by a merge-forward request with no marked finding, run steps 1-4 and 7-8.
Merge the parent's fixes and push whenever the merge changes HEAD.

## Stop and finish

On any stop, leave no merge in progress, and record the branch, the step, the cause, and for a conflict the conflicting files.

- Keep earlier pushes intact. Leave the stopped branch's descendants untouched and list them as skipped.
- Siblings and other subtrees still run.

When the walk ends with no subtree stopped, `git checkout <starting branch>`.

If any subtree stopped, leave the repo on the last branch checked out. Do not return to the starting branch.

## Report lines

Every finding line names its verdict file, since `quality-gate#N` repeats across files: `quality-gate#N [<lens>] <verdict file> (<file>:<lines>) - ...`.

Add one line per tree branch to §6's report:

```
<branch> (#<pr>) - merged <parent branch> (<sha> | no-op | root | not asked) · <n> applied, <m> skipped · pushed <sha> | nothing to push · CI pass | fail | not run (<reason>)
```

Then one line per stopped subtree, naming the stopped branch, its step, its cause, the conflicting files for a merge conflict, and every skipped descendant:

```
STOPPED <branch> (#<pr>) at <step>: <cause> [conflicts: <files>] · skipped: <descendant branches>
```

List every `[AI!]` tag §"Select the marked findings" ignored, with its file and finding number.

Explain that the next marked run retries each remaining `[AI!]` tag. Deleting the tag drops the finding.
Findings with a `SKIPPED` or `INVALID` line stay excluded until the human deletes that line.
