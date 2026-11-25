---
name: address-ai-comments
description: "Sweep AI!/AI?/AI: markers in code/docs into verdict-file findings inline in the main session, turn clusters into TaskList tasks, execute, strip the marker when done. Triggers: 'raise/gather/check/find/see the AI?/AI!/AI: comments I left on [path]', or /address-ai-comments [path(s)]."
---

# Address AI Comments

Sweep `AI!`/`AI?`/`AI:` markers left in code or docs, turn them into tracked work, and leave no marker behind once resolved.

## Usage

```
/address-ai-comments [--auto] <file(s) or folder(s)>
```

`--auto` asks no question: the AI judge rules held findings, and a setup question with no default stops the run. Rules: [`references/judge-and-auto.md`](references/judge-and-auto.md), read with `marker-lifecycle.md`.

The retired flags `--auto-solve` and `--no-ask` stop the run before any work, with an error naming `--auto`, such as `--no-ask is retired; use --auto`. No file is changed and no reply is posted.

Also triggers on natural phrasing: "raise/gather/check/find/see the AI? / AI! comments I left on `<path>`".

## Marker semantics

- `AI!` - an action. Do it yourself; no back-and-forth needed unless the action itself turns out ambiguous once you read it.
- `AI?` - a question. Answer it in the verdict file's finding, never by writing the answer back into the code file.

This skill reads `AI!`, `AI?` and `AI:` in code files, each as a finding in a verdict file. The order of writes, commits and strips is in [`references/marker-lifecycle.md`](references/marker-lifecycle.md); read it before step 2. The shared mark grammar, for the skills that read verdict findings: `../address-verdicts/references/mark-grammar.md`. The outcome record is `../address-verdicts/references/outcome-record.md`.

`TODO`/`XXX` comments are a different, unrelated convention - don't sweep them into this flow, even when they sit next to an `AI?`/`AI!` marker.

Skip every `verdict_*.md` file, even inside a named folder: an `[AI!]` tag in a verdict heading selects a finding for `/address-verdicts`, which owns applying it.

## Workflow

This runs entirely inline in the main session - no subagent fan-out. The learn run in step 3 is a separate tmux session, not a subagent.

It's the current experiment: earlier versions delegated gather+classify+cluster to a Haiku subagent, but on real usage that added a full agent round-trip (tokens, tool calls, latency).

The main session still had to re-read the same file region to verify the subagent's output before trusting it.

The "keep main context light" benefit never actually landed for a single small/medium file with markers clustered in one span.

See "When a subagent might still help" below for the one case worth revisiting.

1. **Pre-flight batch (one message).** Ask together - never sequentially - the target(s) and the tails toggle below; each is independent, so batch them.
   - Target(s): one or more files, or a folder (recursive), that the user names. If no target is given, ask which files/folders to sweep.
   - Toggle: "Run refactor + auto-review tails after this batch? (default no)". Hold the answer for the optional tails step below; default no if unanswered.
   - Under `--auto` ask neither question: a question with a default takes it, one with no default stops the run, per [`references/judge-and-auto.md`](references/judge-and-auto.md).
   - The moment both answers arrive, create the run-state file `<scratchpad>/address-ai-comments_<session_id>_<ts>.json` (in the session scratchpad) and persist them there.
     - `<ts>` = run-start timestamp `date +%Y%m%d-%H%M%S`, because the skill can run several times per session.

   - A mid-flow compaction must not lose them.
   - When the toggle is on, capture `BATCH_BASE_SHA=$(git rev-parse HEAD)` now - the tails diff against it later, whether or not this batch ends up committed.

   - Persist it into the run-state JSON immediately, never held only in context - a compaction drops context, which is why the file exists.

2. **Gather every marker with `grep -n`, then read each hit's surrounding context directly.**
   - Step 1 already created `<scratchpad>/address-ai-comments_<session_id>_<ts>.json` with the pre-flight answers - a lost sweep means redoing the whole grep+read pass.
   - Append each marker's classification and cluster theme to that same file as you produce them, not at the end.
   - On resume or after a compaction, re-read that run-state file first and trust it over recalled context - recall feels complete but drops detail.
   - Search the target(s) for `AI!`, `AI?` and `AI:` literally.
   - For each hit, `Read` enough surrounding lines to classify it - don't stop at the grep line alone.
   - The comment's meaning depends on the field/code it annotates and on other parts of the same file (e.g. a design doc's Premises/Decisions/Open-Questions registries).

   - Classify each marker as action or question: `AI!` → always action, `AI?` → always question, `AI:` → a note, per [`judge-and-auto.md`](references/judge-and-auto.md).
   - Cluster the markers into themes yourself as you read them - group by what they're really about (a field, a mechanism, a section), not by file order.

   - Be exhaustive: don't stop at the first few hits, don't skip content past a default read window - read whole files when the target is a single file.

