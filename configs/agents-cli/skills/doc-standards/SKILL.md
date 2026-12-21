---
name: doc-standards
description: Use before writing, editing or reviewing documents, including Markdown, design docs, ADRs, README files and agent instructions. Apply the citation rules when referring readers to a source.
user-invocable: false
instructions-budget: 15
---

# Documentation standards

For comments and docstrings, see [code-comment-standards](../code-comment-standards/SKILL.md). For logs and progress reports, see [logging-standards](../logging-standards/SKILL.md).

## Sources and terminology

- [Instruction] Cite sources by file path, URL or named anchor. Avoid symbol names alone and IDs readers must look up, except for a document's own step numbers and anchors.
  - [Why] Readers must search for bare names, and a lookup number can point to the wrong item after renumbering.

  - [Example] Spell out the behavior instead of citing `UTAC-N`, `DTAC-N`, `Req-N`, `Task-N`, `XYZ-X`, `BR-N` rules, `PR-N` premises, `D-N` decisions, `R-N` risks or `OQ-N` open questions.

  - [Example] Replace `see handleRetry` with `handleRetry` in `src/net/retry.ts`, or `[HLD → Riscos](./hld.md#riscos)`.
  - [Example] An HLD or LLD may cite its own `D-`/`PR-`/`R-`/`OQ-` items within that document, as `design-docs` allows.

- [Instruction] Cite only sources the reader can open. Summarize uncommitted scratch files inline, including any task names or terms defined only there.
  - [Why] Only the author can open an untracked evidence file.

  - [Example] Replace the untracked reference `// see proof_erp-empty-stage.md §9` with `// Stage proved the ERP rejects an all-bonused, kit-less payload.`

  - [Example] Omit `// until the schoolErrors task reports it`. The ticket already tracks the deferred work.

- [Instruction] Spell out unfamiliar abbreviations. Show the actual values when an example uses a formatting function.
  - [Why] A reader who does not know the project or the function can still understand the example.

  - [Example] Expand `SA` / `SAP` to `sales_agreement` / `sales_agreement_product`. Show `"12345678000195" + "12.345.678/0001-95"` in place of `digits + formatCnpj(digits)`.

- [Instruction] Use "engineers" or "on-call" for technical readers. Reserve "ops" for the non-engineering operations team.
  - [Why] Calling both teams "ops" can send a reader to the wrong team.
  - [Example] Replace `// vendor quirk: ops see this field empty` with `// vendor quirk: on-call engineers see this field empty`.

## Standalone documents

Before handing over a document you wrote, use [check-doc-format](../check-doc-format/SKILL.md). It defines the Markdown and JSON checks, what to compare and which scratchpad files to exclude.

For a full ADR, HLD, LLD, spec, plan or JSONC payload schema, use [design-docs](../design-docs/SKILL.md). It covers document choice, templates, examples, ownership and level of detail.

- [Instruction] Find and update related documentation as part of the same change.
  - [Why] Reviewers need current docs to assess the change. Updates left for "later" often never happen.

- [Instruction] Give `markdown-standards-fixer` and the density scripts only files this session created or edited.
  - [Why] An untouched file can make old violations look like this session's work.

### Content and evidence

Use [doc-sections-standards](../doc-sections-standards/SKILL.md) for the glossary, executive summary, appendix and page length.

- [Instruction] Start the document and each section with the conclusion. Follow it with the evidence.
  - [Why] Nielsen Norman Group eye-tracking studies show that readers often scan in an F-pattern and stop before the conclusion.

- [Instruction] **CRITICAL: Collapse only material readers consult for reference or already have. Never hide what they need to act or decide.**
  - [Why] Readers can miss a required step or decision if they have to expand a section to see it.

- [Instruction] Describe observable system behavior in an SOP or runbook. Omit code symbols, file paths and line numbers.
  - [Why] On-call engineers rely on what they can observe. Refactors can invalidate code references without changing behavior.

  - [Example] Replace "`SchoolCrmConsumer.handle` (`consumer.ts:88`) adds `cnpj` to the log context" with "Search for the school's CNPJ. Every school sync log entry includes it.".

- [Instruction] Omit lists of paths, callers, dependencies or functions that tools can generate on demand.
  - [Why] IDEs, grep and documentation tools can regenerate these lists after a move. A manual copy goes stale.
  - [Example] Omit `// Used by: src/foo.ts, src/bar.ts, tests/baz.test.ts`. Readers can find the callers with grep.
  - [Example] Replace `// the OMS and Protheus error classifiers match it` with `// Search for the error classifier regex before changing this message.`

- [Instruction] When a document or script header cites a sibling file for a rule, cite the file that defines the rule. Skip intermediate references.
  - [Why] If the citation is wrong, readers have to search for the rule and guess what it says if they cannot find it.

- [Instruction] Always ask `agent(subAgent=markdown-standards-fixer, title=Fix <doc> markdown)` to verify and correct those citations.
  - [Why] The agent runs check-rule-citations.py and reads both files without loading every candidate into the main context.
