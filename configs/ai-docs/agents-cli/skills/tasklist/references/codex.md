# Tasks in Codex

The CLI resolves the tasklist from `CODEX_THREAD_ID` to `~/.codex/tasks/<thread-id>/tasklist.md`, which survives restarts.

If the durable file is absent, the CLI imports the session's trusted legacy tasklist from its temporary scratchpad when accessed.

- [Instruction] Change the tasklist only through `python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/run-tasklist.py`, never by editing `tasklist.md` by hand.
  - [Why] Hand edits drifted the format in 94 sampled files (22 lacked `###` headings, 73 headings lacked `[#id]`).

  - [Example] Commands, with `T=~/unix-utils/configs/ai-docs/agents-cli/scripts/run-tasklist.py`:

    | Command | Example |
    |---|---|
    | add | `python3 $T add --category Harness --priority Important --title "Enable advisor calls" --completion "advisor test green" --blocked-by 3,4` |
    | start | `python3 $T start 12` |
    | done | `python3 $T done 12` |
    | cancel | `python3 $T cancel 12` |
    | drop | `python3 $T drop 12` |
    | block | `python3 $T block 12 --by 3,4` |
    | edit | `python3 $T edit 12 --title "Enable advisor calls for workers"` |
    | progress | `python3 $T progress --done "8 of 12 suites passed (run log path)" --remaining "Four suites remain" --next "Rerun the two timed-out suites"` |
    | list | `python3 $T list` |
    | validate | `python3 $T validate` |
    | path | `python3 $T path` |

The tasklist shows automatic task counts above the checkpoint, so the checkpoint text can focus on the work itself.

- [Instruction] Use `drop` only for a task that should leave no trace, and `cancel` for one decided against.
  - [Why] `drop` deletes the entry and its `Blocked by` links; `cancel` keeps it, and the HUD counts it as done.

- [Instruction] Never reuse a task id, even after `drop`.
  - [Why] Notes and commits cite ids, so a reused id points them at the wrong task.

- [Instruction] Read the open list each mutation prints instead of running `list` after it.
  - [Why] The printed list already reflects the change.

- [Instruction] Treat "add to tasklist" from the user as a request to queue and execute the work this session as prerequisites clear, unless the user explicitly defers it.
  - [Why] The user can queue dependent work without asking again when it becomes runnable.

- [Instruction] On request, use `open-in-tmux` with the `path` output to show the full tasklist file in a side pane.
  - [Why] The HUD preview leaves details and past work in the file.

- [Instruction] After a compaction or resume, rely on the tasklist and notes the reinject hook adds to context instead of re-reading them.
  - [Why] `hooks/post-codex-session-state-reinject.py` re-injects both at compact and resume.
