# Offload under Codex

In Codex, `~/unix-utils/configs/agents-cli/scripts/run-tasklist.py` manages the session's `tasklist.md`. It never touches the separate backlog file.

- **List tasks** with `run-tasklist.py list`. Each line reads `#<id> [<status>] [<category>] <title>`. Tasks with blockers also have `blocked by #<id>[, #<id>...]` at the end.

- **Read a task** from the session tasklist. It has no description field.

  - Read the file at the path `run-tasklist.py path` prints. Use the task's completion condition as its description, or repeat its title if the condition is missing.

  - Take blockers from step 1's `list` line.

- **Delete a task** with `run-tasklist.py drop <id>`. This also removes the ID from every other task's Blocked by list.

  - A non-zero exit means deletion failed. Report the failure with the command's stderr.
