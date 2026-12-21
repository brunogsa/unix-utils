---
name: address-verdicts
description: "Apply review_*.md findings and mark APPLIED/SKIPPED in place. With no arguments, apply only [AI!]. Use for /address-verdicts, 'address the verdicts', 'apply the [AI!] findings', 'apply the review findings', 'work through the refactor verdict'."
---

## Usage

```
/address-verdicts [<which ones> | --marked-in <verdict-file>] [--auto] [--test-cmd <cmd>]
```

Match `<which ones>` against the available findings in this order.

- `all` selects every finding in every located verdict file on the current branch.
- A lens is the type of review that raised a finding. Use `refactor`, `auto-review`, `test-sdd`, `metrics` or `scout` to select its findings in the merged or standalone file §1 chooses.
  - `quality-gate` selects every finding in the newest merged file.

- A severity floor such as `important`, `important+`, `recommended+` or `nit+` selects every finding at or above it. The report must include severity labels as described in §2.

- An explicit list selects findings by their numbers, titles, or file:line identifiers in the report.
  - A verdict path selects that exact version. Otherwise §1 chooses the newest file for each lens.

Use `--auto` and `--test-cmd` for unattended runs.

With `--auto`, follow `references/auto-selection.md` for rulings and explicit lists.

- `--no-ask` and `--auto-solve` are retired. Stop before any work. Change no file and post no reply. Return an error naming `--auto`, such as `--no-ask is retired; use --auto`.

- `--test-cmd <cmd>` supplies the test command so §2 can use it without guessing or asking.

- If given `--no-verify-fixes`, announce its retirement and continue with mandatory judgment.

## How other skills use verdicts

Use the public [finding format](../../formats/finding/FORMAT.md) to read numbered headings, routing tags and previous outcomes.

Skills such as `/refactor-check`, `/compare-plan-and-tests`, and `/quality-gate` use this skill's routing, commit and annotation rules.

`/quality-gate` marks its verified verdict and calls this skill with `--marked-in` and `--auto`. It can also pin an explicit list for required planned tests.

## 1. Locate the verdict files

For an in-session `pr-comments` handoff from `address-pr-comments`, follow [Apply PR-comment findings](references/pr-comments-handoff.md) before file discovery.

The caller identifies one verdict, lists the finding IDs and specifies when to return.

**Marked mode** applies when the argument is empty or `marked`. Read [`references/stack-mode.md`](references/stack-mode.md) now and follow it.

- Skip the rest of this section. Include every `review_quality-gate_*.md`, even older files for the same lens.
- Repeat §2-§5 for each branch with the stack's merge, validation, push and CI watch steps.

