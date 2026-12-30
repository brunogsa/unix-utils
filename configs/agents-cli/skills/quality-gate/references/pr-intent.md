# Pull request intent and checkpoints

## Collect intent

Read the spec, plan entry for this PR, PR title, description's `## Context` section, linked ticket and PR's place in its stack. Read them again on each re-review.

- Skip any spec or plan that §2 could not resolve. Read the remaining sources.
  - A quick fix with neither still reads its title, description and ticket, and writes its verdict.

- If the PR names no ticket, skip that source and continue.

- With `--intent-dir <dir>`, read the saved `.md` sources, `failed-sources.json`, and `broken-refs.md` from that directory. The latter two record gaps. Reuse the completed fetch so every leg sees the same inputs.

- Without it, use the shared [intent fetch](../../../internal-skills/collect-review-intent/SKILL.md) under `<RUN_DIR>`. Build its manifest from the available PR text, parent PR text and cited tickets.

- Retry each failed attempt to read optional PR text or discover references once. If the retry fails, save the source's role, reference, and diagnostic.

Optional sources with no document or reference are absent.

The fetcher retries tracker errors once and retains successful reads. Continue reviewing after a failed fetch or absent intent.

If a linked ticket returns a not-found response while authenticated, still report a broken reference.

## Report broken references

For teammate PRs, `/pr-review` posts the Important finding using its [context anchor and duplicate rules](../../pr-review/SKILL.md).

For standalone runs, also bring confirmed broken-reference entries into `intent-context.md`, with numbered headings tagged `[Recommended][auto-review][Intent]` and standard finding bodies. Colleague review posts those entries separately.

## Judge the PR

Give [correctness-review](../../correctness-review/SKILL.md) these rules when reviewing a PR and use its usual routing and source tags.

- **Plan drift**. Raise separate findings for work outside the plan entry's deliverable and for missing revert steps the plan entry requires in the PR description.

- **Branch with no plan entry**. Review it as a plan-less PR.

- **Self-contained**. If a PR needs a later PR to be usable, raise a finding unless its plan entry names an accepted exception.
  - One exception is a PR that only defines a contract so each team can develop against mocks.

  - If the PR does not fit the named exception, explain why in a finding. For example, a contract PR might also ship a feature.

- **Plan-less PR**. Apply these rules if there is no plan or the entry has no revert or flag fields.
  - Raise a finding asking whether the PR is self-contained.

  - Raise a revert finding only if the revert steps create-pr derived from the diff are missing or inconsistent with it, or if create-pr cannot derive them.

  - A missing field in the plan is never plan drift.

  - Only for Medium or High risk, raise a finding asking whether to ship behind a flag or start with a smaller change.

The plan-less rules judge the diff so that missing fields in older plans never count as defects.

## Restore colleague checkpoints

[PR review's checkpoint discovery](../../pr-review/SKILL.md) restores a complete verdict from a previous run for the same repository and PR.

If the remote review includes a completion marker, it can supply a signed stamp identifying the reviewer. If no complete verdict matches the remote stamp, follow the [missing-verdict rule](re-review.md).

Suppress duplicate comments for posted findings.

PR review restores both the intent and earlier code verdict when available.
