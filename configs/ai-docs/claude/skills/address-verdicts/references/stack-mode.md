---
# user-approved 2026-11-03: trims bottom out ~1260 words; a split fails because every no-argument run reads all of it
words-budget: 2048
---

# Stack mode - `[AI!]`-marked findings across a branch tree

PR series are trees: a parent branch may have several child PRs. A linear stack is a tree with no fork, so every rule below covers it.

Why each rule holds: [`design-rationale.md`](design-rationale.md).

## Select the marked findings

Read every `verdict_quality-gate_*.md` in CWD - all of them, not the newest per lens.

- Other verdict files are out of scope here: an `[AI!]` or `[AI!: <message>]` in a standalone `verdict_test-sdd_*` or lens file does not fire.
  - A quality-gate run writes no `verdict_test-sdd_*` in CWD: its test-sdd findings sit in the merged quality-gate file as `[test-sdd]` entries, where marks do fire.
  - List each such ignored tag in §6's report, so the human knows it never ran.

  - Name such a finding through an explicit list instead, which runs on the current branch only.

- List each file's marked findings fence-aware, since a finding may quote a heading inside a code fence; it also leaves out findings that carry a `SKIPPED` or `INVALID` line:

```bash
awk '/^[[:space:]]*[`][`][`]/{f=!f; next} f{next} /^##+ /{if(h!=""&&!k)print h; h=""; k=0} /^### [0-9]+\. \[AI!([: ][^]]*)?\]/{h=$0} /^SKIPPED \(/{k=1} /^INVALID \(/{k=1} END{if(h!=""&&!k)print h}' <file>
```

- No marked finding in any file → stop: nothing is marked; tag a heading `### N. [AI!][...]` first.
- Two files reviewing the same branch → work both, since the human marked both.

## Scouts files

Also read every `verdict_scouts*.md` in CWD, with the same `[AI!]` heading test as above. Its findings use `### N. [AI!...]<farol> [<Severity>][scout #id] <target>`, where the farol and severity are 🔴 `[Important]`, 🟡 `[Recommended]` or 🟢 `[Nit]`, grouped under `## ... \`<branch>\`` section headings.

- The branch a finding applies on is the backticked branch in its enclosing `##` heading, never the file name.
  - Why: one scouts file spans many PRs, so the file name carries no branch.

- A finding whose target is a PR body or title (e.g. "PR #2873 body, line 27") is applied from the live body, with no checkout and no commit.
  - Use `gh api -X PATCH repos/<owner>/<repo>/pulls/<n>`.
  - Why: a PR body lives on GitHub, so a checkout could not reach it.

- A finding in a section with no branch (e.g. "Local planning docs (uncommitted, no branch)") is applied in CWD and left uncommitted.

- Each scouts branch is its own PR, so skip the tree walk and the merge forward from the parent branch.
  - Check out the branch, apply through §3-§5, validate, then push with `git push origin <branch>`, never force.
  - Why: scouts branches are independent PRs, so merging the trunk-ward neighbor in would drag unrelated changes between them.

- After that push, run `gh pr list --base <branch> --state open`: scouts branches can themselves be stacked.
  - For each open child PR, merge the branch up into it, as the tree walk does.
  - Push the child with `git push origin <child branch>`, never force.
  - With no open child, nothing more.

- Quality-gate files keep the tree walk, merge-up, and CI watch in the rest of this file.

## Resolve each file's branch and the tree

Run `git fetch origin` once, first, so every branch check and remote comparison below is fresh.

Read the branch from the file's first line, never its name - the filename turns `/` into `-`, so it cannot be reversed:

```bash
head -1 <file> | sed -nE 's/^# [^:]+: ([^ ]+) vs [^ ]+.*$/\1/p'
```

- Empty output, or a branch `git rev-parse --verify origin/<branch>` rejects → stop, naming the file.

Build the tree from one call, never one `gh pr list`/`gh pr view` per branch:

```bash
gh pr list --state open --json number,headRefName,baseRefName --limit 1000
```

- A result count equal to the limit → stop, since a cut-off list can drop a middle PR and cut a subtree off.

- The parent of a PR's branch is its `baseRefName`; a base that heads no open PR is the trunk, so a PR based on it is a root.

- Walk down from each branch that has a verdict file through `baseRefName` to the trunk, then collect every descendant of it (every PR whose base is a collected head).

- The tree is every branch with a verdict file, its ancestors up to the trunk (so fixes already pushed below it still merge forward), and its descendants.

- Siblings (one shared parent) are ordered by PR number, so a re-run walks the same order.

Stop, naming the branches, on any of these:

- A marked branch with no open PR.
- Roots based on two different trunks.

## Preflight, once, before the first checkout

- Record the starting branch, to return to on a clean finish.

- `git worktree list` showing a tree branch checked out in another worktree → stop, since git refuses that checkout.

- Ask every pre-flight question in one `AskUserQuestion`: §2's questions for every marked finding across every file.

- Launch the learn run before the first checkout, following `~/.claude/skills/improve-from-user/references/lateral-learn.md`: the verdict-marks mode, `/improve-from-user verdict marks on <every verdict_quality-gate_*.md, absolute paths>`.
  - Do not ask and do not wait: carry on with the chain in the same message.

  - Launch nothing when any verdict file already carries a `[Done]` heading, and tell the user so in one line.
    - Why: that file's marks were likely mined by the earlier run, so a second launch would propose the same lesson as if the human had repeated it.

  - One run over every file, so its clustering sees a kind of finding recur across branches.

