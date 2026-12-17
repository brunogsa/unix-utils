---
name: doc-standards
description: "USE PROACTIVELY before you write, edit, or review any doc, comment, or log statement - standalone .md files (design docs, ADRs, READMEs, CLAUDE.md/SKILL.md), code comments/JSDoc/docstrings, and logger calls. Not for pure reading."
user-invocable: false
instructions-budget: 36
---

# Doc Standards

Principles and paired examples for any documentation work; not every principle needs one.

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

- [Instruction] When a comment is wrong or stale, re-run the keep-list test on it and delete it if it fails - reword only a comment that still earns its place.
  - [Why] A reworded comment drifts again, while a deleted one that restated the code never drifts.

- [Instruction] Fix a surprise in our own code with a rename, extract, type or restructure, never with a comment.
  - [Why] A comment leaves the surprise in place and drifts, while the fix removes it.

- [Instruction] Replace a `do not remove` comment with a cheap check (type, runtime check, test, lint rule); with none, keep a kind (v) link or delete it and report it unenforced.
  - [Why] A constraint only a comment holds breaks silently.

- [Instruction] Never keep a comment that suppresses a correctness or safety lint rule - fix the hidden violation, or file a `[Scout][Important]` and report lint red.
  - [Why] Such a rule is never suppressed, and a silently broken build is worse than a reported red one.

- [Instruction] **CRITICAL: Route history to the commit message body, not source** - PR numbers, "main used to", and mid-refactor justifications like "(was previously inline)", "(moved here from X)".
  - [Why] A history note rots as the code changes; the commit preserves it as a point-in-time snapshot that never goes stale.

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

- [Instruction] Write about the *purpose* a thing serves or the case a guard prevents, never its *current state* - and drop time-anchored vocabulary ("stays", "now", "currently", "as of today", "we just").
  - [Why] Purpose survives refactors while a state note goes stale the moment that state changes.

  - [Example] Bad: `// Value stays '_loadingDeadlineMs' - browser specs hardcode this URL literal` / Good: `// The vendor SDK requires this exact name: https://vendor.example/docs/loading`

## Comment formatting & fencing

### Comment line formatting

- [Instruction] Check source-comment formatting during batch-end review only for changed comments that pass the keep-list.
  - [Why] Formatting a comment that should be deleted pays twice for the same finding.

- [Instruction] Give `comment-format-fixer`, `markdown-standards-fixer`, and the density scripts only files this session's own `Edit`/`Write` calls created or modified - never a file it merely opened or read.
  - [Why] `--changed-only` scopes lines, but a never-written file turns its violations into noise blamed on this session.

- [Instruction] Never use `─` (U+2500), `━`, `═`, `│`, or any other Unicode box-drawing character in code comments - use plain ASCII (`=`, `-`, `|`).
  - [Why] Humans don't type these by hand, so they read as AI-written and break in terminals, diffs, and grep.

The [docs-review](../docs-review/SKILL.md)
owns the batch-end check. [Comment formatting](references/comment-formatting.md)
has the fix shapes, language coverage, and Python docstring caveat.

## Self-describing comments

Applies AGENTS.md's self-describing-artifacts rule to comments and test titles - concretely:

- [Instruction] Cite sources only by file path, URL, or named anchor - never a bare symbol name or a numbered lookup token; exempt a doc's own step numbers and anchors.
  - [Why] A path, URL, or anchor survives edits; a bare name or lookup number forces a hunt and rots silently on renumber.

  - [Example] Bad (lookup pointers - spell the behavior out inline): `UTAC-N`, `DTAC-N`, `Req-N`, `Task-N`, `XYZ-X`, `BR-N` rules, `PR-N` premises, `D-N` decisions, `R-N` risks, `OQ-N` open questions.

  - [Example] Bad (bare symbol name): `see handleRetry`. Good: `handleRetry` in `src/net/retry.ts`, or `[HLD → Riscos](./hld.md#riscos)`.
  - [Example] OK (registry anchors - exempted): an HLD/LLD citing its own `D-`/`PR-`/`R-`/`OQ-` items inside that same doc, per `design-docs`.

- [Instruction] Cite only a target the reader can open - never an uncommitted scratch file, nor a task name or term only such a file defines; recap its content inline instead.
  - [Why] An untracked evidence file exists only on the author's machine, so the pointer resolves to nothing for everyone else.

  - [Example] Bad: `// see evidence_erp-empty-stage.md §9` (untracked). Good: `// Stage proved the ERP rejects an all-bonused, kit-less payload.`

  - [Example] Bad: `// until the schoolErrors task reports it`. Good: no comment; the ticket tracks the deferred work.

