---
name: collect-review-intent
description: Collect the PR, parent and ticket sources for a code review. Writes fetched Markdown and availability receipts to the supplied intent directory.
user-invocable: false
---

# Collect review intent

Accept PR text, parent PRs, explicit ticket references and a fresh output directory. If the caller supplies a prepared intent directory, validate and return its saved sources without fetching them again.

Build a JSON manifest. Give the `pr` object a title, body and optional branch. List linked `tickets` as tracker/key pairs.

Each optional `parents` entry accepts the same PR fields and its own tickets.

Extract ticket references from free text with the [issue extractor](scripts/extract-issue-refs.py).

Run the [context fetcher](scripts/fetch-issue-context.py) with `scripts/fetch-issue-context.py --intent-dir <directory> --manifest <manifest>` with the optional commentable-lines file.

For standalone ticket text, pipe the extracted references to the fetcher and return its Markdown.

When fetching new sources, follow [intent collection](references/intent-fetch.md) to find sources, decide when to fetch more and handle partial failures. Return the directory, the intent the sources support and any unavailable sources or broken references.

Never infer intent from an unavailable ticket.

For maintenance, see the [fetch helpers](scripts/issue_context/) and [tests](scripts/tests/).
