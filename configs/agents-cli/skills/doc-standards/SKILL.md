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

- [Instruction] **CRITICAL: In files this session edits, write or keep comments only when you can identify their keep-list kind.** Delete the rest, including uncertain cases.
  - [Why] Comments drift from code, and copied workaround explanations can mislead new callers.
  - [Example] (i) a legal or license header.
  - [Example] (ii) non-obvious behavior forced by a dependency, platform, vendor or protocol we cannot reshape.
  - [Example] (iii) a lint suppression whose rule is style-only.
  - [Example] (iv) a doc comment defining a public API contract. Script or hook usage comments and docstrings fall outside the keep-list.
  - [Example] (v) a link (issue, RFC, LLD/spec/ADR, `path:line`) to where a constraint the code cannot express is explained, when the full rationale is worth the pointer.

  - [Example] (vi) a stakeholder business rule no name, type or test can express, with its ticket link.
  - [Example] (vii) a directive a tool reads: shebang, build tag, encoding, type-checker or coverage pragma, bundler magic comment.
  - [Example] (viii) address-ai-comments' `INVALID (<why>)` line above an `AI!` marker it rejected.

  - [Example] Kind (v), bad then good:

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

- [Instruction] If our code surprises readers, clarify it with a rename, extraction, type or restructure instead of a comment.
  - [Why] A comment can go stale and leaves readers guessing when they encounter the same code elsewhere.

- [Instruction] Replace `do not remove` with a cheap type, runtime, test or lint check. Otherwise keep a kind (v) link or delete the comment and report the unenforced constraint.
  - [Why] A constraint only a comment holds breaks silently.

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
  - [Why] Purpose survives refactors while a state note goes stale the moment that state changes.

  - [Example] Bad: `// Value stays '_loadingDeadlineMs' - browser specs hardcode this URL literal` / Good: `// The vendor SDK requires this exact name: https://vendor.example/docs/loading`

## Comment formatting & fencing

### Comment line formatting

- [Instruction] Check source-comment formatting during batch-end review only for changed comments that pass the keep-list.
  - [Why] Reviewers waste time formatting comments they will delete.

- [Instruction] Give `comment-format-fixer`, `markdown-standards-fixer`, and the density scripts only files this session created or modified through `Edit` or `Write`.
  - [Why] `--changed-only` limits lines, but an untouched file can still make old violations look like this session's work.

- [Instruction] Use plain ASCII separators like `=`, `-`, and `|` in code comments. Avoid all Unicode box-drawing characters, including `─` (U+2500), `━`, `═`, and `│`.
  - [Why] Humans don't type these by hand, so they read as AI-written and break in terminals, diffs, and grep.

[docs-review](../docs-review/SKILL.md) runs the batch-end check. [Comment formatting](references/comment-formatting.md) explains the fixes, supported languages and Python docstring exception.

## Self-describing comments

The self-describing-artifacts rule in AGENTS.md applies to comments and test titles.

- [Instruction] Cite sources by file path, URL or named anchor. Avoid bare symbol names and numbered lookup tokens except for a document's own step numbers and anchors.
  - [Why] Readers must search for bare names, and a lookup number can point to the wrong item after renumbering.

  - [Example] Bad (lookup pointers - spell the behavior out inline): `UTAC-N`, `DTAC-N`, `Req-N`, `Task-N`, `XYZ-X`, `BR-N` rules, `PR-N` premises, `D-N` decisions, `R-N` risks, `OQ-N` open questions.

  - [Example] Bad (bare symbol name): `see handleRetry`. Good: `handleRetry` in `src/net/retry.ts`, or `[HLD → Riscos](./hld.md#riscos)`.
  - [Example] OK (registry anchors - exempted): an HLD/LLD citing its own `D-`/`PR-`/`R-`/`OQ-` items inside that same doc, per `design-docs`.

- [Instruction] Cite only sources the reader can open. Summarize uncommitted scratch files inline, including any task names or terms defined only there.
  - [Why] Only the author can open an untracked evidence file.

  - [Example] Bad: `// see proof_erp-empty-stage.md §9` (untracked). Good: `// Stage proved the ERP rejects an all-bonused, kit-less payload.`

  - [Example] Bad: `// until the schoolErrors task reports it`. Good: no comment; the ticket tracks the deferred work.

