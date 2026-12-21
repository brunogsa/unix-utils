# Import under Codex

Under Codex, `~/unix-utils/configs/agents-cli/scripts/run-tasklist.py` manages the scratchpad `tasklist.md` as the session tasklist. Follow [tasklist](../../tasklist/SKILL.md). The script never touches the separate backlog file.

- **Create a task**: `run-tasklist.py add --category <category> --title <title> --completion <description>`. It prints `added #<id>`.

  - The session tasklist has no description field, so the description goes into the completion condition.

  - `run-tasklist.py` assigns IDs and writes the `[#<id>][<category>]` subject. Skip the local-ID subject and fold-in in steps 4 and 5. Track each entry's printed ID.

- **Update a task**: `run-tasklist.py start <id>` for an `in_progress` entry, and `run-tasklist.py block <id> --by <blocker-id>` for a resolved dependency.

- **List tasks**: `run-tasklist.py list`. Each line reads `#<id> [<status>] [<category>] <title>`, so the bare title is the text after the category.

- **Failure** returns a nonzero exit code. An unknown ID returns 2. In step 6, treat a failed `add` as a failed create and a failed `start` as a failed update.
