---
name: commit-standards
description: "USE PROACTIVELY when planning commit boundaries, drafting a message, running git commit/push/checkout, or after the git guard blocks a git command. Conventional format, one logical change per commit."
user-invocable: false
instructions-budget: 14
---

# Commit Standards

These rules apply to every Git commit. Each instruction includes its rationale. Fenced examples start at the left margin.

## Commit decomposition

### One logical change per commit

- [Instruction] Split unrelated changes into small commits, each with one purpose.
  - [Why] Reviewers can then check and revert each change without undoing unrelated work.

- [Instruction] Ensure every commit builds on its own wherever the language has a build step.
  - [Why] A commit that doesn't build breaks `git bisect` and any rollback that lands on it.
  - [Example] Commit a migration's move, reference updates and deletion together. Separate commits would break the build between steps.

- [Instruction] Require passing tests for the whole PR at the final repo-green gate. Never require them for each commit mid-PR.
  - [Why] Reviewers need to see the implementation order, including a TDD RED commit that fails by design.

- [Instruction] Never introduce a temporary change that another PR in the stack removes. Move the later change into the earlier PR.
  - [Why] Each PR can merge alone, so temporary code may run in production for weeks.
  - [Example] Bad: PR 3 adds an optional `routing?` param that PR 6 makes required, deleting its guard. Good: PR 3 makes it required; non-using consumers skip the base class.

- [Instruction] **Bundle the related tests, code, docs, and IaC for a change into that one commit.**
  - [Why] Reviewers need the tests and documentation alongside the code to verify its behavior.
  - [Example] TDD layer exception: the RED commit (tests, RED proof) lands before the GREEN commit (code, docs, IaC).

### Refactor isolation & hunk-splitting

- [Instruction] Limit refactor commits to structural changes such as renames and extractions. Keep passing tests green.
  - [Why] Reviewers can miss behavior changes mixed into a mechanical diff.

  - [Example] A migration that moves code, updates references and deletes the original belongs in one refactor commit.

- [Instruction] Land an over-limit metric fix as its own structure-only commit, before the behavior change.
  - [Why] Reviewers can check structure separately, and the behavior change starts with code under the limit.

  - [Example] `buildReport` at CRAP 42 against a limit of 16: split it in its own structure-only commit first, then commit the behavior change on top.

- [Instruction] **Use `git-hunk` to stage overlapping changes separately. Never edit code to split commits. Preserve the reviewed content byte for byte.**
  - [Why] Editing to stage selectively risks altering the code under review and breaks the audit trail.

  - [Example] Bad: delete-commit-restore per TDD unit sharing one test-file hunk - the commit holds a test file nobody ran. Good: `git-hunk stage <id> -l <lines>` in each unit's chain.

- [Example]
```bash
git-hunk list --json           # list hunks with ids
git-hunk show <id>             # inspect a hunk before staging
```

## Message format

- [Instruction] Explain why the change matters and why any directive in the commit body applies. Skip details the diff already records.
  - [Why] Later readers can rarely infer the spec or business reason from code alone.

- [Instruction] Write an imperative Conventional Commits subject (`type(scope): subject`) of at most 64 characters.
  - [Why] Tools can group commits and generate changelogs, and readers can scan a one-line log.

- [Example]
```bash
git commit -q -m "fix(sync): skip schools without a CNPJ" -m "A school with no CNPJ failed the whole batch, so one bad record blocked every other school.

A second paragraph goes inside the same quotes." -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

See [commit message arguments](references/guarded-git-forms.md#commit-message-arguments)
when the message contains shell metacharacters or you are considering a message file.

## How to commit

- [Instruction] Inspect once with separate `git status` and `git diff` calls, then run the stage-and-commit chain.
  - [Why] Repeated inspections add time and context to every small commit.
  - [Example] Don't inspect `git log` or prior commits to learn commit style - the format here is authoritative across all repos.

- [Instruction] Before any operation that reads and then acts on the index, confirm you own its current state or abort.
  - [Why] Sessions share the index, so another session can change it between the read and the action.

- [Instruction] Stage and commit in one uninterrupted chain, including any `git-hunk stage <id>` steps. Never split staging and committing across tool calls.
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

- [Instruction] When the chain stops on files you did not stage that are still staged 4 seconds later, run `git restore --staged <those paths>`, then run the chain again.
  - [Why] Waiting can deadlock. Unstaging preserves the owner's edits for restaging.

- [Example] Wait with a standalone background `sleep 4` when Claude Code blocks foreground sleep. Then run `git diff --cached --name-only` in its own call.

- [Example] For each path still staged after the wait, run a separate `git restore --staged <path>` command.

## Guarded git commands

The guard applies to explicit `git` and `git-hunk` invocations. Run each allowed standalone command separately.

Open [`references/guarded-git-forms.md`](references/guarded-git-forms.md) before the first guarded command other than `commit` in a task and whenever the guard blocks a command.
It lists the allowed forms and alternatives for blocked commands.
