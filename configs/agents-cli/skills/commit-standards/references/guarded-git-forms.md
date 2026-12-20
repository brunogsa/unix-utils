# Guarded git forms

The Git guard is a shared Claude Code and Codex PreToolUse hook. It checks literal `git` and `git-hunk` invocations in shell command positions. A shell call without either executable in command position passes this hook.

An explicit invocation outside the allowlist exits 2 and prints the relevant rule.

Read the guard's `FORMS` table and `block(...)` messages for the exact rules; this file is the working summary.

## Why the guard is strict

It protects against lost work, a peer session's staged files, and pushes to protected branches.

Use a standalone call with literal arguments, or use the fixed commit chain. Run a read or search in a separate call when Git output needs filtering.

## Allowed forms

Use `git status`, `diff`, `log`, `show`, `rev-parse`, `rev-list`, `ls-files`, `cat-file`,
`merge-base`, `describe`, `ls-tree`, `for-each-ref`, `show-ref`, `ls-remote`, `check-ref-format`,
and `blame` for inspection. `git symbolic-ref --short HEAD`, read-only `git config`, and
`git remote -v` or `git remote get-url origin` also work. Use `git-hunk list` or `git-hunk show` to inspect hunks.

For a scratch repository, `git init [-q] [-b <branch>] [<absolute directory>]` and `git config [--local] user.name|user.email <value>` also work. No other `git init` option and no other writable `git config` key is allowed, because `--template`, `core.hooksPath` and `alias.*` can run programs.

Common working forms include the following.

```bash
# commit: -m flags, Co-Authored-By as the last -m, subject at most 64 characters
git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Why the change exists." -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# commit of named paths only: commits your own files while another session sharing the tree has files staged,
# since paths after -- commit alone and leave the rest of the index staged; each path must name part of the tree,
# never ., :/, a glob, or a path outside the repository, and a bare trailing -- is blocked;
# git stages these paths itself, so they get the chain's git add checks: no gitignored runtime folder, no #! script lacking +x;
# the form is standalone only, since a chain's commit names no paths
git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" -- configs/foo.txt

# commit chain: the only form that may use &&
git diff --cached --quiet && git add configs/foo.txt && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# commit chain staging only some lines of one hunk: one hunk id, then one of -l <lines>, --include-matching <pat> or --exclude-matching <pat>
git diff --cached --quiet && git-hunk stage 2a70dfa0 -l 4-11 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# commit chain with several staging steps: any mix of git add <paths> and git-hunk stage steps, each joined by &&
git diff --cached --quiet && git add configs/foo.py && git-hunk stage 2a70dfa0 -l 4-11 && git-hunk stage d4e5f6 -l 2,5 && git commit -q -m "fix(sync): skip schools without a CNPJ" -m "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

# git-hunk has no -C and stages in the repository of the shell's cwd, so a chain with a git-hunk step
# runs from inside the repository it commits; -C on its git steps may only name that same repository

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

# update a branch or resolve an in-progress operation
git switch feat/new-branch
git fetch origin
git merge --ff-only origin/master
git rebase origin/master
git cherry-pick -n 0123456789abcdef0123456789abcdef01234567
git stash push -m "save changes" -- configs/foo.txt
git stash pop

# mv: rename or move tracked paths; -f/--force is blocked because it can overwrite an untracked destination
# a source or destination inside .git is blocked: git reports an invalid path but still moves the file there
git mv configs/old.py configs/new.py
git mv configs/a.py configs/b.py configs/archive/

# worktree: add, list, remove, unlock, prune
git worktree add -b feat/new-branch /path/to/worktree HEAD
git worktree list
git worktree remove /path/to/worktree
git worktree unlock /path/to/worktree   # a finished agent's stale lock; then remove it
git worktree prune -n

# another directory: -C is the only global option, and it takes a literal path
git -C /path/to/repo status --short
```

## Commit message arguments

The guard also accepts `-F <file>`. Prefer `-m` to keep the message visible in
the command the reviewer reads and avoid a separate file to write and clean up.

Single-quote any `-m` value containing `$`, a backtick, or `!`.
Inside double quotes, the shell can expand variables, commands, or history
before Git receives the message.

## Push

Use `origin` and one fully qualified feature-branch destination. Add `-u` when setting the upstream.

```bash
git push -u origin refs/heads/feat/example:refs/heads/feat/example
git push origin '0123456789abcdef0123456789abcdef01234567^{commit}:refs/heads/feat/example'
```

For an authorized rewrite, record the reviewed remote tip before rewriting with
`git ls-remote origin refs/heads/feat/example`. Use its full commit ID as the expected value in the lease.
Git rejects the push if the remote moved since that commit was recorded.

```bash
git push --force-with-lease=refs/heads/feat/example:0123456789abcdef0123456789abcdef01234567 \
  origin refs/heads/feat/example:refs/heads/feat/example
```

`main` and `master` are blocked destinations. The `^{commit}` suffix resolves a pinned object ID as a commit,
even if a branch has the same name.

## Blocked, and what to run instead

For a rejected command, match it against `guard-rejections.md` before retrying.
