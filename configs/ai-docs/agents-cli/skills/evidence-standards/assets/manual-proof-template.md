<!--
Template for evidence_<slug>.md in the checkout.

Lifecycle: keep untracked through PR handoff for human review and cleanup.

Format: bold one-liner per check (timestamp + what + outcome marker) plus an indented code block with the smallest verifiable artifact. Avoid screenshots - text artifacts are diff-able and grep-able - unless the agreed proof list holds before and after screenshots or videos of each state. Append-only, grouped by task.
-->

# Manual Tests - Evidences

## Task N: <task title>

- **YYYY-MM-DD HH:MM - Short description of what you checked; observed result.** ✓
  ```
  <smallest verifiable artifact: command output, HTTP response, log line,
  JSON payload, file diff excerpt, browser console output>
  ```

- **YYYY-MM-DD HH:MM - Another check; observed result.** ✓
  ```
  <artifact>
  ```

## Task M: <task title>
- ...