**`--marked-in <verdict-file>`** uses one file on the current branch. Follow [single-file selection](references/marked-selection.md#one-verdict-file) before §2.

Other selections work on the current branch. Use [`references/locate-lens-files.md`](references/locate-lens-files.md) to locate lens files. Only stack mode can push.

## 2. Preflight

Show the [shared judge notice](../review-fix-diff/SKILL.md).

For local fixes, include the review choices with the setup questions. Ask each review question separately as written, including the skill name.

Default each read-only review to No. With `--auto`, ask nothing and select none. Save the chosen subset of `correctness`, `testing` and `refactor` as `selected_reviews` in the run's scratchpad.

If the user selects any review, save `BATCH_BASE_SHA=$(git rev-parse HEAD)` in each checkout before editing. Note existing changes to exclude them. Reuse the saved choices and base on resume.

Match the argument against the files found in §1. For either marker selection, use [`references/marked-selection.md`](references/marked-selection.md).

Resolve the [required planned-test exception](references/auto-selection.md#required-planned-tests) before applying marker instructions or asking about them.

Ask one clarifying question in any of the following cases. Include your recommended interpretation.

- An identifier that matches more than one finding.
- A severity floor missing from the report's labels.
- A lens name that looks like a typo.
- An `[AI!: <message>]` whose instruction still leaves a choice open, or contradicts the finding in a way the message does not settle.

Never guess which finding to apply. A wrong guess can change an unintended finding without warning.

Compare the severity floor with the tag in each finding's heading. Rank `Important`, `Recommended` and `Nit` in descending order.

### Verdict selection and reopening

Use the [AI marker format](../../formats/ai-marker.md) for syntax and [record-learning](../record-learning/SKILL.md) to resolve decisions before writing.

If a fix or the judge fails, follow [outcome reopening and failures](references/outcome-reopening-and-failures.md).

With `--auto`, the judge answers questions without waiting for the developer.

#### Legacy severities

- Read a legacy `HIGH`, `MEDIUM` or `LOW` as `Important`, `Recommended` or `Nit` through 2026-12-31 UTC, and record the mapped severity with source `reviewer`.
  - [Why] Legacy tags still appear in active verdicts, so rejecting them breaks ongoing work.

  - [Example] `### 1. [HIGH][correctness] ...` applied at `2026-12-31T23:00:00Z` records severity `Important`, source `reviewer`.

- From 2027-01-01 UTC, treat a legacy tag as missing severity. Choose a severity and record its source as `assumed`.
  - [Why] After the cut-off only the current tags are a reviewer's rating.

- Choose a severity with source `assumed` when a marker's severity falls outside `Important`, `Recommended` and `Nit`. List the marker and its severity in the run's warning.
  - [Why] A silent guess hides that the developer's tag was not understood.

  - [Example] `# [Critical] AI!: retry once` records one of the three, source `assumed`, and the warning names the marker and `[Critical]`.

#### Marks that are not acted on

- Exclude any finding that has an outcome line and no newer mark. Assign no work and write no record.
  - [Why] Its outcome is already final, so a second run would write a second record for one decision.

  - [Example] A finding with `INVALID (<why>)` and no new mark stays out of `/address-verdicts all`.

- If a finding has an outcome line but the marker remains in the code file, write the missing record, remove the marker and apply nothing.
  - [Why] The outcome is already final, so applying again would write a second record for one decision.

- Keep a legacy tag beside an `INVALID (` line out of the run, write no record, and list it in the run's warning.
  - [Why] The tag and the ruling disagree, and only the developer can say which one stands.

### Reopening and test commands

To reopen a skipped or invalid finding with `AI!:` or `AI:`, follow [outcome reopening](references/outcome-reopening-and-failures.md#reopening-and-missing-evidence).

Test-driven development (TDD) needs a command for the failing (RED) and passing (GREEN) tests in §4. Use the repo's declared runner. If missing, ask with the other §2 questions.

**Under `--auto`, ask no questions.** Dispatch a fresh read-only `reviewer` to resolve ambiguities under [automatic selection](references/auto-selection.md).

If `--auto` lacks a test command, skip only findings that need one. The refactor agent can still apply its findings because it checks tests before and after.

## 3. Create one task per lens before applying findings

Create all entries for §2's selection up front. Never create one entry per finding.

```
 <id>. [#<returned-id>][Task] Apply all <N> <lens> findings
```

Group merged findings by their heading tag (`### 1. 🔴 [Important][refactor] <title>`). Use `auto-review`, `refactor`, `test-sdd`, `metrics` or `scout`. Never create a `quality-gate` entry.

If none of the five tags appears, ask for clarification. Under `--auto`, the judge decides and records `SKIPPED (no lens tag)` if it cannot assign a lens.

Create entries in **`test-sdd`, `auto-review`, `refactor`, `metrics`, then `scout`** order. When prerequisites are met, use this order to decide which batch goes first.

Omit lenses with no selected findings. Keep each lens `in_progress` while work on any of its findings continues.

**Use one entry per lens for every caller.** In marked mode, `references/stack-mode.md` requires one per branch and lens.

Record the number of findings dispatched for each entry.

Add one closing `[Reminder]` for the final report in §6 so the task survives context compaction.

## 4. Apply findings in serial batches

Classify every selected finding before assigning work. Run batches one at a time because they commit to the same branch.

**Classify findings by the edit each fix requires.** The reporting lens determines the default for code findings only. Non-code edits take precedence.

Send document, spec, plan, Markdown prompt, `SKILL.md`, agent file, comment, rename, file move, config value or frontmatter value changes to `direct-coder` regardless of the reporting lens.

**Never write a test for prose.** If a `test-sdd` finding proposes one, record `SKIPPED (tests prose)` under [test standards](../test-standards/SKILL.md).

**Include `[AI!: <message>]` or `[AI! <message>]` verbatim in the dispatch.** Use [marker provenance](references/marked-selection.md#ai-marker-provenance) for attribution.

- The message wins over the finding's suggested fix.
- Choose the agent based on the edit the message requires.

- For a quality-gate required-test fallback, follow the [caller exception](references/auto-selection.md#required-planned-tests).

Give each agent the verdict path, identifier, scope and evidence for every finding you assign, plus the test command from §2.

Resolve any Sites file before grouping, per [`references/sites-dispatch.md`](references/sites-dispatch.md).

Use [`references/lens-dispatch.md`](references/lens-dispatch.md) to route findings, define TDD units across lenses, and order batches. Keep the refactor and direct-coder routes for their own work.

The agents commit under `commit-standards`. Confirm every reported SHA exists and covers the finding it claims.

**If the agent judges its finding wrong, it makes no change and commits nothing.**

It returns an invalid ruling with a reason and verifiable evidence such as a `path:line`, command output or documentation link.

After §4.1 confirms the ruling, use Edit in the main session to write `INVALID (<why>)` with evidence directly below.

Check every finding against its commit diff and proof. If a result is missing, its SHA is unrelated or the proof misses the case, report failure without a final outcome.

**Evaluate partial batches per finding.** Send verified commits and decisions without edits to §4.1. Include questions and skips from §2, even if no worker ran.

### 4.1. Judge findings and fixes once

Follow [fix verification](references/fix-verification.md) after the initial batches in each checkout, even for questions alone. Then finish §5.

Send new scouts from the judge or workers to TaskList.

## 5. Annotate each finding when its outcome is final

Wait for §4.1 before recording any outcome.

- **In the finding's heading**, put `[Done]` immediately after the number and before the severity and lens tags. Follow `task-status-markers`, as in `### 1. [Done]🔴 [Important][refactor] <title>`.

- **In the finding's body**, separate the outcome and evidence with a blank line.
  - `APPLIED (<sha>)` names the fix commit's SHA and pairs with a `[Done]` heading.
    - For a TDD fix, cite the covering test and evidence file below the outcome.

    - Below it, for a code finding, add `**Fix anchor**: <fix sha> <path>:<start>-<end> RIGHT`, with the path from the finding's **Anchor** line.

    - Print that range with `~/unix-utils/configs/agents-cli/scripts/review-verdict/get-fix-anchor-range.py <fix sha> <path>`, run in the fixed repo.

    - When that script exits 1 because the fix removed the file or left it unchanged, write no Fix anchor and say why below the outcome.

  - `SKIPPED (<reason>)` explains why the fix was skipped. Later runs exclude it until the human writes a new `AI!:` or `AI:` mark.
  - `INVALID (<why>)` records why the agent judged the finding wrong. Put its evidence directly below. Later runs exclude it like `SKIPPED`, preventing duplicate entries.

Parse verdict marks with [parse-ai-markers](../parse-ai-markers/SKILL.md).

Use the read-only `resolve` operation of [record-learning](../record-learning/SKILL.md) to determine the outcome and decider. Finalize under the [verdict selection rules](#verdict-selection-and-reopening).

Submit the [learning record](../../formats/learning-record.md) to [record-learning](../record-learning/SKILL.md). If the append fails, follow [the retry rules](references/outcome-reopening-and-failures.md).

**A selection mark occupies the same slot `[Done]` takes.**

- For an applied fix, replace the mark with `[Done]` as in `### 3. [Done]🟡 [Recommended][refactor] ...`.
  - For `[AI!: <message>]` or `[AI! <message>]`, preserve the message in the body as `APPLIED (<sha>) - per the note: <message>`.

- If the fix failed, keep the mark for retry. See §4.1 if the commit succeeded but verification failed.

- For an invalid finding, remove the mark. The `INVALID` line makes the finding final.

- For a skipped finding, remove the mark. The `SKIPPED` line makes the finding final.

[`references/design-rationale.md`](references/design-rationale.md) explains why there are two marks.

After local fixes, call [review-fix-diff](../review-fix-diff/SKILL.md) once per changed checkout with only `selected_reviews` and the diff from its saved base. Skip empty selections. Report returned paths, findings and failures in §6.

## 6. Close with a report

Use [test standards](../test-standards/SKILL.md) to choose the validation command in §2.

After §4.1, validate the §2 test command using [`references/validation-receipts.md`](references/validation-receipts.md).

The quality-gate handoff and stack mode handle their own final validation under [`references/lens-dispatch.md`](references/lens-dispatch.md) and [`references/stack-mode.md`](references/stack-mode.md).

- Report failures without fixing them. Under a separate heading, list each failing test and the commit range covered.
- If §2 under `--auto` found no test command, report `full suite: not run (no test command)` as a failure. Never report a clean run.
- Stack mode uses per-branch Validate and CI. A standalone `--marked-in` run uses ordinary current-branch validation.

Write one line per finding. Never give only an ID, count or SHA.

Use `<lens>#N (<file>:<lines>) - <one-line recap of what the finding says> → <outcome>`.

For merged findings, use `quality-gate#N [<lens>] (<file>:<lines>) - ...`. Include the verdict file in marked mode.

- For **Applied**, report `APPLIED (<sha>)`.
- For **Skipped**, report `SKIPPED (<reason>)`.
- For **Invalid**, report `INVALID (<why>)`. Never count it as a failure.
- For **Failed to apply**, state exactly what a retry requires.
  - If the judge errors, stalls or returns an unreadable ruling, list a judge failure here. Keep the mark and create no record.
  - Follow Runs that produce no outcome in `references/outcome-reopening-and-failures.md`.

Report the fix verification status and any corrective commits. Pass unselected findings and the selection mode to [record-learning](../record-learning/SKILL.md), and include TaskList IDs for new scouts.

In marked mode, also report one line per tree branch and stopped subtree, per [`references/stack-mode.md`](references/stack-mode.md).

Report how long the fixes took and how many checks ran, following the receipt reference.

If a skill invoked this run, return the same evidence with the finding list and final validation result or handoff.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it. Follow the steps above and regenerate the diagram whenever the flow changes.
