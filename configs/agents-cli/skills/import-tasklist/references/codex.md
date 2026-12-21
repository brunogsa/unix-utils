# Import under Codex

In Codex, `~/unix-utils/configs/agents-cli/scripts/run-tasklist.py` manages the session's `tasklist.md`. Use `run-tasklist.py path` to find it. Follow [tasklist](../../tasklist/SKILL.md). The script never touches the separate backlog file.

- **Create a task** with `run-tasklist.py add --category <category> --title <title> --completion <description>`. It prints `added #<id>`.

  - The session tasklist has no description field, so the description goes into the completion condition.

  - `run-tasklist.py` assigns IDs and writes the `[#<id>][<category>]` subject. Skip building and updating the subject in steps 4 and 5. Record the ID printed for each entry.

- **Update a task** with `run-tasklist.py start <id>` for an `in_progress` entry. Use `run-tasklist.py block <id> --by <blocker-id>` for a resolved dependency.

- **List tasks** with `run-tasklist.py list`. Each line reads `#<id> [<status>] [<category>] <title>`. For blocked tasks, exclude the trailing blocker list when matching titles.

- **Failure** returns a nonzero exit code. An unknown ID returns 2. In step 6, treat a failed `add` as a failed create and a failed `start` as a failed update.
