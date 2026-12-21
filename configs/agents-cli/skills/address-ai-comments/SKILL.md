---
name: address-ai-comments
description: "Address human AI markers in files or the authenticated user's pending PR review. Writes local fixes for file targets or verified GitHub draft edits for a PR URL. Saves feedback before stripping marks."
---

# Address AI Comments

Sweep `AI!`/`AI?`/`AI:` markers left in code or docs, turn them into tracked work, and leave no marker behind once resolved.

## Usage

```
/address-ai-comments [--auto] <file(s), folder(s), or PR URL>
```

With `--auto`, ask no questions. The AI judge decides held findings. Stop if a setup question lacks a default. Read [`references/judge-and-auto.md`](references/judge-and-auto.md) with `marker-lifecycle.md`.

Stop before any work if given `--auto-solve` or `--no-ask`. Name `--auto` in the error, as in `--no-ask is retired; use --auto`. Leave files unchanged and post no reply.

The skill also recognizes requests like "raise/gather/check/find/see the AI? / AI! comments I left on `<path>`".

## Select the target

A GitHub pull request URL selects [pending review markers](references/pending-review.md).

Finish that workflow and return. Paths select the local workflow below.

## Local marker semantics

- `AI!` requests an action. Carry it out unless the request remains ambiguous after reading it.
- `AI?` asks a question. Answer it in the verdict finding. Keep the answer out of the code file.

Invoke [parse-ai-markers](../parse-ai-markers/SKILL.md) on the human annotations. Each mark becomes a finding.

Follow the local [marker lifecycle](references/marker-lifecycle.md) for commits and marker removal. Use [record-learning](../record-learning/SKILL.md) for durable records.

Ignore `TODO` and `XXX` comments even when they sit next to an `AI?` or `AI!` marker. They follow a separate convention.

Skip every `verdict_*.md` file, even inside a named folder. An `[AI!]` tag in a verdict heading selects a finding for `/address-verdicts`, which applies it.

## Workflow

Handle markers inline, subject to the large-scan exception below. The optional follow-up reviews use the dispatch workflow in review-fix-diff.

Earlier versions delegated gathering, classification and clustering to a Haiku subagent. This added tokens, tool calls and latency.

The main session had to reread the same lines to verify the results.

Delegation failed to "keep main context light" for a single small or medium file with markers in one span.

See "When a subagent might still help" below for the large-scan exception.

1. **Preflight.** Ask for missing targets and the optional review decision in one message.
   - Use the files or recursive folder the user names. If the target is missing, ask which files or folders to scan.
   - Ask "After the marker fixes, run three read-only reviews for correctness, test quality and opportunities to simplify the code? They report findings without changing files."

   - Save the answer for step 5. Default to no if the user leaves the question unanswered.
   - With `--auto`, use setup defaults without asking. Stop if a question has no default, per [`references/judge-and-auto.md`](references/judge-and-auto.md).
   - As soon as both answers arrive, save them in a new run-state file at `<scratchpad>/address-ai-comments_<session_id>_<ts>.json`.
     - `<ts>` = run-start timestamp `date +%Y%m%d-%H%M%S`, because the skill can run several times per session.

   - Saving the answers lets you recover them after compaction.
   - If the user requests reviews, capture `BATCH_BASE_SHA=$(git rev-parse HEAD)` now. Follow-up reviews compare against this commit even if the batch remains uncommitted.

   - Save the SHA in the run-state JSON immediately so it survives compaction.

2. **Gather every marker with `grep -n`, then read each hit's surrounding context directly.**
   - Use `<scratchpad>/address-ai-comments_<session_id>_<ts>.json` from step 1 to save progress. Losing the scan would require repeating every search and read.
   - Append each marker's classification and cluster theme to that same file as you produce them, not at the end.
   - On resume or after compaction, read the run-state file first. Prefer it over recalled context, which can omit details.
   - Search the target(s) for `AI!`, `AI?` and `AI:` literally.
   - For each hit, `Read` enough surrounding lines to classify it. The matching line alone is insufficient.
   - The comment's meaning depends on the field/code it annotates and on other parts of the same file (e.g. a design doc's Premises/Decisions/Open-Questions registries).

   - Classify `AI!` as an action, `AI?` as a question and `AI:` as a note every time, per [`judge-and-auto.md`](references/judge-and-auto.md).
   - As you read, group markers yourself by the field, mechanism or section they concern. Ignore file order.

   - Read every hit, including those beyond the default read window. For a single-file target, read the entire file.

3. **Create one tasklist task per cluster.** Keep all markers for the same theme in one task.
   - This step opens no lateral window and starts no `/improve-from-user` run.
   - Each marker's learning reaches the learning store through its outcome record, and only `/improve-from-user`'s batch run teaches it.

   - Report parser errors and held findings. Send only supported outcomes to the recorder. A failed apply leaves its marker available for recovery.

   - Put the cluster's file:line references and each marker's original text in the task's `metadata` field, not the description.
   - Summarize the theme briefly in the description. Keep machine-checkable state in metadata.
   - Populate the full tasklist before investigating or executing any single cluster.

     Even a one-grep answer or an obvious fix can tempt you to start early.

     Recording every cluster first preserves the complete plan if work stops mid-run.

4. **Batch order.** Answer every `AI?` across the whole run before executing any `AI!`.
   - Split mixed clusters across both passes. Finish the questions in every cluster before starting actions.

   - **Q&A pass.** Answer every `AI?` in one message before touching any `AI!`. Give each question one line with its cluster/file:line reference.

     Batching them lets the human read every answer together instead of finding them scattered between diffs.

     Each answer closes its finding, and the marker strip follows the order in `marker-lifecycle.md`.
   - **Action pass.** Once every question has an answer, execute every `AI!` one cluster at a time.

     Keep this pass in the main session and process clusters sequentially.

     Complete the task only after removing its marker comment from the source in the order given in `marker-lifecycle.md`.
   - In both passes, leave only unresolved markers in the file.
   - **When you judge an `AI!` marker's request wrong, do not apply it.**
     - Write `INVALID (<why>)` as a comment line directly above the marker, with evidence directly below it (a `path:line`, command output or doc link).

     - Use an Edit call, so the line lands in the transcript.

     - Write the `INVALID` record before stripping anything. Remove only the marker and preserve the record.
     - If an `INVALID (` line appears directly above the marker, skip that marker and never add a second `INVALID`.

5. **Optional follow-up reviews.** If the user chose yes in step 1, call [review-fix-diff](../review-fix-diff/SKILL.md).
   - Set `<BASE_REF>` = `BATCH_BASE_SHA`, diffing against the working tree since this batch may be uncommitted.
   - Omit `<SPEC_PLAN_PATHS>` because this workflow has no spec or plan.
   - These reviews only produce reports. This skill adds no lint or test gate.
   - After dispatch, follow the shared workflow to triage findings and offer fixes.

6. **Report back compactly.** List tasks created and executed with their file:line references. Omit transcripts of the regions you read.
   - Report once after resolving all clusters.
   - When step 5 ran, append the three review verdict paths, top findings, and the applicable apply offer to this report.

## When a subagent might still help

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
