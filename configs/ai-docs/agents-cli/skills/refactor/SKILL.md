---
name: refactor
description: "USE for an end-of-branch refactoring sweep over unpushed/uncommitted changes - dispatches the code-reviewer agent to write a report the user applies later. Triggers: 'refactor this', 'clean up', /refactor, or another skill's dispatch."
---

# Simplify Unpushed & Uncommitted Code

Detect refactoring opportunities in unpushed/uncommitted code and write them to a report the user applies later.

**Report only** - this skill analyzes and reports; it never edits code. Applying selected findings is a separate step the user initiates.

`refactor` names two things with opposite write contracts - this skill, and the `refactor` **agent** (`~/.claude/agents/refactor.md`), which applies one already-accepted finding under a test gate.

A caller wanting this skill's report dispatches `subAgent=code-reviewer`, never `subAgent=refactor` - the latter silently turns a report-only leg into an editing one.

## When to invoke

Direct `/refactor` invocation, phrases like "refactor this" / "clean this up" / "simplify what I just wrote", or dispatch from another skill's flow (e.g. `/implement`'s batch-end tail).

**NOT for in-task cleanup.**

- RED-GREEN-REFACTOR already covers in-task local cleanup (rename a variable, extract a helper, restructure within the task).
- Invoking `/refactor` mid-task is both more expensive and more likely to over-abstract on partial visibility.

**Exceptions where mid-branch is OK:**
- The branch produced an obvious large duplication and you want to dedup before adding more on top.
- A naming choice in an early task turned out wrong and is propagating; rename now before the cost compounds.

## Usage

`/refactor [--metrics] [<path-or-glob>]`

- No argument: scan all unpushed + uncommitted files
- With argument: scan only the specified path(s)
- `--metrics`: also measure the branch's size, nesting, complexity and duplication, so findings cite measured values.
  - Off by default, because `/quality-gate` measures in its own `metrics` leg; without the flag the skill runs exactly as before.

## Process

### 1. Identify Target Files

With a user-provided path/glob argument, pass it as the script's optional trailing path argument (below). Otherwise call the script with no path arguments to cover the whole repo.

Mint a work dir, then call the script:

```bash
work_dir=$(mktemp -d <scratchpad>/refactor.XXXXXX)
bash ~/.claude/skills/refactor/scripts/prep-refactor-context.sh [--base-ref <ref>] "$work_dir" [<path>...]
```

A caller-given `--base-ref <ref>` wins; otherwise base resolution tries `@{upstream}` first, falling back to `~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.sh` -- see the script's own `if`/`else` for the exact fallback and its failure message.

Without that fallback the unpushed half either dies on `fatal: no upstream configured` or yields nothing, and the run writes a near-empty report that reads as "nothing to refactor".

If the script reports nothing to refactor, inform the user and stop.

**With `--metrics` only**, measure once from the repo root, after step 1:

```bash
base=${BASE_REF:-$(git rev-parse --abbrev-ref --symbolic-full-name "@{upstream}" 2>/dev/null || ~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.sh)}
~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py --diff "$base...HEAD" --session-id <session id> > "$work_dir/quality-metrics.json"
```

- `BASE_REF` is a caller-given `--base-ref`; otherwise the fallback is the one step 1's script uses.

- `<session id>` is the path segment just above `scratchpad` in your scratchpad path; omit the flag when you have none.
  - [Why] Only the main session's id keys the per-session tool map, so without it every metric uses global tools.

- `--diff` measures committed changes only, so uncommitted edits carry no measured value.

- Exit 0 and exit 1 both leave valid JSON (1 is a violation or an open ask); on exit 2 or any other failure, write `not-available: <reason>` to the file.

### 2. Dispatch code-reviewer to detect opportunities

**Before dispatch, mint the report path.** Run `git branch --show-current` as its own call and replace each `/` in the branch name with `-` yourself. Then run `date "+verdict_refactor_<branch-slug>_%Y-%m-%d_%H:%M.md"` once, with that slug written literally, and treat the output as `$VERDICT_PATH` in CWD (NOT `/tmp/` - the user reviews it alongside the diff in their editor).

