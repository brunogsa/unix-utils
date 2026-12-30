# Tasks in Codex

The CLI uses `CODEX_THREAD_ID` to find `~/.codex/tasks/<thread-id>/tasklist.md`. This file survives restarts.

If that file is missing, the CLI imports the session’s trusted tasklist from the old location in its temporary scratchpad when you access the list.

- Change the tasklist only through `python3 ~/unix-utils/configs/agents-cli/scripts/run-tasklist.py`, never by editing `tasklist.md` by hand.
  - Hand edits broke the format in 94 sampled files. 22 lacked `###` headings and 73 headings lacked `[#id]`.

  - Example. These commands use `T=~/unix-utils/configs/agents-cli/scripts/run-tasklist.py`.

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

- Use `drop` only for a task that should leave no trace, and `cancel` for one decided against.
  - `drop` deletes the entry and its `Blocked by` links. `cancel` keeps it and the HUD counts it as done.

- Never reuse a task id, even after `drop`.
  - Notes and commits cite ids, so a reused id points them at the wrong task.

- Read the list of open tasks each change prints. Skip the extra `list` call.
  - The printed list already reflects the change.

- When the user says "add to tasklist", queue the work and do it this session as soon as prerequisites allow, unless the user explicitly defers it.
  - The user can queue dependent work without asking again when it becomes runnable.

- On request, use `open-in-tmux` with the `path` output to show the full tasklist file in a side pane.
  - The HUD preview leaves details and past work in the file.

- After compaction or resume, start with the restored checkpoint, active tasks, direct blockers and first ready task per active pull request.
  - The hook groups tasks by title prefix such as `PR-7`. Tasks without a prefix share one queue.

  - Use `python3 $T list` for the full list when you need other work or dependencies. The recovery hook leaves the complete tasklist on disk.
