# Personal format flow overview

Run the applicable formatting fixers on files changed in the working tree and report each file’s outcome. The [owning skill](../SKILL.md) defines the procedure.

Numbered comments link the pseudo-code steps to their diagram nodes.

## Glossary

- **Agent-pinned** - Each fixer uses its configured model.

- **Changed paths** - The union of tracked files modified since Git HEAD and untracked files outside ignore rules.

- **File outcomes** - Fixed, not reached, failed, or skipped because the path was deleted.

- **Fixer batches** - Markdown goes to the Markdown fixer. TypeScript, JavaScript, shell, and Python go to the comment fixer.

- **Foreground** - The workflow waits for the fixer results before it reports.

- **Parallel (∥) and serial** - Run both fixers concurrently when both batches have files. A single applicable fixer runs alone.

## Flowchart

### Classify changed files and dispatch the applicable fixers

```mermaid
flowchart TD
  n1(["1. /personal-format or a request to clean up comments or Markdown"]):::start
  n2["2. Step 1 · Union modified tracked files and untracked files"]:::hook
  n3{"3. Step 2 · Is the union empty?"}
  n3a(["3a. Report nothing to check"])
  n4["4. Step 3 · Classify by extension and silently skip unsupported files"]
  n5["5. Step 4 · Exclude deleted files and record them for the report"]
  n6{"6. Step 5 · Which fixer batches have files?"}
  n6a["6a. comment-format-fixer + markdown-standards-fixer · agent-pinned · foreground · ∥"]:::dispatch
  n6b["6b. Dispatch the one applicable fixer · agent-pinned · foreground · serial"]:::dispatch
  n7(["7. Step 6 · Report each file individually without retrying failed fixers"])

  n1 --> n2 --> n3
  n3 -->|"Yes"| n3a
  n3 -->|"No"| n4 --> n5 --> n6
  n6 -->|"Both"| n6a --> n7
  n6 -->|"One"| n6b --> n7
  n6 -->|"Neither"| n7

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names represent workflow actions. They are illustrative and cannot run.

```python
def personal_format():                                                # 1 ·
    paths = modified_tracked_paths() | untracked_nonignored_paths()     # 2 · Step 1
    if not paths:                                                      # 3 · Step 2
        return report_nothing_to_check()                               # 3a ·

    batches = classify_by_extension_ignoring_unsupported(paths)         # 4 · Step 3
    batches, deleted = exclude_deleted_paths(batches)                  # 5 · Step 4
    eligible = nonempty_batches(batches)                               # 6 · Step 5
    results = []
    if len(eligible) == 2:
        results = run_comment_and_markdown_fixers_in_parallel(eligible) # 6a ·
    elif eligible:
        results = run_only_applicable_fixer(eligible[0])                # 6b ·

    return report_file_outcomes_without_retry(results, deleted)        # 7 · Step 6
```
