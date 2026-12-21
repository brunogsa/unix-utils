---
name: doc-standards
description: "USE PROACTIVELY before you write, edit, or review any doc, comment, or log statement - standalone .md files (design docs, ADRs, READMEs, CLAUDE.md/SKILL.md), code comments/JSDoc/docstrings, and logger calls. Not for pure reading."
user-invocable: false
instructions-budget: 36
---

# Doc Standards

These rules apply to all documentation. Some include paired examples.

## What a comment may say

### Only the keep-list kinds - never history, never mechanics

- [Instruction] **CRITICAL: Write or keep a comment in files you edit this session only if you can identify its keep-list kind.** Delete all other comments, including uncertain cases.
  - [Why] Comments can fall behind the code. Copying an explanation of a workaround can mislead new callers.
  - [Example] (i) a legal or license header.
  - [Example] (ii) surprising behavior a dependency, platform, vendor or protocol forces on us and we cannot change.
  - [Example] (iii) a comment that suppresses a lint rule about style alone.
  - [Example] (iv) a doc comment defining a public API contract. Script or hook usage comments and docstrings fall outside the keep-list.
  - [Example] (v) a link (issue, RFC, LLD/spec/ADR, `path:line`) when the code cannot express a constraint and readers would benefit from the full explanation.

  - [Example] (vi) a stakeholder business rule no name, type or test can express, with its ticket link.
  - [Example] (vii) a directive a tool reads, such as a shebang, build tag, encoding, type-checker or coverage pragma, or bundler magic comment.
  - [Example] (viii) address-ai-comments' `INVALID (<why>)` line above an `AI!` marker it rejected.

  - [Example] Kind (v) shows how to replace a redundant comment with a link.

```ts
// Bad - restates what the code says
// Only fires on landing view
const q = useQuery({}, { enabled: view === 'landing' });

// Good - a link to where the constraint is explained
// Batching rule: docs/designs/errors-lld.md#summary-batching
const q = useQuery({}, { enabled: view === 'landing' });
```

- [Instruction] Recheck stale or incorrect comments against the keep-list. Delete those that fail and reword only those that pass.
  - [Why] A redundant comment can go stale again even after a rewrite.

- [Instruction] If our code surprises readers, clarify it instead of adding a comment. Use clearer names, extract a helper, add a type or reorganize the code.
  - [Why] A comment can go stale and leaves readers guessing when they encounter the same code elsewhere.

- [Instruction] Replace `do not remove` with a low-cost type, runtime, test or lint check. Otherwise keep a kind (v) link or delete the comment and report the unenforced constraint.
  - [Why] When only a comment describes a constraint, nothing warns you if the code breaks it.

- [Instruction] Never suppress a correctness or safety lint rule in a comment. Fix the violation or file a `[Scout][Important]` and report the lint failure.
  - [Why] A suppression hides the defect from everyone who relies on the lint result.

- [Instruction] **CRITICAL: Put history in the commit message body.** Keep PR numbers, "main used to", and refactor notes like "(was previously inline)" and "(moved here from X)" out of source.
  - [Why] The commit records what happened at the time. A source comment can mislead readers after later edits.

[Example]
```ts
// Bad - history (rots on next commit):
// excludeFlowCodes overrides flowCode - replicates main's last-spread-wins (PR #2034).

// Bad - what the code does (the reader can see it):
// loop over the conditions and push to the array

// Good - behavior forced by a dependency we cannot reshape:
// Prisma's typed builder emits `payload #> ARRAY[...]::jsonb`, which the planner
// cannot match to our partial index; switching syntax degrades to a Seq Scan.
```

### Phrasing that survives refactors

- [Instruction] Describe the *purpose* or the case a guard prevents. Avoid *current state* wording such as "stays", "now", "currently", "as of today", and "we just".
  - [Why] The purpose can stay the same through a refactor. A description of the current state can quickly become inaccurate.

  - [Example] Replace `// Value stays '_loadingDeadlineMs' - browser specs hardcode this URL literal` with `// The vendor SDK requires this exact name: https://vendor.example/docs/loading`.

## Comment formatting & fencing

### Comment line formatting

- [Instruction] At the end of a batch, check the formatting of only the source comments that changed and qualify for the keep-list.
  - [Why] Reviewers waste time formatting comments they will delete.

- [Instruction] Give `comment-format-fixer`, `markdown-standards-fixer`, and the density scripts only files this session created or modified through `Edit` or `Write`.
  - [Why] `--changed-only` limits lines, but an untouched file can still make old violations look like this session's work.

- [Instruction] Use plain ASCII separators like `=`, `-`, and `|` in code comments. Avoid all Unicode box-drawing characters, including `─` (U+2500), `━`, `═`, and `│`.
  - [Why] Humans don't type these by hand, so they read as AI-written and break in terminals, diffs, and grep.

[docs-review](../docs-review/SKILL.md) runs the batch-end check. [Comment formatting](references/comment-formatting.md) explains the fixes, supported languages and Python docstring exception.

## Self-describing comments

AGENTS.md requires comments and test titles to make sense without the conversation that produced them.