- [Instruction] Keep requirement IDs and source paths out of every runtime string - a test title, an error message, a log message states the rule in plain language alone.
  - [Why] In runner output, a stack trace, or a log query, a path resolves against nothing and crowds out the rule.

  - [Example] Bad: `it('rejects entrega.local="M" when tipoContrato is Loja Virtual (BR-002 - docs/designs/sync-agreements-pic1.9_hld.md §5.6)')`.

  - [Example] Good: `it('rejects entrega.local="M" when tipoContrato is Loja Virtual')` - with `// BR-002 - docs/designs/sync-agreements-pic1.9_hld.md §5.6` above it if the source is worth citing.

- [Instruction] Where a reader would actually need the source, put the pointer in a code comment adjacent to the runtime string.
  - [Why] The comment is read by whoever edits the rule, where the path resolves and the extra line costs nothing.

- [Instruction] Keep environment-specific record identifiers - a contract, order, or ticket number observed in one run - out of every runtime string.
  - [Why] That record gets deleted or refreshed later, so the string sends a future reader hunting data that no longer exists.

  - [Example] Bad: `it('accepts a mixed payload (SGE accepted on stage, contract 2026000137)')`. Good: `it('accepts a payload mixing a priced material with an all-bonused, kit-less one')`.

- [Instruction] Write out any shorthand - a project-private acronym, an abstract call shape standing in for a value - instead of leaving the reader to decode it.
  - [Why] Decoding costs the reader a step, and the context it takes can be forgotten or never reach a new team member.

  - [Example] `SA` / `SAP` → `sales_agreement` / `sales_agreement_product`; `"12345678000195" + "12.345.678/0001-95"` beats `digits + formatCnpj(digits)`.

- [Instruction] Call a technical reader "engineers" or "on-call" - never "ops", which in my team means the non-engineering operations team.
  - [Why] A comment that says "ops" points the reader at the wrong team.
  - [Example] Bad: `// vendor quirk: ops see this field empty`. Good: `// vendor quirk: on-call engineers see this field empty`.

## Logs

Logs are runtime documentation: on-call reads them to see what the system did, so they follow the same reader-first rules.

### Log content and shape

- [Instruction] Log progress in I/O loops with a counter: `[3/70] item-name`.
  - [Why] Silent loops feel hung; the counter answers "progressing?" and "stuck where?" at once.

- [Instruction] Logs must be structured and queryable - level, timestamp, a correlation/trace id, message, and context - never bare string concatenation.
  - [Why] Structured logs are queryable; free-text needs grep + human pattern matching.

- [Instruction] On failure, log the full input that caused the error.
  - [Why] A failure log without input is a hunt; with input, it's a reproduction case.

- [Instruction] When a log field has no value, log it as `null` - never leave the key out.
  - [Why] `null` tells on-call the field was checked and empty; a missing key might mean an old deploy or code that never ran.
  - [Example] Bad: `...(category && { category })`. Good: `category: category ?? null`. In JS, `category: undefined` also drops the key.

- [Instruction] Name a log key the way the codebase already logs that value - grep for it before adding a new key.
  - [Why] Two keys for one value split every log search in two.
  - [Example] Bad: `extendContext({ cnpj: CNPJ })`. Good: `extendContext({ schoolDocNumber: CNPJ })`, the name the rest of the code already logs.

- [Instruction] When a log payload may carry sensitive data (CPF, CNPJ, email, address, tokens, free-text), surface the candidate fields and ask before shipping - never silently include or drop them.
  - [Why] Silent-include leaks PII; silent-drop robs the choice - both replace an explicit per-field pick with a default.

### Log levels and log code

- [Instruction] Pick a log level by who caused the condition - the system's own degradation is `warn`, a caller's invalid input is `info`.
  - [Why] Warn-rate is only alertable if it tracks the system's health; a warn per bad request makes it a traffic counter.
  - [Example] `info` - designed outcomes: a 400 on an invalid body, a not-found lookup, a feature flag off, operation start/end, outbound calls.
  - [Example] `warn` - degradation the system itself absorbed: a fallback served after the primary failed, a retry that succeeded, an unexpected-but-recoverable state normalized.
  - [Example] `error` - a failure the system must act on: a downstream call that exhausted its retries, a payload no mapper can process.

