
## Blocked, and what to run instead

Each row's reason is the guard's own: it keeps lost work, a peer's staged files and protected branches safe.

| Blocked form | Run instead |
| --- | --- |
| A commit message built with a shell substitution | Separate `-m` flags, with real line breaks inside one `-m` for a multi-line body; single-quote a `-m` holding a literal `$` or backtick, since double quotes let the shell substitute it |
| `git commit -F - <<'EOF' ...` | `-m` flags |
| `cd /repo && git commit ...`, `W=/repo; git -C $W ...` | `git -C /repo commit ...` with the literal path |
| `git add f && git commit ...` | The chain, starting with `git diff --cached --quiet` |
| Broad `git add` (`-A`, `.`, root), chained or not | Named paths |
| A chain with a `git-hunk stage` step whose `-C <dir>` is another repository than the cwd's, e.g. a worktree named from the main repo | The chain run from inside `<dir>` with no `-C`, or `git add <paths>` for whole files; a subagent whose cwd resets to the main repo cannot line-stage a worktree, so it stages whole files or leaves the split to a session whose cwd is that worktree |
| An unquoted `*`, `?`, `[` or `{` in any guarded command or chain step, e.g. `git add configs/*`, `-l {1,2}`, `git push origin {feat/a,main}`, `git reset -- configs/*` | Literal paths and hunk ids, or a quoted pattern such as `--include-matching "foo*"` |
| `git commit -a`, `--amend`, `--no-edit`, a pathspec before `--` | A new commit on named paths through the chain, or `git commit -m ... -- <paths>` |
| `git commit -m ... --` with no path, or a `.`, `:/`, glob or outside path after `--` | `git commit -m ... -- <named paths>` |
| `git commit -m ... -- <paths>` naming a path in a gitignored runtime folder, or a `#!` script without the execute bit | Leave the runtime file out; `chmod +x` the script first. The form gets the same checks as the chain's `git add` step |
| A chain whose `git commit` names paths after `--` | The chain's commit with no paths, since its staging steps already pick the files |
| `git commit --no-verify`, `--no-gpg-sign` | Never run through the guard; when the user asks for one, tell them to run it themselves |
| `git commit --trailer "Gate: metrics"` | A `Gate: metrics` line directly above the `Co-Authored-By` line, inside the last `-m` |
| Subject over 64 characters | A shorter subject, with the detail in the body |
| No `Co-Authored-By: Claude ...` as the last `-m` | Add it |
| `git ... 2>&1 \| tail`, `> file`, `; git ...`, `git status && git push ...` | The guarded command alone; for a slow command, save its tool output and exit status separately in the scratchpad before filtering; identify any truncation |
| `X=$(git branch --show-current)`, `date "+$(git branch ...)"` | Run `git branch --show-current` alone, then write its output literally into the next command |
| `git push`, `git push -u origin HEAD`, `git push origin main` | The [explicit feature-branch push form](guarded-git-forms.md#push) |
| `git push --force`, a bare `--force-with-lease`, `--force-if-includes`, `+branch` | An [explicit lease pinned to the reviewed remote commit](guarded-git-forms.md#push) for an authorized rewrite |
| A short refspec or non-branch destination | Use the [explicit feature-branch push form](guarded-git-forms.md#push) |
| `git push origin feat/a feat/b` | One push per branch |
| `git reset --hard`, any other reset option | `--soft` or `--mixed`; `git restore <path>` to drop one path's changes |
| `git clean -f`, `-fd` | `git clean -nd` to list, then `rm` the named files |
| `git checkout .`, `git checkout -- .`, `-B`, `--no-track` | Named paths or `-b <branch> [<start>]` |
| `git checkout <name>` when `<name>` is also a file here | `git switch <branch>` or `git restore <file>` |
| `git checkout a && git merge b` | Two separate calls |
| `git restore .`, `--source=` | Named paths |
| `git branch -D`, `-m` | `git branch -d`; ask the user before dropping an unmerged branch |
| `git worktree remove --force` | Plain `git worktree remove`; ask the user when the worktree is dirty |
| `git -c key=value ...`, `GIT_CONFIG` overrides | Plain `git` with no config override |
| Standalone `git-hunk stage` or `git-hunk commit` | The guarded commit chain with a `git-hunk stage` step |