- Record `git status --porcelain`'s tracked modifications as the **never-stage list**.
  - Never stash them (the stash stack is shared across worktrees) and never discard them.

  - The list binds main and every dispatch prompt alike: stage explicit file paths only, never a directory such as `docs/` that holds a listed file.

  - A listed file that differs between tree branches (`git diff --quiet <first branch> <other branch> -- <files>` exits non-zero for any other branch) → stop, since checkout refuses to carry it.

- Run the repo's documented pre-test setup once (its CLAUDE.md names it, e.g. starting and migrating a test DB).

- Resolve the **gate workflow**: the one whose `on.pull_request.branches` lists the trunk.
  - A workflow with no `branches` filter is never the gate.

  - No such workflow → CI is never watched; say so in the report.

- Seed the TaskList per tree branch, in walk order (parent before children, siblings by PR number), replacing §3's one-entry-per-lens rule:
  - `Merge forward <branch>`, then one entry per lens with marked findings on that branch, in §3's lens order.

  - Then `Validate, push, watch CI <branch>`, so the entry is not done before the push it names.

  - One closing `[Reminder]` for §6's report.

- Record each branch's progress in its task `metadata` the moment it happens: pre-merge SHA, branch-start SHA, pushed SHA, CI run id and result.
  - Steps 4 and 6 read their diff ranges back from there.

## Validate

"Validate" below means: each touched workspace's lint, plus its related-tests runner over the changed files (e.g. `jest --findRelatedTests <files>`).

- A changed path no spec covers passes on lint alone.
- A red caused by infrastructure (an unreachable DB, a missing build output) stops with that cause named apart from a failing test.

## Per branch, top-down

Walk the tree parent before children, siblings by PR number. Every "stop" below stops that branch's subtree (the branch and every descendant), never the walk: skip the subtree and carry on with the siblings and the other subtrees.

1. `git checkout <branch>`, then `git merge --ff-only origin/<branch>`. A diverged branch stops its subtree.
   - Then run the repo's documented build steps (its CLAUDE.md names them, e.g. a library build and a generated client).

2. Merge forward: every branch except a root (one based on the trunk) runs `git merge --no-edit <its parent branch>`, recording HEAD before it as the pre-merge SHA.
   - The parent is at its new head by now, since the walk finished it first.

   - The trunk is never merged into the tree.

   - Any merge failure stops the subtree: first read the conflicting files with `git diff --name-only --diff-filter=U`.

   - Then `git merge --abort` when a merge is in progress.

   - A conflict is the common case; a refusal over local changes is another.

3. When the merge touched paths the build steps cover, re-run them.

4. When the merge changed anything, validate `git diff --name-only <pre-merge-sha>..HEAD`. Red → stop.

5. Apply this branch's marked findings through §3-§5, annotating each lens as it returns.
   - When an apply touched paths the build steps cover, re-run them before the next dispatch.

6. Validate `git diff --name-only <branch-start-sha>..HEAD`. Red → stop.

7. Push.
   - The tree must be clean apart from the never-stage list; a change left by a failed apply → stop.

   - `git push origin <branch>`, never `--force`, and never confirmed in chat: the human authorized marked-mode pushes without a confirmation.

   - Skip it when HEAD equals `origin/<branch>`; a rejection stops the subtree.

8. Watch CI only when step 7 pushed and the PR's base is the trunk the gate workflow triggers on; a PR based on another branch is never watched.
   - Poll `gh run list --workflow <gate file> --commit <pushed sha> --json databaseId --jq '.[0].databaseId'` until it prints an id, timing out after 10 minutes.

   - Then run `gh run watch <id> --exit-status` with `run_in_background`, since a full gate outlives the Bash foreground cap.

   - Wait for that result before step 9. A failed run or a poll timeout stops the subtree.

9. Move to the next branch in walk order.

A branch with no marked finding still runs steps 1-4 and 7-8, so a parent's fixes reach every descendant: the merge brings them in, and the push follows whenever the merge changed HEAD.

## Stop and finish

On any stop, leave no merge in progress, and record the branch, the step, the cause, and for a conflict the conflicting files.

- Branches already pushed stay pushed; the stopped branch's descendants stay untouched and are listed as skipped.
- Siblings and other subtrees still run.

When the walk ends with no subtree stopped, `git checkout <starting branch>`.

When any subtree stopped, never return to the starting branch: leave the repo on the last branch the walk checked out.

## Report lines

Every finding line names its verdict file, since `quality-gate#N` repeats across files: `quality-gate#N [<lens>] <verdict file> (<file>:<lines>) - ...`.

Add one line per tree branch to §6's report:

```
<branch> (#<pr>) - merged <parent branch> (<sha> | no-op | root) · <n> applied, <m> skipped · pushed <sha> | nothing to push · CI pass | fail | not run (<reason>)
```

Then one line per stopped subtree, naming the stopped branch, its step, its cause, the conflicting files for a merge conflict, and every skipped descendant:

```
STOPPED <branch> (#<pr>) at <step>: <cause> [conflicts: <files>] · skipped: <descendant branches>
```

List every `[AI!]` tag §"Select the marked findings" ignored, with its file and finding number.

Then say plainly that every finding still tagged `[AI!]` is retried by the next marked run, and that deleting the tag drops it - except one carrying a `SKIPPED` or `INVALID` line, which stays out until the human deletes that line.
