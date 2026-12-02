---
name: capture-review-results
description: Capture completed reviews for learning batches and usage audits. Updates the existing counts, pointers, run values and learning stores and reports missing sources.
user-invocable: false
---

# Capture review results

Run `python3 ~/unix-utils/configs/ai-docs/agents-cli/lib/review/scripts/capture-review-measures.py`.
The runner reads the configured repositories, GitHub, and local session transcripts.
It resumes from the stored source pointers and returns its completeness message.
Pass that output and exit status back to the caller. An exit of 1 reports an
incomplete capture; keep its successful sources and name the missing ones.