- [Instruction] State rules in plain language in every runtime string, including test titles, error messages and logs. Omit requirement IDs and source paths.
  - [Why] In runner output, a stack trace, or a log query, a path resolves against nothing and crowds out the rule.

  - [Example] Bad: `it('rejects entrega.local="M" when tipoContrato is Loja Virtual (BR-002 - docs/designs/sync-agreements-pic1.9_hld.md §5.6)')`.

  - [Example] Good: `it('rejects entrega.local="M" when tipoContrato is Loja Virtual')` - with `// BR-002 - docs/designs/sync-agreements-pic1.9_hld.md §5.6` above it if the source is worth citing.

- [Instruction] When readers need the source, cite it in a code comment next to the runtime string.
  - [Why] Editors can open the path while reading the code.

- [Instruction] Omit environment-specific record identifiers from runtime strings, including contract, order and ticket numbers observed in one run.
  - [Why] A refresh or deletion can leave readers searching for a record that no longer exists.

  - [Example] Bad: `it('accepts a mixed payload (SGE accepted on stage, contract 2026000137)')`. Good: `it('accepts a payload mixing a priced material with an all-bonused, kit-less one')`.

- [Instruction] Expand project acronyms and other shorthand. Show actual values in place of abstract calls that represent them.
  - [Why] New team members may lack the context to decode shorthand, and existing members can forget it.

  - [Example] `SA` / `SAP` → `sales_agreement` / `sales_agreement_product`; `"12345678000195" + "12.345.678/0001-95"` beats `digits + formatCnpj(digits)`.

- [Instruction] Use "engineers" or "on-call" for technical readers. Reserve "ops" for the non-engineering operations team.
  - [Why] A comment that says "ops" points the reader at the wrong team.
  - [Example] Bad: `// vendor quirk: ops see this field empty`. Good: `// vendor quirk: on-call engineers see this field empty`.

## Logs

When writing, editing, or reviewing logging, read [logging standards](references/logs.md).

## Standalone doc files

For the authored-document handoff use [check-doc-format](../check-doc-format/SKILL.md), which owns the Markdown and JSON checks, their comparison scope, and the scratchpad exclusion.

For a full ADR/HLD/LLD/spec/plan or a JSONC payload schema, load **`design-docs`** for document selection, templates, a worked example, and rules on ownership and level of detail.

- [Instruction] Locate and update related documentation inline with the change.
  - [Why] Reviewers need current docs to assess the change. Updates left for "later" often never happen.

### What a doc should and shouldn't contain

Use [doc-sections-standards](../doc-sections-standards/SKILL.md) for the glossary, executive summary, appendix and page length.

- [Instruction] State the conclusion first in the document and each section, then give the supporting evidence (BLUF).
  - [Why] NN/g eye-tracking shows readers scan in an F-pattern and often stop before reaching a late conclusion.

- [Instruction] **CRITICAL: Collapse what the reader only consults or already holds, never what they need to act or decide.**
  - [Why] Readers can miss a required step or decision if they have to expand a section to see it.

- [Instruction] Describe observable system behavior in an SOP or runbook. Omit code symbols, file paths and line numbers.
  - [Why] On-call engineers rely on what they can observe. Refactors can invalidate code references without changing behavior.

  - [Example] Bad: "`SchoolCrmConsumer.handle` (`consumer.ts:88`) adds `cnpj` to the log context". Good: "every log line of the school sync carries the school's CNPJ - search by it".

- [Instruction] Omit inventories that tools generate on demand, including file paths, callers, dependencies and lists of files or functions, from docs and comments.
  - [Why] IDEs, grep and documentation tools can regenerate these lists after a move. A manual copy goes stale.
  - [Example] Bad: `// Used by: src/foo.ts, src/bar.ts, tests/baz.test.ts`. Good: omit the list entirely; the reader can grep.
  - [Example] Bad, in shared code: `// the OMS and Protheus error classifiers match it`. Good: `// error classifiers match this message by regex - grep before rewording it`.

- [Instruction] When a document or script header cites a sibling file for a rule, cite the file that defines the rule. Skip intermediate references.
  - [Why] A wrong pointer makes readers search for the rule and reconstruct it if they cannot find it.

- [Instruction] Always delegate verification and correction of those pointers to `agent(subAgent=markdown-standards-fixer, title=Fix <doc> markdown)`.
  - [Why] The agent runs check-rule-citations.py and reads both files without loading every candidate into the main context.
