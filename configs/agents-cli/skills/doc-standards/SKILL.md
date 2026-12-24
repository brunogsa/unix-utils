---
name: doc-standards
description: Use before writing, editing or reviewing documents, including Markdown, design docs, ADRs, README files and agent instructions. Use for page limits, counting pages and citing sources.
user-invocable: false
instructions-budget: 15
---

# Documentation standards

For comments and docstrings, see [code-comment-standards](../code-comment-standards/SKILL.md). For logs and progress reports, see [logging-standards](../logging-standards/SKILL.md).

For a full ADR, HLD, LLD, spec, plan or JSONC payload schema, use [design-docs](../design-docs/SKILL.md). It covers document choice, templates, examples, ownership and level of detail.

Use [doc-sections-standards](../doc-sections-standards/SKILL.md) for the executive summary, glossary and appendix.

For long paragraphs and bullets, see [density limits and rewrite examples](references/density-rules.md).

- [Instruction] Before handing over a document, edit the prose with [unslop](../unslop/SKILL.md), then run [check-doc-format](../check-doc-format/SKILL.md) on the final text.
  - [Why] Even a small rewrite can change line lengths, links or list formatting.

When the user asks for a plainer version of your last explanation, use [bro](../bro/SKILL.md).

## Sources and terminology

- [Instruction] Cite a file path, URL or named anchor. Avoid bare symbols and IDs readers must look up. Link anchors whenever possible. Cite local step numbers only as anchors.
  - [Why] A bare name makes readers search. A number can point to a different step after an edit.

  - [Example] Cite `handleRetry` in `src/net/retry.ts`. If the heading is "Step 2. Retry", use `[Step 2](#step-2-retry)` where that link resolves.

  - [Example] Link local decisions, premises, risks and questions by their stable IDs. Outside that document, describe the behavior instead of citing `D-2` or `UTAC-3`.

- [Instruction] Cite only sources the reader can open. Summarize untracked or temporary evidence in the document, including any tasks or terms defined only there.
  - [Why] A local file may never reach other readers. Once someone deletes it, even the author can lose the evidence.

  - [Example] Replace the untracked reference `// see proof_erp-empty-stage.md §9` with `// In staging, the ERP rejected a payload with only bonus items and no kits.`

  - [Example] Omit `// until the schoolErrors task reports it`. The ticket already tracks the deferred work.

- [Instruction] Expand unfamiliar abbreviations and project shorthand on first use, even for teammates. Show the actual values when an example uses a formatting function.
  - [Why] Even frequent contributors may be reading this part of the code for the first time.

  - [Example] Expand `SA` / `SAP` to `sales_agreement` / `sales_agreement_product`. Show `"12345678000195" + "12.345.678/0001-95"` in place of `digits + formatCnpj(digits)`.

- [Instruction] Use "engineers" or "on-call" for technical readers. Reserve "ops" for the non-engineering operations team.
  - [Why] Calling both teams "ops" can send a reader to the wrong team.

## Standalone documents

- [Instruction] Find and update related documentation as part of the same change.
  - [Why] Reviewers need current docs to assess the change. Updates left for "later" often never happen.

### Document length and sections

Open with an executive summary. Define recurring terms in a glossary when readers need them. Put supporting detail in an appendix so readers can follow the main argument without it.

For paged documents, count rendered pages. For Markdown, [count-doc-length.py](../../scripts/count-doc-length.py) reports source lines, words and pages for the core and the entire document.

The core ends before the first top-level `# Appendix` outside code fences and details blocks. The total includes that heading and everything after it. Without an appendix, both counts cover the whole document.

Every source line counts, including blank lines. Each whitespace-separated token counts toward the 500 words per page, including markup, diagrams and the full text of nested or collapsed blocks.

- [Instruction] **CRITICAL: Aim for one page of core content. Never exceed six pages of core content.**
  - [Why] The longer the main text, the harder it is to find the decision and its supporting evidence.

- [Instruction] Keep the entire document, including the appendix, within 16 pages.
  - [Why] Readers also need to find supporting details without searching a long appendix.

### Information hierarchy and progressive disclosure

- [Instruction] Start the document and each section with the conclusion and the context needed to understand it. Follow with the evidence.
  - [Why] Readers who skim the opening lines can still find the decision.

- [Instruction] Use headings to put the decisions and actions first. Link to supporting details where readers need them.
  - [Why] Readers can follow the main argument and choose how much detail to read.
  - [Example] Show the rollout risk and rollback condition in the plan. Link to the test logs in the appendix.

- [Instruction] **CRITICAL: Collapse only material readers consult for reference or already have. Never hide what they need to act or decide.**
  - [Why] Readers can miss a required step or decision if they have to expand a section to see it.

### Operational guidance

- [Instruction] In runbooks and standard operating procedures, tell engineers what they can observe. Leave out code symbols, file paths and line numbers.
  - [Why] An engineer can still find the event after someone renames a function or moves a file.

  - [Example] Write "Search the logs for the school's CNPJ. Every school sync entry includes it."

- [Instruction] Omit lists of paths, callers, dependencies or functions that tools can generate on demand.
  - [Why] IDEs, grep and documentation tools can regenerate these lists after a move. A manual copy goes stale.
  - [Example] Omit `// Used by: src/foo.ts, src/bar.ts, tests/baz.test.ts`. Readers can find the callers with grep.

- [Instruction] When a document or script header cites a sibling file for a rule, cite the file that defines the rule. Skip intermediate references.
  - [Why] If the citation is wrong, readers have to search for the rule and guess what it says if they cannot find it.
