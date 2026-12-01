# Intent sources and plan rules

Read this from §3, right after `re-review.md` picks full or diff-only, before any leg starts. It reads what the PR was meant to do, then sets which plan-rule findings the `auto-review` leg raises.

## 1. Read every intent source the PR has

The sources are the spec, the plan entry covering this PR, the PR title, the description's `## Context` section, the linked ticket and the PR's place in its stack. A re-review reads them again, the same as a first review.

- A spec or plan that §2 did not resolve is skipped, and the run reads the rest.
  - A quick fix with neither still reads its title, description and ticket, and writes its verdict.

- A PR that names no ticket skips the ticket source, and the run continues.

- With `--intent-dir <dir>`, read the saved `.md` sources, `failed-sources.json`, and `broken-refs.md` from that directory. The latter two record gaps. Reuse the completed fetch so every leg sees the same inputs.

- Without it, use the shared [intent fetch](../../code-review-pipeline/references/intent-fetch.md) under `<RUN_DIR>`. Build its manifest from the available PR text, parent PR text and cited tickets.

- Retry optional PR text and reference-discovery reads once. Save each exhausted read's role, reference, and diagnostic.

- With no open PR, read the available local spec and plan. Optional sources with no document or reference are simply absent.

The fetcher retries tracker errors once and keeps successful reads if any fail. Continue review after a failed fetch or absent intent. An authenticated not-found answer for a linked ticket is still a broken-reference finding.

## 2. Record missing or unavailable intent

Write one `<RUN_DIR>/intent-context.md` finding tagged `[Important][auto-review][Intent]` when at least one expected source remains unavailable after the retry, or no readable source explains why the change is needed and what done looks like.

- Use the heading `### 1. 🔴 [Important][auto-review][Intent] Review intent incomplete` and the standard finding body. The scope is the change as a whole.

- Name each unavailable source, its failure reason and what intent could not be checked.

- When no source explains the change, ask for the need and the done criterion. Include confirmed broken references in the supporting context.

- Include any intent preparation or read errors when the verdict can still be written. A colleague review still requires the exact PR head and base.

- Write this finding once in main and include it in the merged verdict. For teammate PRs, `/pr-review` posts that finding using its [context anchor and duplicate rules](../../pr-review/references/intent-and-context-finding.md#post-the-context-finding).

- For standalone runs, also bring confirmed broken-reference entries into `intent-context.md`, with numbered headings tagged `[Recommended][auto-review][Intent]` and standard finding bodies. Colleague review posts those entries separately.

Why the finding matters: a diff and the remaining sources can support review, while conformance to missing intent is unverified.

## 3. Give the legs the intent

Pass the `auto-review` leg the text of each source it read, so spec and ticket conformance judge the real intent.

## 4. Plan rules the `auto-review` leg applies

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
