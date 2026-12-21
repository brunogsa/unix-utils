# Intent sources and plan rules

Read this in §3 before deciding what to review again. A change to the intent fingerprint can change which commits the gate compares.

## 1. Read every intent source the PR has

Read the spec, plan entry for this PR, PR title, description's `## Context` section, linked ticket and PR's place in its stack. Read them again on each re-review.

- Skip any spec or plan that §2 could not resolve. Read the remaining sources.
  - A quick fix with neither still reads its title, description and ticket, and writes its verdict.

- If the PR names no ticket, skip that source and continue.

- With `--intent-dir <dir>`, read the saved `.md` sources, `failed-sources.json`, and `broken-refs.md` from that directory. The latter two record gaps. Reuse the completed fetch so every leg sees the same inputs.

- Without it, use the shared [intent fetch](../../collect-review-intent/SKILL.md) under `<RUN_DIR>`. Build its manifest from the available PR text, parent PR text and cited tickets.

- Retry each failed attempt to read optional PR text or discover references once. If the retry fails, save the source's role, reference, and diagnostic.

- With no open PR, read the available local spec and plan. Optional sources with no document or reference are simply absent.

The fetcher retries tracker errors once and retains successful reads. Continue reviewing after a failed fetch or absent intent.

If a linked ticket returns a not-found response while authenticated, still report a broken reference.

## 2. Record missing or unavailable intent

Write one `[Important][auto-review][Intent]` finding in `<RUN_DIR>/intent-context.md` if any expected source remains unavailable after retry or no readable source explains the need and completion criteria.

- Use the heading `### 1. 🔴 [Important][auto-review][Intent] Review intent incomplete` and the standard finding body. The scope is the change as a whole.

- Name each unavailable source, its failure reason and what intent could not be checked.

- When no source explains the change, ask why it is needed and how to tell when it is complete. Include confirmed broken references in the supporting context.

- Include any intent preparation or read errors when the verdict can still be written. A colleague review still requires the exact PR head and base.

- Have the main agent write this finding once and include it in the merged verdict. For teammate PRs, `/pr-review` posts it using its [context anchor and duplicate rules](../../pr-review/SKILL.md).

- For standalone runs, also bring confirmed broken-reference entries into `intent-context.md`, with numbered headings tagged `[Recommended][auto-review][Intent]` and standard finding bodies. Colleague review posts those entries separately.

The diff and available sources can support a review, but the reviewer cannot verify whether the change satisfies missing intent.

## 3. Give the legs the intent

Give the review legs the prepared intent and selected document paths. Reuse these inputs when a worker retries.

## 4. Plan and PR rules for correctness-review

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
