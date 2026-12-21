# Backlog entries

A Markdown backlog holds unfinished tasks between sessions. Each entry has a local ID. The live session tasklist has its own IDs and headings.

## Entry layout

Use one blank line between fields. Only the header and description are required.

```
### <local-id>. [<category>] <title>

**Status**: in_progress

**Depends on**: <title>[; <title>...]

**Description**: <description body>
```

## Reading and writing entries

- Only a line starting with exactly `### `, digits, `. ` and `[` starts an entry. Blank lines inside a description belong to the description.

- The category and title come from the session subject ` <id>. [#<returned-id>][<category>] <title>` after removing the leading ` <id>. [#<returned-id>]`.

- Only an active task has a status line. Write exactly `**Status**: in_progress`. Omit the line for pending tasks.

- Omit the dependency line when there are no blockers. Otherwise join the blocking titles without categories using `; `. Titles survive renumbering.

- Start the description immediately after the label and space. Preserve every line without adding indentation.

- End each entry with one blank line, including the final entry. Removing this separator restores the description byte for byte.

- Append new entries after existing ones. Each batch starts at 1, so local IDs can repeat until cleanup. After cleanup they increase from 1 in file order.