- The branch name sits before the timestamp so multiple PRs run in series, each on its own branch, produce verdict files that stay distinguishable at a glance.
  - Slashes are swapped for hyphens since a raw `/` in the branch name would create a subdirectory instead of a filename.

- The `verdict_` prefix is mandatory, not cosmetic - `~/unix-utils/configs/ai-docs/agents-cli/hooks/check-reviewer-writes.sh` denies every other basename at exit 2.

- It reads `verdict_` and not `report_`/`findings_` because the Claude Code harness intercepts those two before any hook runs; the guard's own header records that.

- Use that exact filename in every reference below. One file per `/refactor` invocation; never reuse a prior run's path.

**Dispatch** `agent(subAgent=code-reviewer, title=Refactor-lens review)` - report-only by construction. In the prompt:

- Run in the **background** (the default) -- the UI still surfaces progress, and the harness delivers the findings report on completion.

- Hand it `$work_dir` and the four file names step 1 wrote there (`diff`, `changed-files.txt`, `untracked-files.txt`, `commit-messages.txt`) -- tell it to read them from disk, not re-run git commands.

  - State why: reading a file from disk costs ~12.5x less than admitting a fresh tool result into context, so re-running step 1's probes is the expensive path to avoid.

- With `--metrics`, name `$work_dir/quality-metrics.json` as a fifth file to read.
  - Tell it to cite a measured size, nesting, complexity or duplication value with its label, never an estimate, and to say a value was not measured when the file reads `not-available`.

- Include the analysis constraints below verbatim.
- Instruct it to **write the complete report to `$VERDICT_PATH`** (overwrite if exists) and make no other edits - the guard enforces this; stating it stops a wasted blocked-write attempt.

#### Analysis constraints (passed to code-reviewer)

- Load and apply principles from `~/.claude/CLAUDE.md` and the `code-standards`, `test-standards`, `doc-standards` skills.

- Focus only on code touched by unpushed commits or uncommitted changes - the recently-modified surface, nothing beyond it.

- Preserve behavior exactly: propose changes to *how* the code reads, never *what* it does. No behavior changes, no formatting-only churn, no new features, no refactors outside the changed files.

- Simplify for clarity, not brevity: reduce needless complexity and nesting, eliminate redundant code and dead abstractions, consolidate related logic, and drop comments that only restate the code.

- When changed code duplicates logic, the finding lists every copy across the repo (grep count plus paths), and its fix covers all of them.
  - This is the one exception to "no refactors outside the changed files", since a fix that dedups only this diff's copies leaves the older ones to drift.

- When changed code re-implements a helper, type or enum the repo already has, raise a finding naming the existing one by `path:line`, found by grep before flagging.
  - When several existing ones match, name each by `path:line`.

- When changed code places logic at the wrong layer, raise a finding naming the layer it belongs to, such as a query inside a UI component belonging to the data-access layer.
  - When the repo declares no layers, first dispatch a subagent to infer them per `~/.claude/skills/metrics-review/references/metrics-lens.md` section 2.
  - Pass its `layers_inferred_<timestamp>.yaml` path to the reviewer, and label the layer in the finding "inferred, not declared".

- When the repo splits on a convention (naming, file layout) and the changed code follows one side, the fix aligns only the changed code; never migrate the other side's files.
  - Count both sides (grep count plus paths) and list the other side as a scout line in the return, so the user decides later whether to migrate it.

- Prefer explicit, readable code over compact code - avoid nested ternaries in favor of `if`/`else` or `switch` for multi-way branches.

- Keep the balance - do NOT over-simplify: no clever one-liners, no merging unrelated concerns into one function, no stripping helpful abstractions, no trading readability for fewer lines.

- Classify each finding as **subjective** or **mechanical**:
  - **Subjective**: naming, decomposition, architecture, layered-architecture violations, guideline alignment -- things only a context-aware reviewer can judge
  - **Mechanical**: unused imports/variables, dead code/exports, cyclomatic complexity, circular dependencies, missing type annotations -- things a linter could catch deterministically
  - For mechanical findings, prefix the finding's title with `[LINTER GAP]`, per the exact composition order in the schema below

