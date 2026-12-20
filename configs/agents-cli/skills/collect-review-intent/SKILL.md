---
name: collect-review-intent
description: Collect the PR, parent and ticket sources for a code review. Writes fetched Markdown and availability receipts to the supplied intent directory.
user-invocable: false
---

# Collect review intent

Accept PR text, parent PRs, explicit ticket references and a fresh output directory. With a prepared intent directory, validate the saved sources and return them without refetching.

Build a JSON manifest with a `pr` object carrying its title, body and optional branch. Include linked `tickets` as tracker/key pairs. Each optional `parents` entry accepts the same PR fields and its own tickets.

Extract ticket references from free text with `scripts/extract-issue-refs.py`. Run `scripts/fetch-issue-context.py --intent-dir <directory> --manifest <manifest>` with the optional commentable-lines file. For standalone ticket text, pipe the extracted references to the fetcher and return its Markdown.

Use [intent collection](references/intent-fetch.md) for source discovery, conditional follow-ups and partial failures. Return the directory, the supported statement of intent, and any unavailable or broken sources. Never infer intent from an unavailable ticket.
