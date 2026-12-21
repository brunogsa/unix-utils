
## Blocked, and what to run instead

The guard prevents lost work, protects other sessions' staged files and blocks pushes to protected branches.

| Blocked form | Run instead |
| --- | --- |
| A commit message built with shell substitution | Use separate `-m` flags. Put line breaks inside one `-m` for a multiline body. Single-quote a `-m` containing a literal `$` or backtick to prevent shell expansion. |
| `git commit -F - <<'EOF' ...` | `-m` flags |
| `cd /repo && git commit ...`, `W=/repo; git -C $W ...` | `git -C /repo commit ...` with the literal path |
| `git add f && git commit ...` | The chain, starting with `git diff --cached --quiet` |
| Broad `git add` (`-A`, `.`, root), chained or not | Named paths |
| `git-hunk stage` in a chain where `-C <dir>` targets another repo or worktree | Run inside `<dir>` without `-C`. If the subagent returns to the main repo, stage whole files with `git add <paths>` or leave line staging to a session in that worktree. |
| An unquoted `*`, `?`, `[` or `{` in any guarded command or chain step, e.g. `git add configs/*`, `-l {1,2}`, `git push origin {feat/a,main}`, `git reset -- configs/*` | Literal paths and hunk ids, or a quoted pattern such as `--include-matching "foo*"` |
| `git commit -a`, `--amend`, `--no-edit`, a pathspec before `--` | A new commit on named paths through the chain, or `git commit -m ... -- <paths>` |
| `git commit -m ... --` with no path, or a `.`, `:/`, glob or outside path after `--` | `git commit -m ... -- <named paths>` |
| `git commit -m ... -- <paths>` names an ignored runtime file or a `#!` script without execute permission | Exclude the runtime file. Run `chmod +x` on the script first. The same checks apply as for `git add` in a chain. |
| A chain whose `git commit` names paths after `--` | The chain's commit with no paths, since its staging steps already pick the files |
| `git commit --no-verify`, `--no-gpg-sign` | Never use these through the guard. If the user requests either option, tell them to run it themselves. |
| `git commit --trailer "Gate: metrics"` | A `Gate: metrics` line directly above the `Co-Authored-By` line, inside the last `-m` |
| Subject over 64 characters | A shorter subject, with the detail in the body |
| No `Co-Authored-By: Claude ...` as the last `-m` | Add it |
| `git ... 2>&1 \| tail`, `> file`, `; git ...`, `git status && git push ...` | Run the command alone. For slow commands, save the tool output and exit status separately in the scratchpad before filtering. Report any truncation. |
| `X=$(git branch --show-current)`, `date "+$(git branch ...)"` | Run `git branch --show-current` alone, then write its output literally into the next command |
| `git push`, `git push -u origin HEAD`, `git push origin main` | The [explicit feature-branch push form](guarded-git-forms.md#push) |
| `git push --force`, a bare `--force-with-lease`, `--force-if-includes`, `+branch` | An [explicit lease pinned to the reviewed remote commit](guarded-git-forms.md#push) for an authorized rewrite |
| A short refspec or non-branch destination | Use the [explicit feature-branch push form](guarded-git-forms.md#push) |
| `git push origin feat/a feat/b` | One push per branch |
| `git reset --hard`, any other reset option | Use `--soft` or `--mixed`. To discard changes to one path, use `git restore <path>`. |
| `git clean -f`, `-fd` | `git clean -nd` to list, then `rm` the named files |
| `git checkout .`, `git checkout -- .`, `-B`, `--no-track` | Named paths or `-b <branch> [<start>]` |
| `git checkout <name>` when `<name>` is also a file here | `git switch <branch>` or `git restore <file>` |
| `git checkout a && git merge b` | Two separate calls |
| `git restore .`, `--source=` | Named paths |
| `git branch -D`, `-m` | Use `git branch -d`. Ask the user before dropping an unmerged branch. |
| `git worktree remove --force` | Use plain `git worktree remove`. Ask the user if the worktree has uncommitted changes. |
| `git -c key=value ...`, `GIT_CONFIG` overrides | Plain `git` with no config override |
| Standalone `git-hunk stage` or `git-hunk commit` | The guarded commit chain with a `git-hunk stage` step |
