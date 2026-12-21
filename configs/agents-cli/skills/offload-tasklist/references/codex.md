# Offload under Codex

Under Codex, `~/unix-utils/configs/agents-cli/scripts/run-tasklist.py` manages the session tasklist in the scratchpad's `tasklist.md`. It never touches the separate backlog file.

- **List tasks**: `run-tasklist.py list`. Each line reads `#<id> [<status>] [<category>] <title>`, with a `blocked by #<id>[, #<id>...]` suffix when the task has blockers.

- **Read a task**: the session tasklist stores no description field.

  - Read the file at the path `run-tasklist.py path` prints. Use the task's completion condition as its description, or repeat its title if the condition is missing.

  - Take blockers from step 1's `list` line.

- **Delete a task**: `run-tasklist.py drop <id>`. It also removes the id from every other task's Blocked by.

  - A non-zero exit means deletion failed. Report the failure with the command's stderr.