- Write the complete findings report to `$VERDICT_PATH` (overwrite if exists) per the schema below.

#### Persist full findings to the file (avoid return-message truncation)

Subagent return messages are capped and **WILL truncate long lists** -- the user has hit this before. To make findings readable:

- The report file at `$VERDICT_PATH` is the source of truth (overwrite if exists).
- The subagent's return must contain only: total count, file path, and one title line per finding.
  - Format: `1. <file>:<lines> - <one-line title>`. No code blocks in the return.

  - Each split-convention scout follows as `Scout: <convention> - <N> files on the other side: <paths>`.

- If the file is missing or empty after the agent returns, treat the run as failed and re-invoke (do not proceed from the truncated return alone).

#### Per-finding schema (inside `$VERDICT_PATH`)

Each finding's heading stamps severity right after the number, with its farol before it: `### N. 🟡 [Recommended] <title>`.

When the finding is also `mechanical`, `[LINTER GAP]` follows the severity tag: `### N. 🟡 [Recommended][LINTER GAP] <title>`.

`/address-verdicts` prepends its own `[Done]` in front of both once it applies the finding -- its own §5 rule places `[Done]` right after the number, before any severity tag.

The resulting order, top to bottom: `[Done]` (if applied), then the farol and severity tag, then `[LINTER GAP]` (if mechanical), then the title -- e.g. `### 5. [Done]🔴 [Important][LINTER GAP] <title>`.

The title is the `` `path:start_line-line` `` anchor, same as auto-review: `### N. 🟡 [Recommended] \`path:start_line-line\``.

The body follows `~/.claude/skills/code-review-pipeline/references/local-review-template.md` exactly - bold priority tag, one-sentence summary, **Suggestion**, **Trade-off of not doing it** - so point at its worked example rather than re-deriving the shape.

- Tag per the "Priority tags" section of `~/.claude/skills/code-review-pipeline/references/review-principles.md`: Important -> IMPORTANT, Recommended -> RECOMMENDED, Nit -> NIT.
- Prefer a `diff` block in **Suggestion** for a multi-file move.
- Write in English.

The tag is chosen by the finding's kind, never by a felt severity, stamped into the heading right after the number:

- `Important` -- code behavior is wrong or unguarded (correctness, security, data loss, contract break).
  - [Why] A defect that ships or persists outranks everything else.

- `Recommended` -- a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.
  - [Why] Behavior is right today, but wrong text misleads the next reader and a test gap hides the next regression.

- `Nit` -- behavior unchanged and nothing outdated: structure, naming, duplication, readability, wording.
  - [Why] A refactor that changes no behavior costs nothing if left undone, so it is never `Important`.

After writing `$VERDICT_PATH`, run `python3 ~/.claude/skills/code-review-pipeline/scripts/check-finding-bodies.py "$VERDICT_PATH"`.

- On exit 1, rewrite only the flagged bodies to fit (cut prose, never drop Suggestion or Trade-off) and re-run, at most twice.
- Report any violations still remaining in the chat index rather than looping.

### 3. Present the report - report only, stop here

After the agent returns:

1. `Read` `$VERDICT_PATH` end-to-end - do **not** rely on the return summary, it is truncated by design.
2. Present a **compact index** in chat: numbered list, one line per finding.
   - Format: `<file>:<lines> - <one-line title>`.

   - Do not inline the Suggestion -- the user has the full file open.

3. Tell the user the full report is at `$VERDICT_PATH` and invite them to open it (`tail -f` or editor) for the rich detail.
4. File each `Scout:` line of the return as its own `[Scout]` tasklist entry, carrying its count and paths.

**Stop here - this skill does not apply findings.** The user decides later which to act on.

Applying is `/address-verdicts`' job: it globs `verdict_refactor_*.md` and routes each finding to the `refactor` agent, which applies it under a test gate.

A reader sent to a generic edit flow would have to reproduce that gate by hand.

Do not create apply-tasks or edit code as part of `/refactor`.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
