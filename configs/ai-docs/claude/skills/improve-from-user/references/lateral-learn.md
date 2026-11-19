# Launching a learn run in a lateral session

`address-verdicts`, `address-pr-comments` and `address-ai-comments` read this file by path, each time the human's feedback should teach the rules.

The goal is that the human never repeats a correction: lessons reach the global `CLAUDE.md` and skills while the caller keeps working.

## Launch rules

- Launch by default and never ask.
  - Why: the user set this as a standing rule on 2026-11-03, and the per-item approval in `improve-from-user` step 7, in the new window, is the human's only gate.

- Carry on in the same message as the launch (the apply loop), and never read the window back.
  - Why: waiting would serialize work the user wants in parallel.

- Launch once per run, never once per correction.

- A learn run also never runs in main or in a subagent.
  - Why: `improve-from-user` asks per-item approval and its edits need permission prompts, which only render in a main session, and a separate window keeps its reads out of the caller's context.

## What counts as a correction (address-ai-comments)

- Every marker counts, `AI?` included.
- A run with no marker launches nothing.

## The source

- AI markers (address-ai-comments): write `<scratchpad>/feedback_ai-markers_<ts>.md` in the caller's own scratchpad, the source for feedback-file mode, holding:
  - `Document: <absolute paths of the target files that held the markers>`
  - `Repo: <absolute path of main's repo>`
  - `References:` absolute paths the learn session may open to dig deeper - paths only, never pasted contents, and listing the frozen copies of the target files (see "Code context").
    - Why: pasted contents would grow the caller's context.

  - The items, in `improve-from-user`'s unified item format.
    - **Verbatim** is the human's exact words.
    - **Lesson drawn** is the caller's first draft, which the learn session's step 2 challenges.

- Verdict marks (address-verdicts): write no feedback file; the source is verdict-marks mode over the absolute paths of the verdict files.
  - The prompt carries one `<branch>: <sha>` line per verdict file's branch, per "Code context".
  - The caller launches nothing when any of those files already carries a `[Done]` heading.
  - Why: an earlier run likely mined its marks, so a second launch would propose the same lesson as if the human had repeated it.
- PR comments (address-pr-comments): write no feedback file; the source is PR-comments mode over the repo-qualified PR `<owner>/<repo>#<n>`, using step 2's `OWNER_REPO`.
  - Why: the learn session runs in `~/unix-utils`, so a bare PR number would resolve against the wrong repo.

## Code context

The learn session reads code, so it needs the code the feedback was about. Each caller keeps editing after the launch, so the live tree shows the after-state, or another repo.

- **Freeze before the first edit.** The caller freezes the code the feedback is about at launch, before its own first edit.
  - The prompt points the learn session at the frozen copy.

- **Always:** `Repo: <absolute path of main's repo>`.

- **Committed code** (address-pr-comments, address-verdicts' branch-backed findings): `Snapshot: <sha>` from `git -C <repo> rev-parse HEAD` at launch.
  - address-verdicts' stack mode spans several branches, so it gives one `<branch>: <sha>` line per verdict file's branch, from `git -C <repo> rev-parse <branch>`.

  - The learn session reads with `git -C <repo> show <sha>:<path>`, and reads a diff with `git -C <repo> diff <base>...<sha>` when an item needs it.

- **Files edited in place**: `cp` each one into `<caller scratchpad>/learn-snapshot_<slug>_<N>/`, keeping its repo-relative path.
  - address-ai-comments: the files holding AI markers.
  - address-verdicts: the findings in a section with no branch.

  - List the copies under `References:`.
  - Copy whether or not the file is committed: these callers edit or strip before any commit, so the copy is the only before-state.

- **The learn session reads code only from the frozen copy, never from the live tree.**
  - Why: the caller is still editing.

- Keep paths only, never pasted contents: the prompt and the feedback file carry paths and never code.

## The launch

Write a prompt file in the caller's own scratchpad, then run:

```bash
~/.claude/skills/lateral-session/scripts/lateral-session.sh ~/unix-utils <prompt-file>
```

- The repo dir is always `~/unix-utils`.
  - Why: the user wants the lessons in the global `CLAUDE.md` and global skills.

- The prompt file says to run `/improve-from-user feedback in <absolute feedback file>`.
  - For PR comments it says `/improve-from-user PR <owner>/<repo>#<n>` instead.
  - For verdict marks it says `/improve-from-user verdict marks on <absolute paths>` instead.

- It also carries the `Repo:` and `Snapshot:` lines (or `<branch>: <sha>` lines), or names the feedback file that holds them.

- It also says the human decides in that window which proposals to apply.
- It also says a lesson fitting only the work repo is listed with that repo's name and not written.

- When main's own repo is `~/unix-utils`, the prompt also carries `lateral-session`'s worktree lines (own worktree, merge back, remove it).
  - Why: main may check out or commit in that tree while the learn session edits it.

## Launch refused

- When `lateral-session.sh` exits 2 (for example, not inside tmux), tell the user in one line with the exact command to run later from `~/unix-utils`, and carry on.

- Never fall back to running `improve-from-user` in main.
  - Why: its reads would land in main's context.