- [Instruction] Cite sources by file path, URL or named anchor. Avoid symbol names alone and IDs readers must look up, except for a document's own step numbers and anchors.
  - [Why] Readers must search for bare names, and a lookup number can point to the wrong item after renumbering.

  - [Example] Spell out the behavior instead of citing `UTAC-N`, `DTAC-N`, `Req-N`, `Task-N`, `XYZ-X`, `BR-N` rules, `PR-N` premises, `D-N` decisions, `R-N` risks or `OQ-N` open questions.

  - [Example] Replace `see handleRetry` with `handleRetry` in `src/net/retry.ts`, or `[HLD → Riscos](./hld.md#riscos)`.
  - [Example] An HLD or LLD may cite its own `D-`/`PR-`/`R-`/`OQ-` items within that document, as `design-docs` allows.

- [Instruction] Cite only sources the reader can open. Summarize uncommitted scratch files inline, including any task names or terms defined only there.
  - [Why] Only the author can open an untracked evidence file.

  - [Example] Replace the untracked reference `// see proof_erp-empty-stage.md §9` with `// Stage proved the ERP rejects an all-bonused, kit-less payload.`

  - [Example] Omit `// until the schoolErrors task reports it`. The ticket already tracks the deferred work.

- [Instruction] State rules in plain language in every runtime string, including test titles, error messages and logs. Omit requirement IDs and source paths.
  - [Why] Readers of test output, stack traces and log queries cannot follow the path, and it makes the rule harder to see.

  - [Example] This test title includes a requirement ID and a path in its output. `it('rejects entrega.local="M" when tipoContrato is Loja Virtual (BR-002 - docs/designs/sync-agreements-pic1.9_hld.md §5.6)')`.

  - [Example] Use `it('rejects entrega.local="M" when tipoContrato is Loja Virtual')` with `// BR-002 - docs/designs/sync-agreements-pic1.9_hld.md §5.6` above it if the source is worth citing.

- [Instruction] When readers need the source, cite it in a code comment next to the runtime string.
  - [Why] Editors can open the path while reading the code.

- [Instruction] Omit environment-specific record identifiers from runtime strings, including contract, order and ticket numbers observed in one run.
  - [Why] A refresh or deletion can leave readers searching for a record that no longer exists.

  - [Example] Replace `it('accepts a mixed payload (SGE accepted on stage, contract 2026000137)')` with `it('accepts a payload mixing a priced material with an all-bonused, kit-less one')`.

- [Instruction] Expand project acronyms and other shorthand. Show actual values in place of abstract calls that represent them.
  - [Why] New team members may lack the context to decode shorthand, and existing members can forget it.

  - [Example] Expand `SA` / `SAP` to `sales_agreement` / `sales_agreement_product`. Show `"12345678000195" + "12.345.678/0001-95"` in place of `digits + formatCnpj(digits)`.

- [Instruction] Use "engineers" or "on-call" for technical readers. Reserve "ops" for the non-engineering operations team.
  - [Why] A comment that says "ops" points the reader at the wrong team.
  - [Example] Replace `// vendor quirk: ops see this field empty` with `// vendor quirk: on-call engineers see this field empty`.

## Logs

When writing, editing, or reviewing logging, read [logging standards](references/logs.md).

## Standalone doc files

Before handing over a document you wrote, use [check-doc-format](../check-doc-format/SKILL.md). It defines the Markdown and JSON checks, what to compare and which scratchpad files to exclude.

For a full ADR/HLD/LLD/spec/plan or a JSONC payload schema, load **`design-docs`** for document selection, templates, a worked example, and rules on ownership and level of detail.

- [Instruction] Find and update related documentation as part of the same change.
  - [Why] Reviewers need current docs to assess the change. Updates left for "later" often never happen.

### What a doc should and shouldn't contain

Use [doc-sections-standards](../doc-sections-standards/SKILL.md) for the glossary, executive summary, appendix and page length.

- [Instruction] State the conclusion first in the document and each section, then give the supporting evidence (BLUF).
  - [Why] NN/g eye-tracking shows readers scan in an F-pattern and often stop before reaching a late conclusion.

- [Instruction] **CRITICAL: Collapse only material readers consult for reference or already have. Never hide what they need to act or decide.**
  - [Why] Readers can miss a required step or decision if they have to expand a section to see it.

- [Instruction] Describe observable system behavior in an SOP or runbook. Omit code symbols, file paths and line numbers.
  - [Why] On-call engineers rely on what they can observe. Refactors can invalidate code references without changing behavior.

  - [Example] Replace "`SchoolCrmConsumer.handle` (`consumer.ts:88`) adds `cnpj` to the log context" with "every log line of the school sync carries the school's CNPJ - search by it".

- [Instruction] In docs and comments, omit lists that tools can generate on demand, including lists of file paths, callers, dependencies, files or functions.
  - [Why] IDEs, grep and documentation tools can regenerate these lists after a move. A manual copy goes stale.
  - [Example] Omit `// Used by: src/foo.ts, src/bar.ts, tests/baz.test.ts`. Readers can find the callers with grep.
  - [Example] In shared code, replace `// the OMS and Protheus error classifiers match it` with `// error classifiers match this message by regex - grep before rewording it`.

- [Instruction] When a document or script header cites a sibling file for a rule, cite the file that defines the rule. Skip intermediate references.
  - [Why] If the citation is wrong, readers have to search for the rule and guess what it says if they cannot find it.

- [Instruction] Always ask `agent(subAgent=markdown-standards-fixer, title=Fix <doc> markdown)` to verify and correct those citations.
  - [Why] The agent runs check-rule-citations.py and reads both files without loading every candidate into the main context.
