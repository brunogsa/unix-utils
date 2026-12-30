---
name: commit-standards
description: "Use when a change passes checks and is ready to commit, when planning or drafting commits, running Git commit, push or checkout, or responding to a Git guard rejection."
user-invocable: false
instructions-budget: 13
---

# Commit standards

These rules apply to every Git commit.

Open [`references/guarded-git-forms.md`](references/guarded-git-forms.md) before the first guarded command other than `commit` in a task and whenever the guard blocks a command.

For a blocked command, look up its [allowed alternatives](references/guard-rejections.md).

See [commit message arguments](references/guarded-git-forms.md#commit-message-arguments) when the message contains shell metacharacters or you are considering a message file.

## What belongs in each commit

### One logical change per commit

- [Instruction] Split unrelated changes into small commits, each with one purpose.
  - [Why] Reviewers can then check and revert each change without undoing unrelated work.

- [Instruction] Keep each commit buildable when the project has a build step.
  - [Why] A broken build can prevent a rollback or make a revision impossible to test during `git bisect`.

- [Instruction] When moving code, commit the move, all caller updates and removal of the old code together.
  - [Why] A partial migration can leave callers pointing to missing code.

- [Instruction] Outside test-driven development (TDD), commit related code, tests, documentation and infrastructure as code (IaC) together.
  - [Why] Reviewers need the tests and documentation alongside the code to verify the change.

- [Instruction] For TDD, commit failing tests with RED evidence, then the passing implementation, documentation and IaC. Only the [temporary regression check](../test-driven-development/SKILL.md) can replace a test commit with independent approval.
  - [Why] The RED commit shows that the test detected the missing behavior.

### Refactors and overlapping edits

- [Instruction] Commit refactors separately. Preserve behavior and keep previously passing tests green.
  - [Why] Structural edits can hide a behavior change during review.

- [Instruction] **Use `git-hunk` to stage overlapping changes separately. Never edit code to split commits. Preserve the reviewed content byte for byte.**
  - [Why] Editing to stage selectively risks altering the code under review and breaks the audit trail.

  - [Example] When separate tasks share a hunk, use `git-hunk stage <id> -l <lines>` to select the lines for the current task without editing tested files.

- [Example]
```bash
git-hunk list --json           # list hunks with ids
git-hunk show <id>             # inspect a hunk before staging
```

## Message format

- [Instruction] Keep the body brief. Explain why the change was needed and any transition or constraint the diff leaves unclear.
  - [Why] The diff alone may leave future maintainers guessing why the old behavior had to change.

- [Instruction] Write an imperative Conventional Commits subject (`type(scope): subject`) of at most 64 characters.
  - [Why] Tools can group commits and generate changelogs, and readers can scan a one-line log.

- [Example]
```bash
git commit -q -m "fix(sync): skip schools without a CNPJ" -m "A school with no CNPJ failed the whole batch, so one bad record blocked every other school.

Existing records may lack a CNPJ until the backfill finishes." -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

## How to commit

- [Instruction] Inspect once with separate `git status` and `git diff` calls. Choose the commit procedure below.
  - [Why] Repeated inspections add time and context to every small commit.
  - [Example] Don't inspect `git log` or prior commits to learn the style. The format here applies across all repos.

- [Instruction] When comments or docstrings need review, follow [Isolated review](#isolated-review) even with an empty index. Use the same procedure when another session has staged changes.
  - [Why] A reviewer who reads an empty index cannot check additions. Another session can also change the index between review and commit.

- [Instruction] For changes that need neither comment review nor isolation, run all staging steps and the commit in one uninterrupted chain as soon as checks pass.
  - [Why] Another session could commit your staged files between calls.

- [Example]
```bash
# Start each staging chain with git diff --cached --quiet.
# If changes are already staged, it exits 1 and stops the chain.
# Follow the isolated review procedure below.
git diff --cached --quiet && git add configs/foo.txt && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# Use git-hunk instead of git add to stage one hunk.
# Passing a path to git commit would include every change in that file.
git diff --cached --quiet && git-hunk stage a1b2c3 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# Join staging steps with && to combine whole files and selected lines.
# Each git-hunk stage command with -l accepts one hunk.
git diff --cached --quiet && git add configs/foo.py && git-hunk stage a1b2c3 -l 4-11 && git-hunk stage d4e5f6 -l 2,5 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

### Isolated review

- [Instruction] Leave other sessions' selections staged. Use a separate worktree or pause this commit if ownership is unclear, files overlap or you own only some hunks.
  - [Why] Unstaging loses another session's selection. Naming paths in `git commit` can include edits the reviewer never saw.

- [Instruction] For whole files you own outside the staged selection, run [commit-owned.py](scripts/commit-owned.py) from the worktree root. Follow the review steps below.
  - [Why] The helper pins the parent and tree, runs Git hooks in isolation and checks the result before updating the branch and your index entries.

1. Run `python3 ~/unix-utils/configs/agents-cli/skills/commit-standards/scripts/commit-owned.py inspect -- PATH...` with literal repository-relative files.

2. Run every check against the returned `parent` and `tree`. For added comments or docstrings, give `comment-gatekeeper` the absolute repo path and both IDs. Require `ALLOW` for that exact pair.

3. Review `git diff --no-renames PARENT TREE`. Stop on an empty diff, a failed check or a mismatch.

4. After approval, use the reviewed values and files. Add any body with `-m` before the trailer.

   ```bash
   python3 ~/unix-utils/configs/agents-cli/skills/commit-standards/scripts/commit-owned.py commit --parent PARENT --tree TREE -m SUBJECT -m TRAILER -- PATH...
   ```

5. Remove only the temporary index file returned by inspection, even on refusal. Repeat inspection if the parent, paths, modes or content change.

6. Pause this commit or use a separate worktree if a check needs partial hunks, ownership is unclear or the guard blocks a required check.

## Guarded Git commands

The guard checks explicit `git` and `git-hunk` calls. It rejects command chains except for the stage-and-commit sequence above.
