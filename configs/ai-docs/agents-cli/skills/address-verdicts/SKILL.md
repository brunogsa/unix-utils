---
name: address-verdicts
description: "Apply verdict_*.md findings, marking each APPLIED/SKIPPED in place; no args applies [AI!]-marked ones. Triggers: /address-verdicts, 'address the verdicts', 'apply the [AI!] findings', 'apply the review findings', 'work through the refactor verdict'."
---

## Usage

```
/address-verdicts [<which ones> | --marked-in <verdict-file>] [--auto] [--test-cmd <cmd>] [--no-verify-fixes]
```

`<which ones>` selects which findings to work. It matches, in this order:

- `all` - every finding in every located verdict file, on the current branch.
- A lens name, `refactor`, `auto-review`, `test-sdd`, `metrics`, `scout`, or `quality-gate` - every finding in that lens's file only.
  - `quality-gate` selects every finding in the newest merged file. A lens name selects the findings of whichever source §1 picks for it, merged or standalone.

- A severity floor, e.g. `important`/`important+` (also `recommended+`, `nit+`) - every finding at or above it, only when the report labels severity (see §2).

- An explicit list of finding identifiers - numbers, titles, or file:line, as the report names them.
  - A verdict file path inside the list pins that exact generation, instead of §1's newest-per-lens default.

`--auto` and `--test-cmd` serve a caller with no human standing by.
With `--auto`, follow `references/auto-selection.md` for rulings and explicit lists.

- `--no-ask` and `--auto-solve` are retired: stop before any work, change no file and post no reply, with an error naming `--auto`, such as `--no-ask is retired; use --auto`.

- `--test-cmd <cmd>` - the test command, supplied rather than inferred, so §2 has nothing left to ask about.

- `--no-verify-fixes` skips the independent fix review in §4.1. The normal proof and validation checks still run.

## What this is

Read numbered headings, routing tags, and previous outcomes with the public [finding grammar](../write-review-verdict/SKILL.md). Skills such as `/refactor-check`, `/compare-plan-and-tests`, and `/quality-gate` use this apply step's routing, commit, and annotation rules.

`/quality-gate` marks its verified verdict and calls this skill with `--marked-in` and `--auto`. It can also pin an explicit list for required planned tests.

## 1. Locate the verdict files

When `address-pr-comments` supplies an in-session `pr-comments` handoff, follow
[Apply PR-comment findings](references/pr-comments-handoff.md) before file
discovery. It pins one verdict and its finding IDs and defines when to return.

**Marked mode** (empty arg or `marked`): read [`references/stack-mode.md`](references/stack-mode.md) now and follow it.

- It replaces the rest of this section - every `verdict_quality-gate_*.md` counts, not the newest per lens.
- It wraps §2-§5 in a per-branch loop: merge, validate, push, watch CI.