3. **Freeze, then launch the learn run, then create one TaskList task per cluster** you identified - don't file a task per raw marker if several belong to one theme.
   - When step 2 found at least 1 marker, freeze first: copy every file that holds a marker into the snapshot dir, per [`improve-from-user/references/lateral-learn.md`](../improve-from-user/references/lateral-learn.md) "Code context".

   - Write `<scratchpad>/feedback_ai-markers_<ts>.md` in the feedback-file mode format, opening with `Document:` (the target paths), `Repo:` and `References:` (the snapshot copies).

   - Write one item per marker, in improve-from-user's unified item format.
     - **Verbatim**: the marker line exactly.
     - **Origin**: the marker's repo-relative file path, the same string `improve-from-user`'s file-markers mode uses as its origin.
       - Why: a learn run relaunched from a new snapshot must not re-propose the same marker, and the feedback file's own path changes every run.

     - **Context**: `<snapshot copy>:<line>` plus one line on what it annotates.
     - **Outcome**: `still open`.
     - **Lesson drawn**: a first draft.

   - Launch `/improve-from-user feedback in <absolute feedback file>` per `lateral-learn.md`, in the same message as the TaskList creation below, and never wait on the window.

   - All of this happens before step 4 strips any marker, and zero markers launch nothing.

   - A malformed mark and a severity outside the three follow `../address-verdicts/references/mark-grammar.md`; a failed apply and a run with no markers follow `../address-verdicts/references/outcome-reopening-and-failures.md`.

   - The sections that cover them are Legacy severities, Marks that are not acted on and Runs that produce no outcome.

   - Persist the feedback file path in the run-state JSON.

   - Put the cluster's file:line references and each marker's original text in the task's `metadata` field, not the description.
   - The description stays a concise, human-readable summary of the cluster's theme - metadata carries the machine-checkable state.
   - Populate the full TaskList before investigating or executing any single cluster.

     A cluster that reads as quick to verify (a one-grep answer, an obvious fix) still tempts sliding straight into execution.

     File every cluster as a task first, so the list stays the complete, durable plan rather than a partial one reconstructed after the fact.

4. **Batch order: answer every `AI?` first, across the whole run, THEN execute every `AI!` - never interleaved.**
   - This holds batch-wide, not per-cluster: even a cluster mixing both types splits across the two passes below, rather than resolving its question and action back-to-back.

   - **Q&A pass** - answer every `AI?` in one message, before touching any `AI!`: one line per question, with its cluster/file:line reference.

     Batching them lets the human read every answer together instead of finding them scattered between diffs.

     Each answer closes its finding, and the marker strip follows the order in `marker-lifecycle.md`.
   - **Action pass** - only once every question is answered, execute every `AI!`, looping over clusters strictly sequentially.

     This flow is inline in the main session by design, so there is nothing to parallelize.

     A task isn't done until its marker comment is gone from the source; the marker strip follows the order in `marker-lifecycle.md`.
   - Treat the file like a burn-down list, not an archive of resolved notes, in both passes.
   - **When you judge an `AI!` marker's request wrong, do not apply it.**
     - Write `INVALID (<why>)` as a comment line directly above the marker, with evidence directly below it (a `path:line`, command output or doc link).

     - Use an Edit call, so the line lands in the transcript.

     - Write it before stripping anything: the strip removes the marker, never the `INVALID` record.
     - A marker already preceded by an `INVALID (` line (directly above it) is never selected again, and gets no second `INVALID`.

5. **Optional refactor + auto-review tails (only when step 1's toggle is on).** Dispatch the shared code-reviewer tail pair - [`code-review-pipeline/references/code-reviewer-tail-pair.md`](../code-review-pipeline/references/code-reviewer-tail-pair.md).
   - Set `<BASE_REF>` = `BATCH_BASE_SHA`, diffing against the working tree since this batch may be uncommitted.
   - No `<SPEC_PLAN_PATHS>` - this flow has no spec/plan.
   - No new lint/test gate is needed - the tails are report-only; that means this skill adds no lint/test gate of its own.
   - The shared tail-pair flow still governs after dispatch, including its triage and apply-offer - see the reference for what that covers.

6. **Report back compactly.** Reply with the tasks created/executed and their file:line references, not a full transcript of every file region you read.
   - Report once, after all clusters are resolved - never an incremental report per cluster.
   - When step 5 ran, append its two report paths, top findings, and the tail pair's apply-offer to this report.

7. **Print the done marker.** After every other step, print this as the last line of your main-session output, alone on its own line:

   `<!-- claude-done: address-ai-comments[ scope=<base>..<head>] -->`

   - Add `scope=<base>..<head>` when the commit range this run applied is known.

   - The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

## When a subagent might still help

Not ruled out permanently - just not the default while this runs inline.

Judge this once, at the start of step 2, before the grep+read pass begins - a discretionary call, not an automatic threshold.

A subagent fan-out is worth revisiting only when the scan genuinely can't fit the main session cheaply: many files or a large directory tree.

Splitting the grep+read pass across parallel subagents (e.g. one per subdirectory) actually avoids reading everything serially in one context.

Pin any such dispatch as `general-purpose`, `haiku`, effort low - mechanical locate+classify only.

Even then, keep the subagent's job mechanical (locate + classify), not the clustering or resolution-planning.

Anything that requires cross-referencing the rest of a structured doc (registries, prior decisions, existing tokens) belongs in the main session, which is what actually resolves each item.

## Out of scope: design-doc Open Questions registries

A design doc's numbered `OQ-NN` entries (see the `design-docs` skill) are a separate, already-structured mechanism with their own burn-down rules - don't sweep those into this flow.

This skill targets loose `AI?`/`AI!` comment markers, in code or prose.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the workflow above wins; regenerate it whenever the flow changes.
