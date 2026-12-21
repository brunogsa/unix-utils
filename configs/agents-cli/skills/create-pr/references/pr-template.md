---
# performance-check budget override, not part of the template itself.
# This file's size is set by the filled-in PR template it reproduces --
# every section, budget note, and bracketed instruction is inherent to
# the artifact, so trimming would make the template misleading rather
# than smaller. Raised from the 1024-word bundled default to the next
# power of two that fits.
words-budget: 2048
---

[The English headings below are for reference. Write every PR in PT-BR. Follow the "Section names AND body prose in PT-BR" rule in writing-style.md.]

[Follow pr-page-budget.md's non-overlap invariant. Never duplicate the same content in the body and appendix.]

[It also obeys pr-page-budget.md's one-page goal: the whole file, appendix included, fits 64 rendered lines.

Each section starts with its line allowance. Use pr-page-budget.md for the authoritative budgets, measurement and cut order.

Count one line per image or Mermaid diagram. Skip blank lines and collapsed content. Count only the rendered `<summary>` of a collapsed `<details>`.]

[Use `##` for body sections and `###` for their subsections. The heading levels are mandatory.

The appendix's subsections are `<details>` wrappers rather than headings, so `## Appendix - optional reading` is the nearest ancestor heading of everything inside them.

Change extracted spec and plan section headings to `###`. Move each nested heading down one level too.

`extract-md-sections.py` reproduces level-2 headings verbatim. Without the shift, extracted sections would appear alongside the appendix instead of inside it.]

## Jira link
[Budget: 4 lines. Bullet list of the ticket(s) this PR closes, plus any related PR - including the `Stacks on #<parent>` pointer on a stacked run, per `references/parent-arg.md`. The ticket is step 1's resolved ID.

The PR's stack position is one more bullet here, per `references/revert-and-stack.md`. It opens with `PR <i> of <n>, base: <branch>`, which `scripts/check-pr-criteria.py check-body` matches.

Omit only when the ticket resolved to "none" and the run is not stacked.]

## Context
[Budget: 17 lines - this heading plus at most 4 paragraphs of at most 4 lines each.

Follow the "Context section" rule in writing-style.md for presenting the business context.

Source it from the spec's Background + Goals when available, cross-referenced with commit messages and the diff to confirm what was actually delivered.

Verify the summary against commits. Keep it in this section without adding a separate Summary heading.]

## Changes
[Budget: 10 lines - this heading plus 9 bullets, counting both group labels toward the 9.

Write one flat line per change. Omit narrative, sub-bullets and bold topic prefixes.

Name the behavior that changed in each bullet. GitHub's "Files changed" tab already lists the files.

Two groups, per the "Separate planned from incidental" rule in writing-style.md, which owns the group labels and what earns a bullet in each.

Without the plan: derive the bullets from the diff and commit messages.

The revert steps close this section in one collapsed `<details>` whose summary is a single bullet counted toward the 9, per `references/revert-and-stack.md`.]

## Decisions
[Budget: 15 lines - 3 headings plus 6 bullets for Functional and 6 for Technical, with either subsection free to spend the other's unused allowance.

Put Decisions before Architecture so reviewers know what you chose before they read the diagrams.

Summarize the main decisions here. Keep the full catalog verbatim in the appendix, following pr-page-budget.md's altitude rule.

Source: [DECISION: ...] markers from the spec and the plan, merged and deduplicated, then cut down to the ones that change behavior, cost, or risk.

Keep choices reviewers can verify by reading code, such as fields, file locations or signatures, in the appendix only.

Each entry reads decided → why → considered:

```
- **<what was decided, stated as the outcome>** - <why, in one clause>.
  - Considered: <the rejected alternative> - <why it lost>.
```

Drop `Considered` only when no alternative was genuinely weighed, and drop every entry the Architecture diagrams already encode.

Omit empty subsections. Never add placeholders.]

### Functional
[Product/behavior choices a non-engineer stakeholder could disagree with.]

### Technical
[Implementation choices only an engineer would weigh in on.]

## Architecture
[Budget: 5 lines - this heading plus at most 4 diagrams, each costing only its one-line caption.

**ALWAYS include this section** - never silently drop it.

Every mermaid diagram extracted from the spec and the plan lives here, pasted verbatim (GitHub renders them natively), with highlights if possible.

Each diagram sits in its own `<details open><summary>One-line caption</summary> … </details>`, expanded by default, including when there are several.

Diagrams are the fastest thing in the PR to review, so they must not start collapsed.]

## Evidências

[Insert the shared evidence section from `pr-proof-section`. See the [evidence sources](risk-and-evidence-rendering.md) and [section contract](../../pr-proof-section/SKILL.md).]

[With a plan, list exactly this PR's acceptance criteria. Quote each spec title in a separate bullet and name its proof location.
Exclude criteria owned by other PRs in the stack. See the "List exactly this PR's acceptance criteria" rule in writing-style.md.]

```
- "<criterion title from spec>" - <test path or manual scenario link>
```

### Out of scope
[Use `### Fora de escopo` when the stack has later PRs. For each criterion a later PR owns, quote its spec title and identify that PR's position in the stack.
Omit this section on the last PR and on a single-PR plan.]

## Appendix - optional reading
[Budget: 5 lines - this heading, at most 1 line of intro, and one collapsed block per subsection.

Collapse the appendix by default and label it optional. Reviewers can complete the review with the body and diff alone. The appendix supports detailed review by people and AI.

One `<details>` per subsection below. Omit the whole section only when it would be empty.

Source-code links MUST be absolute GitHub URLs (relative paths are unreliable in PR descriptions - see the "Absolute GitHub URLs" rule in writing-style.md).]

### References
[Follow-ups, external docs, and related PRs.

A link already rendered in "Jira link" or "Context" never repeats here - that is the non-overlap invariant applied to links.]

### <spec & plan details>
[Contents are DERIVED, not chosen - the resolved spec/plan minus every section the body already renders.

SKILL.md's "Derive the appendix's section list" owns the included/excluded lists. Never re-enumerate them here, since one enumeration is what keeps the two files from drifting.

Omit these subsections entirely when no spec/plan resolved.

Keep each criterion's full BDD text only here. Evidências gives the count and this PR's titles.

The decision catalog likewise lives here in full and verbatim, including the low-level entries the body's summary cut.

Keep the spec's BDD content (Given/When/Then/And) verbatim EXCEPT for the numbered lookup tokens the "ZERO references to untracked session docs" rule in `writing-style.md` strips.

Removing lookup tokens takes precedence over verbatim copying. `doc-standards` forbids citing a document by a number that can change on the next edit.

A criterion's own `UTAC-<n>:` or `DTAC-<n>:` heading prefix just disappears - the one part of the strip specific to this template's heading shape.

Keep the spec's own criterion grouping as headings, shifted by the heading-level contract above so each criterion nests one level under its group:

```
#### <group from spec - e.g. Happy path / Corner cases / Failure modes>

##### <criterion title from spec or plan, "UTAC-<n>:" or "DTAC-<n>:" prefix removed>
- **Given** ...
- **When** ...
- **Then** ...
- **And** ...

> Covered by [manual tests](#scenario-N), [`path/to/spec.ts`](https://github.com/<owner>/<repo>/blob/<branch>/path), and/or [contract tests](#anchor).
```

Include the applicable manual, integration and contract test links.

Keep payloads, screenshots and logs in Evidences. Link to them here.]
