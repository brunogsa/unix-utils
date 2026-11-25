# Intent sources and plan rules

Read this from §3, right after `re-review.md` picks full or diff-only, before any leg starts. It reads what the PR was meant to do, then sets which plan-rule findings the `auto-review` leg raises.

## 1. Read every intent source the PR has

The sources are the spec, the plan entry covering this PR, the PR title, the description's `## Context` section, the linked ticket and the PR's place in its stack. A re-review reads them again, the same as a first review.

- A spec or plan that §2 did not resolve is skipped, and the run reads the rest.
  - A quick fix with neither still reads its title, description and ticket, and writes its verdict.

- A PR that names no ticket skips the ticket source, and the run continues.

- With `--intent-dir <dir>`, read the `.md` files in that dir as the ticket and intent sources, except `broken-refs.md`, and fetch nothing: skip the extraction and the fetch table below.
  - Why: a second fetch doubles tracker calls, and its failure could disagree with the first; the dir's fetch already ran and settled its own failures.

- Without it, extract the ticket the way the `auto-review` leg extracts issue references, or take the `--issue` ref when given.

- With no open PR, the title, description and stack position do not exist; read the rest.

Settle a named ticket's fetch by its result:

| Result | Run |
|---|---|
| Fetched | continue |
| The tracker reports not found | counts as no ticket; the verdict gets a broken-reference finding and the run continues |
| 401 or 403 | stop the run, never read as not found |
| 5xx | retry once; a second failure stops the run |
| Any other failure | stop the run |

A stopped run:
- Exits non-zero, with a verdict naming the failed fetch.

- Starts no leg and raises no leg-failure finding, because no leg ran.

- Posts nothing on GitHub from `/pr-review`, the guide comment included.

- Leaves the PR description unrefreshed on the developer's own branch.

Why: a verdict written without the ticket would judge the PR against an intent the run never read, and read as a clean pass.

## 2. Give the legs the intent

Pass the `auto-review` leg the text of each source it read, so spec and ticket conformance judge the real intent.

## 3. Plan rules the `auto-review` leg applies

Tell the leg these rules. Each finding is tagged `[auto-review]` like the rest of its output.

- **Plan drift**: a PR that adds work its plan entry's deliverable does not name, or whose description lacks the revert steps the entry states, gets one finding for each.

- **Branch with no plan entry**: review it as a plan-less PR.

- **Self-contained**: a PR usable only after a later PR gets a finding, unless its plan entry names an accepted exception.
  - Example exception: a PR that only defines a contract, so each team can code over mocks.

  - An entry naming an exception the PR does not fit, such as a contract PR that also ships a feature, gets a finding saying the exception does not fit.

- **Plan-less PR** (no plan, or an entry with no revert or flag fields):
  - Raise the finding that poses whether the PR is self-contained.

  - Raise a revert finding only when the revert steps create-pr derived from the diff are missing, drift from the diff, or cannot be derived.

  - A missing field in the plan is never plan drift.

  - Raise the finding that poses whether it ships behind a flag or a smaller first step only when the tier rates it Medium or High.

Why: the plan-less rules judge the PR on what the diff shows, so an old plan with fewer fields never turns its own gap into a finding.
