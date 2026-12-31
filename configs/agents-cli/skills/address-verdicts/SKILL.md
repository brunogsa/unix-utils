---
name: address-verdicts
description: "Apply review_*.md findings and mark APPLIED/SKIPPED in place. With no arguments, apply only [AI!]. Use for /address-verdicts, 'address the verdicts', 'apply the [AI!] findings', 'apply the review findings', 'work through the refactor verdict'."
---

## Usage

```
/address-verdicts [<which ones> | --marked-in <verdict-file>] [--auto] [--test-cmd <cmd>]
```

Match `<which ones>` to available findings in order.

- `all` selects every finding in every located verdict file on the current branch.
- Select findings by review type (lens) with `refactor`, `auto-review`, `test-sdd`, `metrics` or `scout`. §1 chooses the merged or standalone file.
  - `quality-gate` selects every finding in the newest merged file.

- A severity floor such as `important`, `important+`, `recommended+` or `nit+` selects every finding at or above it. The report must include severity labels as described in §2.

- An explicit list selects findings by report number, title or file:line identifier.
  - A verdict path selects that exact version. Otherwise §1 chooses the newest file for each lens.

Use `--auto` and `--test-cmd` for unattended runs.

With `--auto`, follow `references/auto-selection.md` for rulings and explicit lists.

- `--no-ask` and `--auto-solve` are retired. Stop before any work. Change no file and post no reply. Return an error naming `--auto`, such as `--no-ask is retired; use --auto`.

- `--test-cmd <cmd>` supplies §2's test command without guessing or asking.

- If given `--no-verify-fixes`, announce its retirement and continue with mandatory judgment.

## How other skills use verdicts

Read numbered headings, routing tags and previous outcomes per the public [finding format](../../formats/finding/FORMAT.md).

`/refactor-check`, `/compare-plan-and-tests` and `/quality-gate`, among others, follow this skill's routing, commit and annotation rules.

`/quality-gate` supplies `quality-gate-run-dir: <RUN_DIR>` and `--marked-in --auto` or explicit planned-test IDs. Check [fix authorization](references/fix-verification.md) before edits.

## 1. Locate the verdict files

For in-session `pr-comments` from `address-pr-comments`, follow [PR handoff](references/pr-comments-handoff.md) before discovery.

The caller identifies one verdict, lists the finding IDs and specifies when to return.

**Marked mode** applies when the argument is empty or `marked`. Read [`references/stack-mode.md`](references/stack-mode.md) now and follow it.

- Skip the rest of this section. Include every `review_quality-gate_*.md`, even older files for the same lens.
- Repeat §2-§5 for each branch with the stack's merge, validation, push and CI watch steps.

