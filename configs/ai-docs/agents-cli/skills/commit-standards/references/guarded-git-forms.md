# Guarded git forms

The git guard (`configs/ai-docs/agents-cli/hooks/claude-git-guard.py`, a PreToolUse hook on Bash) lets `commit`, `push`, `reset`, `clean`, `checkout`, `restore`, `branch` and `worktree` run only in the forms below.

Anything else exits 2 and prints the rule it broke.

Read the guard's `FORMS` table and `block(...)` messages for the exact rules; this file is the working summary.

## Why the guard is strict

It protects against lost work, a peer session's staged files, and pushes to protected branches.

It cannot inspect a command built at runtime, so it refuses any `$`, backtick or `$( )` in a command that runs a guarded subcommand.

A guarded subcommand therefore runs as a lone command starting with `git`, with at most `-C <dir>` before the subcommand, or as the one fixed commit chain.

## Allowed forms

One example per subcommand, each verified against the guard.

```bash
# commit: -m flags, Co-Authored-By as the last -m, subject at most 64 characters
git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Why the change exists." -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# commit from a message file: write it first with the Write tool, since the guard reads it and refuses a missing file; the attribution is its last paragraph
git commit -q -F /path/to/msg.txt

# commit chain: the only form that may use &&
git diff --cached --quiet && git add configs/foo.txt && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# commit chain staging only some lines of one hunk: one hunk id, then one of -l <lines>, --include-matching <pat> or --exclude-matching <pat>
git diff --cached --quiet && git-hunk stage 2a70dfa0 -l 4-11 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# commit chain with several staging steps: any mix of git add <paths> and git-hunk stage steps, each joined by &&
git diff --cached --quiet && git add configs/foo.py && git-hunk stage 2a70dfa0 -l 4-11 && git-hunk stage d4e5f6 -l 2,5 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# git-hunk has no -C and stages in the repository of the shell's cwd, so a chain with a git-hunk step
# runs from inside the repository it commits; -C on its git steps may only name that same repository

# push: origin plus one plain branch name, never main, master or HEAD
git push -u origin feat/abc-805-blank-business-model
git push --force-with-lease origin feat/abc-805-blank-business-model

# Use the commit expression so a branch named like the SHA cannot shadow it
git push origin '0123456789abcdef0123456789abcdef01234567^{commit}:refs/heads/feat/example'

# reset: --soft or --mixed only
git reset --soft HEAD~1
git reset -q -- configs/foo.txt

# clean: dry run only
git clean -nd

# checkout: a branch, a new branch, or named paths
git checkout feat/new-branch
git checkout -b feat/new-branch origin/master
git checkout HEAD -- configs/foo.txt

# restore: named paths
git restore --staged configs/foo.txt

# branch: list, create, or delete a merged branch
git branch --show-current
git branch feat/new-branch origin/master
git branch -d feat/new-branch

# worktree: add, list, remove, unlock, prune
git worktree add -b feat/new-branch /path/to/worktree origin/master
git worktree list
git worktree remove /path/to/worktree
git worktree unlock /path/to/worktree   # a finished agent's stale lock; then remove it
git worktree prune -n

# another directory: -C is the only global option, and it takes a literal path
git -C /path/to/repo push origin feat/new-branch
```

## Blocked, and what to run instead

For a rejected command, match it against `guard-rejections.md` before retrying.
## Unguarded by design

`git switch -f`, `git stash drop`, `git stash clear`, `git rm -f` and the aliases in `~/.gitconfig` pass the guard.

Passing it does not make one safe: each can lose the same work the guard exists to protect, so never use one as a way around a block.
