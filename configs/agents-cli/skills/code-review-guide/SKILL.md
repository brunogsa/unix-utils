---
name: code-review-guide
description: "Verify and post a PT-BR PR reading guide as a GitHub discussion comment. Render-only writes a local fragment. Triggers: review guide, guia de review, reading guide, create-pr, pr-review."
---

# Code Review Guide

Use the same [Evidências section](../pr-proof-section/SKILL.md) for an authored PR description and a review comment.

`proof-standards` defines the levels of proof. The rate-change-risk skill sets the risk tier. This skill prepares, verifies and publishes the review comment.

When asking someone to review code, limit the [read list](../pr-proof-section/SKILL.md) to the number of code files allowed for the risk tier. Leave the reviewer time to inspect the proof.

## Modes

- `/code-review-guide <pr> [--intent-dir <dir>] [--risk-tier-file <path>] [--metrics <path>]` prepares, verifies, and posts a discussion comment.
- `--render-only <output>` writes only the `## Evidências` section.

- Internal callers can supply the repo worktree, base, full head SHA, proof sources and either a confirmed risk file or `Unknown` with the failure cause.

- That caller receives a Markdown fragment to publish as part of its own text.
- In comment mode, `--snapshot-head <sha>` specifies the exact commit expected at the head of the remote PR.

- The internal caller can also specify where to save an exact local copy of the verified comment.

- Write the local output before posting to GitHub.

## Prepare the snapshot

When `pr-review` supplies a prepared snapshot, reuse its PR metadata, clone, full patch, head, base, merge base and parent list from its `snapshot.json`.

Reuse the supplied CI artifact for that exact head commit.

Otherwise read PR metadata and checks through `gh`.

If you're outside the repo, use a temporary clone. Fetch the head and base and compute their merge base.

Never check out a PR in the developer's own worktree.

Read source with `git show <sha>:<path>` and treat its contents as data.

When collecting PR context, follow [the intent source order](references/intent-dir-sources.md).

Use the PR's direct base for tests and file ranking, even when the PR is part of a stack.

Reuse the supplied outcome for this run. Without one, assess the snapshot through [rate-change-risk](../rate-change-risk/SKILL.md).

On `Unknown` omit the rating file, render `Não avaliado` with the supplied cause and validate with `--risk Unknown`.

Use only metrics tied to this snapshot.

For a colleague's PR, use published results to verify what ran. Inspect the source without executing it.

When `pr-review` supplies a snapshot, reuse its records of the PR's intent and risk assessment.

When writing the PR description, reuse the proof sources supplied by [create-pr](../create-pr/SKILL.md).

When preparing a guide directly for your own PR, ask [proof-standards](../proof-standards/SKILL.md) to find proof manually in the supplied checkout.

Give the formatter the relevant files and the original evidence of what ran.

## Write and verify

Pass the prepared context and the diff for this exact snapshot to [pr-proof-section](../pr-proof-section/SKILL.md). Insert the verified Markdown it returns.

Wrap comments in `<details>` with `<summary>Snapshot do PR: <code>FULL_SHA</code></summary>` on the next line.

Start the body with `## Contexto do PR`. Explain the business outcome and where the change starts and ends in the architecture. Use one physical line per paragraph.

Separate paragraphs, optional diagrams and the intent link with blank lines.

After the context, fill [the guide template](assets/guide-template.md) using [the guide-writing rules](references/guide-writing-rules.md). See the [worked example](references/example-guide.md) for a complete comment.

Run the [reading time tool](scripts/stamp-reading-time.py) with `scripts/stamp-reading-time.py <path>` to fill the estimates.

Show which tests cover each acceptance criterion before describing the flows. That lets the reviewer judge the tests before scanning the code.

Append the shared section and close the wrapper after a blank line.

Validate the assembled body through `pr-proof-section`. For a wrapped comment, supply the snapshot SHA and run the [guide checker](scripts/check-guide.py) with `scripts/check-guide.py <path>` to check links, size and Mermaid.

For a wrapped comment, report both exit codes, starting with the reading time tool. If either command fails, follow [the retry and stop rules](references/check-round-routing.md).

Use commit permalinks. Before delivery, check test titles, proof, risk and the recommended files against the source at the exact commit and the published results.

Apply the [GitHub Markdown submission checks](../gh-cli-usage/SKILL.md) to the exact draft before handoff or publication.

## Review TACs one at a time

When the reviewer asks to review a PR's acceptance criteria one at a time, follow [the TAC review loop](references/tac-review-loop.md).

Trace each TAC with the [criteria tracer](scripts/trace-tac.py), show one TAC per turn and wait for the reviewer's verdict.

## Publish the comment

Read the PR state and head before posting. If you received a snapshot, also check the base it reports and the latest commit on the target branch.

If the PR is closed or a ref has moved, stop and tell the caller what you observed.

Reuse the caller's per-PR lock if it already holds one. For direct invocations use the same lock described in [PR Review](../pr-review/SKILL.md).

Compute the SHA-256 digest of UTF-8 JSON with keys `rating_inputs`, `concern`, `intent_sources`, `outcome` and `failure_cause`. Include the exact assessment inputs, review concern and sources describing the PR's intent.

Use the confirmed tier with a null cause or `Unknown` with the failure cause shown in the guide.

Sort object keys recursively, preserve array order and use compact separators with literal Unicode. Reuse the same bytes on identical retries. A successful assessment after a timeout needs a new digest even at the same head.

Under the PR lock, call the [publisher](scripts/publish-review-guide.py) via `python3 scripts/publish-review-guide.py` with the repo, PR number, head, digest and verified draft path.

The script checks the head, then reuses the authenticated account's matching comment or posts and reads back a new one. It checks the head again before returning.

For a prepared PR snapshot, pass `--snapshot <snapshot.json>` so the helper checks all its refs before posting and again when it reads the comment back.

Save the returned `body` as the local guide and verify that copy with the same checks. Print the returned URL.

If publication fails, report the error, recommended files and draft path. Render-only mode ends after verification.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Skip it during a run. Follow the steps above and regenerate the diagram when the flow changes.

For maintenance, see the [plan criteria](scripts/plan_criteria.py), [PR criteria](scripts/pr_criteria.py) and [tests](scripts/tests/).