**`--marked-in <verdict-file>`** uses one file on the current branch. Follow [single-file selection](references/marked-selection.md#one-verdict-file) before §2.

Other selections work on the current branch. Use [`references/locate-lens-files.md`](references/locate-lens-files.md) to locate lens files. Only stack mode can push.

## 2. Resolve `<which ones>`, and the test command

Match the arg against §1's located files. For either marker selection, use [`references/marked-selection.md`](references/marked-selection.md).

Resolve the [required planned-test exception](references/auto-selection.md#required-planned-tests) before applying marker instructions or asking about them.

Ask ONE clarifying question, with your recommended reading, on:

- An identifier that matches more than one finding.
- A severity floor the report doesn't actually label.
- A lens name that looks like a typo.
- An `[AI!: <message>]` whose instruction still leaves a choice open, or contradicts the finding in a way the message does not settle.

Never guess past an ambiguity - a wrong guess works the wrong finding silently.

A severity floor compares the `Important`/`Recommended`/`Nit` tag in a finding heading, most to least in that order.

A legacy verdict written with `HIGH`/`MEDIUM`/`LOW` still reads as `Important`/`Recommended`/`Nit` until 2026-12-31, after which only the new tags count; the record carries the mapped severity ([`references/mark-grammar.md`](references/mark-grammar.md), Legacy severities).

A finding with an outcome line and no mark written since is never selected, by any selection (`references/mark-grammar.md`, Marks that are not acted on). Deleting the outcome line reopens it.

A TDD finding needs a test command for RED and GREEN (§4). Infer it from the repo's declared runner and bundle any missing-command question into §2.

**Under `--auto`, nothing above prompts.** The AI judge rules each ambiguity instead, and the finding ends as the `--auto` rules in Usage say; the run continues.

A missing test command under `--auto` skips only findings that need one - refactor-lens findings still apply, since that agent brings its own green-before-and-after check.

## 3. Seed the whole tasklist upfront - one entry per lens, never one per finding

Before applying, create one entry per lens that contributed a finding to §2's selection - the list is the run's whole timeline, so nothing appears later.

```
 <id>. [#<returned-id>][Task] Apply all <N> <lens> findings
```

A merged-file finding joins the entry its heading tag names (`### 1. 🔴 [Important][refactor] <title>`: `auto-review`, `refactor`, `test-sdd`, `metrics` or `scout`), never a `quality-gate` entry. A heading with none of the five is an ambiguity: ask, or under `--auto` the judge rules it and annotates `SKIPPED (no lens tag)` when it cannot place it.

Seed in this order: **`test-sdd`, `auto-review`, `refactor`, `metrics`, then `scout`**. Use it to break dispatch ties after prerequisites.

A lens with no finding gets no entry. A lens is `in_progress` while any of its findings is in flight.

**One entry per lens, whoever invoked this skill** - except in marked mode, where `references/stack-mode.md` seeds one per branch and lens.

Each entry names its dispatched count.

Add one closing `[Reminder]` entry for the final report (§6), so a mid-run compaction can't silently skip the wrap-up.

## 4. Apply findings in serial batches

Classify every selected finding before the first dispatch. Dispatch the batches serially, since they commit to the same branch.

**Classify each finding by what it edits, not by which lens found it.** The bullets below are the default for a code finding; a non-code finding overrides them.

A finding whose target is a document, spec, plan, prompt-markdown, `SKILL.md`, agent file, comment, rename, file move, config value, or frontmatter value goes to `direct-coder`, whichever lens reported it.

A `test-sdd` finding whose planned test covers prose is **not written at all**. Annotate it `SKIPPED (tests prose, which AGENTS.md forbids)`.

**Carry an `[AI!: <message>]` (or `[AI! <message>]`) into the dispatch verbatim.** Use [marker provenance](references/marked-selection.md#ai-marker-provenance) for attribution.

- The message wins over the finding's suggested fix.
- Classify the finding by what the fix edits once the message is applied, so a message can move it to another agent.

- For a quality-gate required-test fallback, follow the [caller exception](references/auto-selection.md#required-planned-tests).

Each dispatch carries every assigned finding's verdict path, identifier, scope, and evidence, plus the test command from §2.

Resolve any Sites file before grouping, per [`references/sites-dispatch.md`](references/sites-dispatch.md).

Use [`references/lens-dispatch.md`](references/lens-dispatch.md) to route findings, define TDD units across lenses, and order batches. Keep the refactor and direct-coder routes for their own work.

The agents commit under `commit-standards`. Confirm every reported SHA exists and covers the finding it claims.

**A dispatched agent that judges its finding wrong does not apply it.** It commits nothing and returns an invalid ruling: why, plus brief evidence a human can verify (a `path:line`, command output or doc link).

Main writes `INVALID (<why>)` into the finding's body with an Edit call, evidence directly below it, so the line lands in the transcript. The finding is never scored failed.

Verify each finding against its commit diff and proof. A missing result, unrelated SHA, or proof that misses its case is a failed apply with no final outcome.

**Score a partial batch per finding.** Send only landed fixes with verified apply proof to §4.1.

### 4.1. Judge the landed fixes once

Follow [fix verification](references/fix-verification.md) after the initial batches in each checkout. Finish §5 for the held fixes after that step. Route new scouts from this step or any apply dispatch to TaskList.

## 5. Annotate each finding when its outcome is final

Record final skips and invalid rulings as each batch returns. Save pending evidence for landed fixes until §4.1 settles them.

- **In the finding's heading**, a `[Done]` prefix right after the number, before the severity and lens tags: `### 1. [Done]🔴 [Important][refactor] <title>` - the `plan-status-markers` convention.

- **In the finding's body**, the outcome and evidence, blank-line separated:
  - `APPLIED (<sha>)` - the fix commit's SHA, pairs with a `[Done]` heading.
    - For a TDD fix, cite the covering test and evidence file below the outcome.

    - Below it, for a code finding, add `**Fix anchor**: <fix sha> <path>:<start>-<end> RIGHT`, with the path from the finding's **Anchor** line.

    - Print that range with `~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/get-fix-anchor-range.py <fix sha> <path>`, run in the fixed repo.

    - When that script exits 1 because the fix removed the file or left it unchanged, write no Fix anchor and say why below the outcome.

  - `SKIPPED (<reason>)` - why not applied; final - no later run selects it until the human deletes the line.
  - `INVALID (<why>)` - the agent judged the finding wrong, with its evidence directly below; held out of every later run exactly like `SKIPPED`, so no later run writes a second one.

Parse verdict marks with [parse-ai-markers](../parse-ai-markers/SKILL.md). Use the read-only `resolve` operation of [record-finding-outcome](../record-finding-outcome/SKILL.md) to determine the outcome and decider, then finalize under the [verdict selection rules](references/mark-grammar.md).

Submit the final finding to [the outcome recorder](../record-finding-outcome/SKILL.md); a failed append: [`references/outcome-reopening-and-failures.md`](references/outcome-reopening-and-failures.md).

**A selection mark occupies the same slot `[Done]` takes.**

- Applied: replace the mark with `[Done]` (`### 3. [Done]🟡 [Recommended][refactor] ...`).
  - For `[AI!: <message>]` or `[AI! <message>]`, keep the message in the body line: `APPLIED (<sha>) - per the note: <message>`.

- Failed: keep the mark for retry. See §4.1 for a fix that committed before verification failed.

- Invalid: remove the mark. The `INVALID` line makes the finding final.

- Skipped: remove the mark. The `SKIPPED` line makes the finding final.

Why two marks: [`references/design-rationale.md`](references/design-rationale.md).

## 6. Close with a report

Choose the §2 validation command under the global local-suite eligibility rules. After §4.1, validate the §2 test command using [`references/validation-receipts.md`](references/validation-receipts.md). The quality-gate handoff and stack mode own their final validation, per [`references/lens-dispatch.md`](references/lens-dispatch.md) and [`references/stack-mode.md`](references/stack-mode.md).

- Red is reported, never fixed: list each failing test and the commit range covered, under its own heading.
- No test command (§2 under `--auto`): report `full suite: not run (no test command)` as a failure, never as clean.
- Stack mode uses per-branch Validate and CI. A standalone `--marked-in` run uses ordinary current-branch validation.

One line per finding - never a bare id, count, or SHA alone: `<lens>#N (<file>:<lines>) - <one-line recap of what the finding says> → <outcome>`. A merged-file finding reads `quality-gate#N [<lens>] (<file>:<lines>) - ...`, plus its verdict file in marked mode.

- **Applied** - outcome is `APPLIED (<sha>)`.
- **Skipped** - outcome is `SKIPPED (<reason>)`.
- **Invalid** - outcome is `INVALID (<why>)`, never counted as failed.
- **Failed to apply** - outcome names exactly what it needs to retry.
  - A judge that errors, stalls or rules unreadably is listed here as a judge failure, with no record and the mark kept.
  - Rule: `references/outcome-reopening-and-failures.md`, Runs that produce no outcome.

Report the fix verification status and any corrective commits. Pass unselected findings and the selection mode to [record-finding-outcome](../record-finding-outcome/SKILL.md), and include TaskList IDs for new scouts.

In marked mode, also report one line per tree branch and stopped subtree, per [`references/stack-mode.md`](references/stack-mode.md).

Include measured apply timing and verification counts per the receipt reference. Invoked by a skill, hand back the same evidence with the finding list and final validation result or handoff.

## 7. Done marker

After every other step, including §6's report, print this as the last line of your main-session output, alone on its own line:

`<!-- claude-done: address-verdicts[ scope=<base>..<head>] -->`

- Add `scope=<base>..<head>` when the commit range this run applied is known.

- The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

- Print it only when this skill owns the run (the developer invoked it directly); when another skill invoked it in-session, print no marker and hand back to that skill.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