- [Instruction] Pair each `info` log (counts/IDs/status) with a `debug` log carrying the full payload (sorted arrays).
  - [Why] `info` stays cheap and scannable always-on; the heavy `debug` detail rides alongside for when you need it.

- [Instruction] Never add code whose only purpose is to emit a log - no log-only branch, variable, threaded parameter, or early return.
  - [Why] A log-only branch buys observability an inline log already gives, and charges every future reader for the extra path.
  - [Example] Bad: `if (professorLines.length > 0) { logger.debug({ message: '…' }) }`. Good: log unconditionally and carry `professorLinesCount: professorLines.length` in the payload.

- [Instruction] Logs must never crash the flow - every reducer/accessor/template expression must tolerate undefined or empty inputs.
  - [Why] Telemetry that crashes the flow removes the very thing meant to help you debug.

## Standalone doc files

For the authored-document handoff use [check-doc-format](../check-doc-format/SKILL.md), which owns the Markdown and JSON checks, their comparison scope, and the scratchpad exclusion.

Authoring a full ADR/HLD/LLD/spec/plan, or a JSONC payload schema? Load the **`design-docs`** skill for which doc to write, its template, a worked example, and the ownership + altitude rules.

- [Instruction] Locate and update related documentation inline with the change.
  - [Why] Deferring doc updates to "later" means they don't happen - the reviewer needs them synced with the change.

### What a doc should and shouldn't contain

Use [glossary-standards](../glossary-standards/SKILL.md) to select and order glossary entries.

- [Instruction] Lead with the bottom line - state a doc's and each section's conclusion first, then its support (BLUF).
  - [Why] NN/g eye-tracking shows readers scan in an F-pattern and bail early, missing a buried conclusion.

- [Instruction] **CRITICAL: Collapse what the reader only consults or already holds, never what they need to act or decide** - a paged doc collapses into an appendix marked optional reading.
  - [Why] Collapsing what the reader needs defeats the doc, and a paged doc cannot fold, so its appendix is the only collapse.

  - [Example] Paged-doc appendix: diagrams not vital to the reading, diagram sources, per-environment detail, code `path:line` pointers, long reference lists.

- [Instruction] Write an SOP or runbook as the system's observable behavior - never name code symbols, file paths, or line numbers in it.
  - [Why] On-call acts on what they see, and a code pointer goes stale on the next refactor while the behavior still holds.

  - [Example] Bad: "`SchoolCrmConsumer.handle` (`consumer.ts:88`) adds `cnpj` to the log context". Good: "every log line of the school sync carries the school's CNPJ - search by it".

- [Instruction] Never inventory facts a tool generates on demand - file paths, callers, deps, file/function listings - in any doc or comment.
  - [Why] IDEs, grep, and doc tools regenerate these for free; an inline copy adds nothing and goes stale on the next move.
  - [Example] Bad: `// Used by: src/foo.ts, src/bar.ts, tests/baz.test.ts`. Good: omit the list entirely; the reader can grep.
  - [Example] Bad, in shared code: `// the OMS and Protheus error classifiers match it`. Good: `// error classifiers match this message by regex - grep before rewording it`.

- [Instruction] When a doc or script header points at a sibling file instead of restating a rule, name the file that authors it - never the file you read it in.
  - [Why] A pointer to the wrong file is worse than none - the reader follows it, finds nothing, and re-derives the rule.

- [Instruction] Delegate verifying and retargeting every such pointer to `agent(subAgent=markdown-standards-fixer, title=Fix <doc> markdown)`, never inline.
  - [Why] It runs check-rule-citations.py and reads both files to settle each row; inline dumps every candidate into context.

### Reader-facing docs read as pages

A paged doc is one read as rendered pages - a Google Doc, a PDF.

- [Instruction] **CRITICAL: Keep a paged doc's core within 6 pages and the whole doc, appendix included, within 16 pages** - count rendered pages (a Google Doc's PDF export), not markdown.
  - [Why] Readers stop before the end, so a long core buries what they came for; a pilot hit 17 pages.

- [Instruction] In a reader-facing doc, write prose content as bullets and sub-bullets, keeping a table only for short, same-shape cells.
  - [Why] A table of long prose cells reads poorly; switching the pilot's tables to bullets read much better.

  - [Example] Table: a flag name with its value per environment. Bullets: a decision with its context and consequence.