**`--marked-in <verdict-file>`** uses one file on the current branch. Follow [single-file selection](references/marked-selection.md#one-verdict-file) before §2.

For other selections, locate current-branch files via [`references/locate-lens-files.md`](references/locate-lens-files.md). Only stack mode can push.

## 2. Preflight

Show the [shared judge notice](../../internal-skills/review-fix-diff/SKILL.md).

For local fixes, ask each review question separately as written during setup.

Default to No. With `--auto`, select none silently. Save chosen `correctness`, `testing` and `refactor` keys as `selected_reviews` in the scratchpad.

If the user selects any review, save `BATCH_BASE_SHA=$(git rev-parse HEAD)` in each checkout before editing. Note existing changes to exclude them. Reuse the saved choices and base on resume.

Match arguments against §1 files. For either marker selection, use [`references/marked-selection.md`](references/marked-selection.md).

Resolve the [required planned-test exception](references/auto-selection.md#required-planned-tests) before applying marker instructions or asking about them.

Ask one clarifying question with your recommended interpretation for any of these cases.

- An identifier matching multiple findings.
- A severity floor absent from report labels.
- A lens name that looks like a typo.
- An `[AI!: <message>]` whose instruction still leaves a choice open, or contradicts the finding in a way the message does not settle.

Never guess and risk silently changing the wrong finding.

For a severity floor, exclude reports with unranked severities. Rank heading tags `Important`, `Recommended`, then `Nit`.

### Verdict selection and reopening

Use the [AI marker format](../../formats/ai-marker.md) for syntax and [record-learning](../../internal-skills/record-learning/SKILL.md) to resolve decisions before writing.

If a fix or the judge fails, follow [outcome reopening and failures](references/outcome-reopening-and-failures.md).

With `--auto`, the judge answers questions without waiting for the developer.

#### Legacy severities

- Read a legacy `HIGH`, `MEDIUM` or `LOW` as `Important`, `Recommended` or `Nit` through 2026-12-31 UTC, and record the mapped severity with source `reviewer`.
  - Legacy tags still appear in active verdicts, so rejecting them breaks ongoing work.

  - Example. `### 1. [HIGH][correctness] ...` applied at `2026-12-31T23:00:00Z` records severity `Important`, source `reviewer`.

- From 2027-01-01 UTC, treat a legacy tag as missing severity. Choose a severity and record its source as `assumed`.
  - Only current tags then reflect reviewer ratings.

- Choose a severity with source `assumed` when a marker's severity falls outside `Important`, `Recommended` and `Nit`. List the marker and its severity in the run's warning.
  - A silent guess hides that the developer's tag was not understood.

  - Example. `# [Critical] AI!: retry once` records one of the three, source `assumed`, and the warning names the marker and `[Critical]`.

#### Marks that are not acted on

- Exclude findings with an outcome line and no newer mark. Assign no work and write no record to avoid duplicating final decisions.

  - Example. A finding with `INVALID (<why>)` and no new mark stays out of `/address-verdicts all`.

- If a finding has an outcome line but its marker remains in the code file, write the missing record and remove the marker. Apply nothing to avoid duplicate records.

- Exclude legacy tags beside `INVALID (` lines. Write no record. List each tag in the run's warning because only the developer can settle the disagreement.

### Reopening and test commands

To reopen a skipped or invalid finding with `AI!:` or `AI:`, follow [outcome reopening](references/outcome-reopening-and-failures.md#reopening-and-missing-evidence).

Test-driven development (TDD) needs a command for the failing (RED) and passing (GREEN) tests in §4. Use the repo's declared runner. If missing, ask with the other §2 questions.

**Under `--auto`, ask no questions.** Dispatch a fresh read-only `reviewer` to resolve ambiguities under [automatic selection](references/auto-selection.md).

If `--auto` lacks a test command, skip only findings that need one. The refactor agent can still apply its findings because it checks tests before and after.

## 3. Create one task per lens before applying findings

Create all §2 entries up front. Never create one per finding.

```
 <id>. [#<returned-id>][Task] Apply all <N> <lens> findings
```

Group merged findings by their heading tag (`### 1. 🔴 [Important][refactor] <title>`). Use `auto-review`, `refactor`, `test-sdd`, `metrics` or `scout`. Never create a `quality-gate` entry.

If none of the five tags appears, ask for clarification. Under `--auto`, the judge decides and records `SKIPPED (no lens tag)` if it cannot assign a lens.

Create entries in **`test-sdd`, `auto-review`, `refactor`, `metrics`, then `scout`** order. Use that order among ready batches.

Omit lenses with no selected findings. Keep each lens `in_progress` while work on any of its findings continues.

**Use one entry per lens for every caller.** In marked mode, `references/stack-mode.md` requires one per branch and lens.

Record each entry's dispatched finding count.

Add one closing `[Reminder]` so §6's final report survives context compaction.

## 4. Apply findings in serial batches

**Classify all selected findings by required edit before dispatch.** Only code findings default to their reporting lens. Non-code edits take precedence.

Run batches serially because they commit to the same branch.

Send document, spec, plan, Markdown prompt, `SKILL.md`, agent file, comment, rename, file move, config value or frontmatter value changes to `direct-coder` regardless of the reporting lens.

**Never write a test for prose.** If a `test-sdd` finding proposes one, record `SKIPPED (tests prose)` under [test standards](../test-standards/SKILL.md).

Send `[AI!: <message>]` or `[AI! <message>]` verbatim with [attribution](references/marked-selection.md#ai-marker-provenance). Developer instructions override suggestions. Generated marks select outcomes. Fixers [choose repairs](../dispatch-and-verify-agent/SKILL.md) before edits.

- Route by required edit.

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

### 4.1. Verify findings and repairs

Follow [fix verification](references/fix-verification.md) per checkout, including questions. Finalize verified outcomes in §5.

Send new scouts from the judge or workers to TaskList.

## 5. Annotate each finding when its outcome is final

Wait for §4.1 before recording any outcome.

- **In the finding's heading**, put `[Done]` immediately after the number and before the severity and lens tags. Follow `task-status-markers`, as in `### 1. [Done]🔴 [Important][refactor] <title>`.

- **In the body**, leave a blank line between outcome and evidence.
  - `APPLIED (<sha>)` pairs the fix commit's SHA with a `[Done]` heading.
    - For a TDD fix, cite the covering test and evidence file below the outcome.

    - For code findings, add `**Fix anchor**: <fix sha> <path>:<start>-<end> RIGHT` below it using the finding's **Anchor** path.

    - Print that range with `~/unix-utils/configs/agents-cli/scripts/review-verdict/get-fix-anchor-range.py <fix sha> <path>`, run in the fixed repo.

    - When that script exits 1 because the fix removed the file or left it unchanged, write no Fix anchor and say why below the outcome.

  - `SKIPPED (<reason>)` explains the skip. Exclude it until the human adds a new `AI!:` or `AI:` mark.
  - `INVALID (<why>)` explains the agent's rejection. Put evidence directly below. Exclude it like `SKIPPED` to prevent duplicates.

Parse verdict marks with [parse-ai-markers](../../internal-skills/parse-ai-markers/SKILL.md).

Use the read-only `resolve` operation of [record-learning](../../internal-skills/record-learning/SKILL.md) to determine the outcome and decider. Finalize under the [verdict selection rules](#verdict-selection-and-reopening).

Submit the [learning record](../../formats/learning-record.md) to [record-learning](../../internal-skills/record-learning/SKILL.md). If the append fails, follow [the retry rules](references/outcome-reopening-and-failures.md).

**Selection marks and `[Done]` share a slot.**

- For an applied fix, replace the mark with `[Done]` as in `### 3. [Done]🟡 [Recommended][refactor] ...`.
  - For `[AI!: <message>]` or `[AI! <message>]`, preserve the message in the body as `APPLIED (<sha>) - per the note: <message>`.

- Keep failed fixes marked for retry. See §4.1 for verification failures after commit.

- Remove marks for invalid or skipped findings. The `INVALID` or `SKIPPED` line makes each final.

[`references/design-rationale.md`](references/design-rationale.md) explains why there are two marks.

After local fixes, call [review-fix-diff](../../internal-skills/review-fix-diff/SKILL.md) once per changed checkout with only `selected_reviews` and the diff from its saved base. Skip empty selections. Report returned paths, findings and failures in §6.

## 6. Close with a report

For every `pr-comments` mode, including finalize, return the [handoff](references/pr-comments-handoff.md) immediately. The caller owns validation and reporting.

Otherwise select §2's command per [test standards](../test-standards/SKILL.md). Validate after §4.1 using [receipts](references/validation-receipts.md).

Quality-gate and stack mode own final validation under [lens dispatch](references/lens-dispatch.md) and [stack mode](references/stack-mode.md).

- Report failures without fixing them. List each failing test and covered commit range under a separate heading.
- If §2 under `--auto` found no test command, report `full suite: not run (no test command)` as a failure. Never report a clean run.
- Stack mode uses per-branch Validate and CI. A standalone `--marked-in` run uses ordinary current-branch validation.

Write one line per finding. An ID, count or SHA alone never suffices.

Use `<lens>#N (<file>:<lines>) - <one-line recap of what the finding says> → <outcome>`.

For merged findings, use `quality-gate#N [<lens>] (<file>:<lines>) - ...`. Include the verdict file in marked mode.

- For **Applied**, report `APPLIED (<sha>)`.
- For **Skipped**, report `SKIPPED (<reason>)`.
- For **Invalid**, report `INVALID (<why>)`. Never count it as a failure.
- For **Failed to apply**, state exactly what a retry requires.
  - If the judge errors, stalls or returns an unreadable ruling, list a judge failure here. Keep the mark and create no record.
  - Follow Runs that produce no outcome in `references/outcome-reopening-and-failures.md`.

Report fix verification status and corrective commits. Send unselected findings and selection mode to [record-learning](../../internal-skills/record-learning/SKILL.md). Include new scouts' TaskList IDs.

In marked mode, also report one line per tree branch and stopped subtree, per [`references/stack-mode.md`](references/stack-mode.md).

Report fix duration and check count per the receipt reference.

Return invoking skills the same evidence, finding list and final validation result or handoff.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it. Follow the steps above and regenerate the diagram whenever the flow changes.
