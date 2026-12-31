# Backlog entries

A Markdown backlog holds unfinished tasks between sessions. Each entry has a local ID. Live session tasks have their own IDs and headings.

## Entry layout

Use one blank line between fields. Only the header and description are required.

```
### <local-id>. [<category>] <title>

**Status**: in_progress

**Depends on**: <title>[; <title>...]

**Description**: <description body>
```

## Entry boundaries and fields

- Only a line starting with exactly `### `, digits, `. ` and `[` starts an entry. Blank lines inside a description belong to the description.

- The category and title match the original subject. The header omits session IDs.

- Only an active task has a status line. Write exactly `**Status**: in_progress`. Omit the line for pending tasks.

- Omit the dependency line when there are no blockers. Otherwise join the blocking titles without categories using `; `. Titles survive renumbering.

- Start the description immediately after the label and space. Preserve every line without adding indentation.

- Never rewrite the ```` ```text ```` fence under `**Source notes**:` in a description, even when merging entries. It holds verbatim source notes. Copy it byte for byte.

- End each entry with one blank line, including the final entry. Removing this separator restores the description byte for byte.

- Each appended batch starts at 1, so local IDs can repeat until cleanup. After cleanup they increase from 1 in file order.
