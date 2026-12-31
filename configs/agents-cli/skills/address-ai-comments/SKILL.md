---
name: address-ai-comments
description: "Address human AI markers in files or the authenticated user's pending PR review. Writes local fixes for file targets or verified GitHub draft edits for a PR URL. Saves feedback before stripping marks."
---

# Address AI comments

Track each `AI!`, `AI?` or `AI:` marker in code or documents. Remove it once resolved and recorded.

## Usage

```
/address-ai-comments [--auto] <file(s), folder(s), or PR URL>
```

With `--auto`, ask no questions. The AI judge decides findings that would otherwise wait for the developer. Stop if a setup question lacks a default. For local markers, follow [automatic decisions](references/judge-and-auto.md).

Stop before any work if given `--auto-solve` or `--no-ask`. Name `--auto` in the error, as in `--no-ask is retired; use --auto`. Leave files unchanged and post no reply.

The skill also recognizes requests like "raise/gather/check/find/see the AI? / AI! comments I left on `<path>`".

## Preflight

Show the [shared judge notice](../../internal-skills/review-fix-diff/SKILL.md). For a pending PR review, show only its first paragraph.

Use the supplied target. If missing, ask for files, folders or a PR URL. With `--auto`, stop on a missing target without asking.

Stay within that target. Only a separate request for a [learning review](../improve-from-user/SKILL.md) authorizes a session history scan.

A PR URL selects [pending review markers](references/pending-review.md). Return after that workflow. Draft edits have no local fix diff, so skip the optional review questions.

## Local marker semantics

Use the [AI marker format](../../formats/ai-marker.md). Carry out instructions unless they remain ambiguous. Answer questions in the finding and keep answers out of the code file.

Invoke [parse-ai-markers](../../internal-skills/parse-ai-markers/SKILL.md) on the human annotations. Create a finding for each valid mark.

Follow the local [marker lifecycle](references/marker-lifecycle.md) for commits and marker removal. Use [record-learning](../../internal-skills/record-learning/SKILL.md) for durable records.

Ignore `TODO` and `XXX` comments even when they sit next to an `AI?` or `AI!` marker. They follow a separate convention.

Skip every `review_*.md` file, even inside a named folder. An `[AI!]` tag in a verdict heading selects a finding for `/address-verdicts`, which applies it.

## Workflow

Keep local resolution in the main session. Delegate independent judgment and, for large scans, marker discovery.

For a single file, reading and grouping the markers yourself avoids a second read to verify another agent's interpretation.

1. **Local preflight.** Show the judge notice with the [review choices](../../internal-skills/review-fix-diff/SKILL.md). Ask each question as written, including the skill name.

   Default each read-only review to No. With `--auto`, ask nothing and select none.

   Before recovery or edits, save the targets and `selected_reviews` in `<scratchpad>/address-ai-comments_<session_id>_<ts>.json`. Include only the selected keys among `correctness`, `testing` and `refactor`.

   Use `date +%Y%m%d-%H%M%S` at run start for `<ts>` to distinguish runs. If any review is selected, save `BATCH_BASE_SHA=$(git rev-parse HEAD)` and note pre-existing edits to exclude. Resume with the saved choices and base.

2. **Find every marker with `grep -n` and read its context.**
   - Use `<scratchpad>/address-ai-comments_<session_id>_<ts>.json` from step 1 to save progress. Losing the scan would require repeating every search and read.
   - Append each marker's classification and the topic of its group to that file as you identify them.
   - On resume or after compaction, read the run-state file first. Prefer it over recalled context, which can omit details.
   - Search each target for the literal strings `AI!`, `AI?` and `AI:`.
   - For each hit, `Read` enough surrounding lines to classify it. The matching line alone is insufficient.
   - Check the field or code the comment annotates and any related sections in the file. In a design document, these can include the Premises, Decisions and Open Questions registries.

   - Apply the [local marker rules](references/marker-lifecycle.md) to each parsed instruction, question and note.
   - As you read, group markers yourself by the field, mechanism or section they concern. Ignore file order.

   - Read every hit, including those beyond the default read window. For a single-file target, read the entire file.

3. **Create one tasklist task per cluster.** Keep all markers for the same theme in one task.
   - Keep the work in this session. The outcome record saves the feedback for a later learning review.

   - Report parser errors and findings awaiting a decision. Send the recorder only statuses it accepts. If a fix fails, keep its marker so the next run can recover it.

   - Keep the cluster's `file:line` references, each marker's original text and machine-checkable state in the task's `metadata` field.
   - Use the description only to summarize the theme.
   - Record every cluster in the tasklist before investigating or acting on any of them. This preserves the complete plan if work stops mid-run.

4. **Batch order.** Answer every `AI?` across the whole run before executing any `AI!`.
   - Use [mandatory verification](references/marker-lifecycle.md) before closing findings in either pass. Include answers without edits and recheck every correction.

   - Split mixed clusters across both passes. Finish the questions in every cluster before starting actions.

   - **Q&A pass.** Answer every `AI?` in one message before touching any `AI!`. Give each question one line with its cluster and `file:line`.

     Close each supported answer's finding and remove its marker in the order in `marker-lifecycle.md`.
   - **Action pass.** Once every question has an answer, execute every `AI!` one cluster at a time.

     Stay in the main session. Complete the task only after removing its marker comment in the order given in `marker-lifecycle.md`.
   - In both passes, leave only unresolved markers in the file.
   - **When you judge an `AI!` marker's request wrong, do not apply it.**
     - Write `INVALID (<why>)` as a comment line directly above the marker. Put the evidence directly below the comment. Use a `path:line`, command output or a documentation link.

     - Use an Edit call so the transcript includes the line.

     - Write the `INVALID` record before stripping anything. Remove only the marker and preserve the record.
     - If an `INVALID (` line appears directly above the marker, skip that marker and never add a second `INVALID`.

5. **Optional follow-up reviews.** Only if this batch changed files and `selected_reviews` is nonempty, call [review-fix-diff](../../internal-skills/review-fix-diff/SKILL.md) with exactly that selection.
   - Set `<BASE_REF>` = `BATCH_BASE_SHA`, diffing against the working tree since this batch may be uncommitted.
   - Omit `<SPEC_PLAN_PATHS>` because this workflow has no spec or plan.
   - These reviews only produce reports. This skill adds no lint or test gate.
   - After dispatch, follow the shared workflow to triage findings and offer fixes.

6. **Report back compactly.** List the tasks you created and completed with their file:line references. Omit transcripts of the regions you read.
   - Report once after resolving all clusters.
   - Include judge failures. If step 5 ran, append the selected reviews' verdict paths, top findings and failures. Include the offer to fix findings when applicable.

## When to delegate a large scan

Use the main session by default.

Decide once at the start of step 2 before searching or reading. No fixed threshold applies.

Consider parallel scans only when reading many files or a large directory tree would consume too much of the main session's context.

For example, one subagent per subdirectory can search and read files in parallel.

Pin each dispatch to `general-purpose`, `haiku`, effort low. Assign only marker location and classification.

Keep clustering and resolution planning in the main session.

Resolve each item in the main session, including any cross-references to registries, prior decisions or existing tokens.

## Out of scope: design-doc Open Questions registries

Skip numbered `OQ-NN` entries in design documents. The `design-docs` skill defines how to resolve those entries.

This skill targets loose `AI?`/`AI!` comment markers, in code or prose.

## Flowchart (human-facing)

The steps above define the workflow. Regenerate [`assets/flowchart.md`](assets/flowchart.md) for human readers whenever the workflow changes. Skip loading it during execution.
