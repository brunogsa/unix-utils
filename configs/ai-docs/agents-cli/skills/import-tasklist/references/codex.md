# Import under Codex

Read when running under Codex. The session tasklist is the scratchpad `tasklist.md` that `~/unix-utils/configs/ai-docs/agents-cli/scripts/run-tasklist.py` manages, following [track-session-tasks](../../track-session-tasks/SKILL.md). The backlog file is a different file, and `run-tasklist.py` never touches it.

- **Create a task**: `run-tasklist.py add --category <category> --title <title> --completion <description>`. It prints `added #<id>`.

  - The session tasklist has no description field, so the description goes into the completion condition.

  - `run-tasklist.py` assigns its own ids and writes the `[#<id>][<category>]` subject itself, so steps 4-5's local-id subject and fold-in do not apply. Track the printed id per entry.

- **Update a task**: `run-tasklist.py start <id>` for an `in_progress` entry, and `run-tasklist.py block <id> --by <blocker-id>` for a resolved dependency.

- **List tasks**: `run-tasklist.py list`. Each line reads `#<id> [<status>] [<category>] <title>`, so the bare title is the text after the category.

- **Failure**: every command exits non-zero on failure (exit 2 for an unknown id). Treat a failed `add` as step 6's failed create, and a failed `start` as its failed update.
