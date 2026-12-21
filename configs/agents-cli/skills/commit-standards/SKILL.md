---
name: commit-standards
description: "Use when a change passes checks and is ready to commit, when planning or drafting commits, running Git commit, push or checkout, or responding to a Git guard rejection."
user-invocable: false
instructions-budget: 14
---

# Commit Standards

These rules apply to every Git commit. Each instruction includes its rationale. Fenced examples start at the left margin.

Open [`references/guarded-git-forms.md`](references/guarded-git-forms.md) before the first guarded command other than `commit` in a task and whenever the guard blocks a command.

For a blocked command, look up its [allowed alternatives](references/guard-rejections.md).

See [commit message arguments](references/guarded-git-forms.md#commit-message-arguments) when the message contains shell metacharacters or you are considering a message file.

## Commit decomposition

### One logical change per commit

- [Instruction] Split unrelated changes into small commits, each with one purpose.
  - [Why] Reviewers can then check and revert each change without undoing unrelated work.

- [Instruction] Keep each commit buildable when the project has a build step.
  - [Why] A broken build can prevent a rollback or make a revision impossible to test during `git bisect`.

- [Instruction] When moving code, commit the move, all caller updates and removal of the old code together.
  - [Why] A partial migration can leave callers pointing to missing code.

- [Instruction] Require passing tests for the whole PR at the final repo-green check. Never require them for each commit along the way.
  - [Why] Reviewers need to see the order of work, including the TDD RED commit where tests fail by design.

- [Instruction] Never introduce a temporary change that another PR in the stack removes. Move the later change into the earlier PR.
  - [Why] Each PR can merge alone, so temporary code may run in production for weeks.
  - [Example] If PR 6 makes PR 3's optional `routing?` parameter mandatory and removes its guard, require it in PR 3. Callers that don't use it skip the base class.

- [Instruction] **Commit the related tests, code, documentation and infrastructure as code (IaC) together.**
  - [Why] Reviewers need the tests and documentation alongside the code to verify its behavior.
  - [Example] TDD is an exception. Commit the tests and evidence that they fail (RED) before committing the code, docs and IaC (GREEN).

### Refactor isolation & hunk-splitting

- [Instruction] Limit refactoring commits to structural changes such as renaming or extracting code. Tests that passed before must still pass.
  - [Why] Reviewers can miss a change in behavior among routine edits.

  - [Example] A migration that moves code, updates references and deletes the original belongs in one refactor commit.

- [Instruction] If a metric exceeds its limit, fix it in a separate structure-only commit before changing behavior.
  - [Why] Reviewers can check structure separately, and the behavior change starts with code under the limit.

  - [Example] `buildReport` has a CRAP score of 42, above the limit of 16. Split the function in its own commit before changing its behavior.

- [Instruction] **Use `git-hunk` to stage overlapping changes separately. Never edit code to split commits. Preserve the reviewed content byte for byte.**
  - [Why] Editing to stage selectively risks altering the code under review and breaks the audit trail.

  - [Example] Deleting and restoring tests between commits leaves an untested file. When TDD units share a hunk, include `git-hunk stage <id> -l <lines>` in each unit’s commit chain.

- [Example]
```bash
git-hunk list --json           # list hunks with ids
git-hunk show <id>             # inspect a hunk before staging
```

## Message format

- [Instruction] Keep the body brief. Explain why the change was needed and any transition or constraint the diff leaves unclear.
  - [Why] A future maintainer can see what changed in the code and still miss why the old behavior had to change.

- [Instruction] Write an imperative Conventional Commits subject (`type(scope): subject`) of at most 64 characters.
  - [Why] Tools can group commits and generate changelogs, and readers can scan a one-line log.

- [Example]
```bash
git commit -q -m "fix(sync): skip schools without a CNPJ" -m "A school with no CNPJ failed the whole batch, so one bad record blocked every other school.

Existing records may lack a CNPJ until the backfill finishes." -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

## How to commit

- [Instruction] Inspect once with separate `git status` and `git diff` calls, then run the stage-and-commit chain.
  - [Why] Repeated inspections add time and context to every small commit.
  - [Example] Don’t inspect `git log` or prior commits to learn the style. The format here applies across all repos.

- [Instruction] Before reading the Git index and acting on it, confirm that you own the current staged changes or abort.
  - [Why] Sessions share the index, so another session can change it between the read and the action.

- [Instruction] As soon as checks pass, commit without asking. Run all staging steps, including `git-hunk stage <id>`, and the commit in one uninterrupted chain.
  - [Why] Another session could commit your staged files between calls.

- [Example]
```bash
# The git guard allows only this chain shape. git diff --cached --quiet exits 1 when
# anyone's files are already staged, so the chain stops before it stages anything:
# then follow the stale-index rule below: wait 4 seconds, unstage, run the chain again.
git diff --cached --quiet && git add configs/foo.txt && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# A hunk-level commit puts git-hunk in place of git add, inside the same chain -
# `git commit <path>` would recommit the path's whole working-tree version and
# silently undo the split:
git diff --cached --quiet && git-hunk stage a1b2c3 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# One commit that needs whole files plus some lines of another hunk joins several
# staging steps with &&, each one git add <paths> or git-hunk stage - git-hunk's
# -l takes exactly one hunk, so each partial hunk gets its own step:
git diff --cached --quiet && git add configs/foo.py && git-hunk stage a1b2c3 -l 4-11 && git-hunk stage d4e5f6 -l 2,5 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

- [Instruction] If files you didn't stage stop the chain, wait 4 seconds. Run `git restore --staged <those paths>` for any still staged, then retry the chain.
  - [Why] Sessions can wait for each other indefinitely. Unstaging preserves edits so the owner can stage them again.

- [Example] Wait with a standalone background `sleep 4` when Claude Code blocks foreground sleep. Then run `git diff --cached --name-only` in its own call.

- [Example] For each path still staged after the wait, run a separate `git restore --staged <path>` command.

## Guarded git commands

The guard checks explicit `git` and `git-hunk` calls. It rejects command chains except for the stage-and-commit sequence above.
