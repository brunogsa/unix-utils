# Offload under Codex

Read when running under Codex. The session tasklist is the scratchpad `tasklist.md` that `~/unix-utils/configs/ai-docs/agents-cli/scripts/run-tasklist.py` manages; the backlog file is a different file, and `run-tasklist.py` never touches it.

- **List tasks**: `run-tasklist.py list`. Each line reads `#<id> [<status>] [<category>] <title>`, with a `blocked by #<id>[, #<id>...]` suffix when the task has blockers.

- **Read a task**: the session tasklist stores no description field.

  - Use the task's completion condition as the description when the task has one, read from the file `run-tasklist.py path` prints. Otherwise repeat the title.

  - Take blockers from step 1's `list` line.

- **Delete a task**: `run-tasklist.py drop <id>`. It also removes the id from every other task's Blocked by.

  - A non-zero exit is a failed delete; report it with the command's stderr.
