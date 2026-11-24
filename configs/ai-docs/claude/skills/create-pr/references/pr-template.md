---
# performance-check budget override, not part of the template itself.
# This file's size is set by the filled-in PR template it reproduces --
# every section, budget note, and bracketed instruction is inherent to
# the artifact, so trimming would make the template misleading rather
# than smaller. Raised from the 1024-word bundled default to the next
# power of two that fits.
words-budget: 2048
---

[Template headings are shown in English for reference only. Every PR body ships in PT-BR - translate section headers and body text per the "Section names AND body prose in PT-BR" rule in writing-style.md.]

[Every section below obeys pr-page-budget.md's non-overlap invariant: nothing rendered here may also appear in the appendix, and nothing in the appendix may repeat a body section.]

[It also obeys pr-page-budget.md's one-page goal: the whole file, appendix included, fits 64 rendered lines.

Each section below opens with its own line allowance. pr-page-budget.md owns those budgets, the measurement, and the cut order; the numbers here are a recap, not a second source of truth.

Images, diagrams, blank lines, and collapsed content are free - a collapsed `<details>` costs only what its `<summary>` renders as.]

[Heading levels are part of the contract, not a rendering preference: body sections are `##`, their subsections `###`.

The appendix's subsections are `<details>` wrappers rather than headings, so `## Appendix - optional reading` is the nearest ancestor heading of everything inside them.

Script-extracted spec/plan sections therefore demote to `###`, and each level nested inside them shifts down by the same one.

`extract-md-sections.sh` prints level-2 headings verbatim, so pasted unshifted a spec section outranks the very appendix containing it.]

## Jira link
[Budget: 4 lines. Bullet list of the ticket(s) this PR closes, plus any related PR - including the `Stacks on #<parent>` pointer on a stacked run, per `references/parent-arg.md`. The ticket is step 1's resolved ID.

The PR's stack position is one more bullet here, per `references/revert-and-stack.md`.

Omit only when the ticket resolved to "none" and the run is not stacked.]

## Context
[Budget: 17 lines - this heading plus at most 4 paragraphs of at most 4 lines each.

Business context in scannable layers, per the "Context section" rule in writing-style.md (the rule is canonical; do not restate it here).

Source it from the spec's Background + Goals when available, cross-referenced with commit messages and the diff to confirm what was actually delivered.

Always ground in commits, not just docs. This section carries the PR's summary - there is no separate Summary heading.]

## Changes
[Budget: 10 lines - this heading plus 9 bullets, counting both group labels toward the 9.

A changelog, not a narrative - read like game patch notes: one flat line per change, no sub-bullets, no bold-topic prose.

Each bullet names the BEHAVIOR that changed, never the file that changed; GitHub's "Files changed" tab already lists the files.

Two groups, per the "Separate planned from incidental" rule in writing-style.md, which owns the group labels and what earns a bullet in each.

Without the plan: derive the bullets from the diff and commit messages.

The revert steps close this section in one collapsed `<details>` whose summary is a single bullet counted toward the 9, per `references/revert-and-stack.md`.]

## Decisions
[Budget: 15 lines - 3 headings plus 6 bullets for Functional and 6 for Technical, with either subsection free to spend the other's unused allowance.

Decisions come BEFORE Architecture: the reviewer learns what was chosen, then sees it rendered in the diagrams.

This is a HIGH-LEVEL SUMMARY of the main decisions. The full catalog lives verbatim in the appendix - see pr-page-budget.md's altitude rule, which is canonical.

Source: [DECISION: ...] markers from the spec and the plan, merged and deduplicated, then cut down to the ones that change behavior, cost, or risk.

Anything a reader could settle by opening the code - a field choice, a file location, a signature - stays in the appendix only.

Each entry reads decided → why → considered:

```
- **<what was decided, stated as the outcome>** - <why, in one clause>.
  - Considered: <the rejected alternative> - <why it lost>.
```

Drop `Considered` only when no alternative was genuinely weighed, and drop every entry the Architecture diagrams already encode.

Omit either subsection when it has no decisions; never pad it with a placeholder.]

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

## Evidences
[Budget: 8 lines - this heading, the collapsed risk block, the counted-tests line, and one line per collapsed manual scenario.

Open with the collapsed risk block; [`risk-and-evidence-rendering.md`](risk-and-evidence-rendering.md) holds its shape and the stored-tier rule, and how the scenarios group by flow with no cap.

Prove the change was tested, in the fewest words that still convince. Two parts, in this order: automated coverage, then manual evidence.

**Automated coverage is ONE line**: how many tests were added and how many acceptance criteria they cover, pointing at the appendix for the criteria themselves.

Never index the criteria here - no per-criterion bullets, no happy-path/failure/corner-case groups.

The tests are in the diff and the criteria are in the appendix, so a body-side index is a third copy of both.

**Manual evidence** covers only what automation could not prove. Omit the part entirely when everything is automated.

Each manual scenario sits in its own `<details>`, COLLAPSED by default, preceded by an explicit `<a id="scenario-N"></a>` anchor.

Its methodology goes INSIDE that collapsed block, not above it: 2-3 sentences in plain words on what you ran, against what, and what you looked at.

Then the exact command and its verbatim response - [`manual-evidence.md`](manual-evidence.md) is canonical on what "paste the artifact" requires and why length is never a reason to summarize instead.

GitHub does NOT auto-generate anchors from `<details><summary>` text - only from headings - which is why the explicit anchor is mandatory.

Drop lint, generic build, and security scans once their badge finished; while one is pending, follow the "Refresh" section of [`risk-and-evidence-rendering.md`](risk-and-evidence-rendering.md). Screenshots only when UI actually changed.

Manual-scenario layout:

```
<a id="scenario-1"></a>
<details>
<summary>Scenario 1 - short description</summary>

2026-09-18T14:32:07-03:00, stage.erp.example.com

```bash
curl -sS https://stage.erp.example.com/v1/sales-agreements?totalItems=1
```

`HTTP/1.1 200 OK`

```json
{ ... pretty-printed ... }
```

</details>
```
]

## Appendix - optional reading
[Budget: 5 lines - this heading, at most 1 line of intro, and one collapsed block per subsection.

Collapsed by default, and explicitly labelled optional: the body plus the diff is the complete review. Its audience is deep divers and AI reviewers.

One `<details>` per subsection below. Omit the whole section only when it would be empty.

Source-code links MUST be absolute GitHub URLs (relative paths are unreliable in PR descriptions - see the "Absolute GitHub URLs" rule in writing-style.md).]

### References
[Follow-ups, external docs, and related PRs.

A link already rendered in "Jira link" or "Context" never repeats here - that is the non-overlap invariant applied to links.]

### <spec & plan details>
[Contents are DERIVED, not chosen - the resolved spec/plan minus every section the body already renders.

SKILL.md's "Derive the appendix's section list" owns the included/excluded lists. Never re-enumerate them here, since one enumeration is what keeps the two files from drifting.

Omit these subsections entirely when no spec/plan resolved.

Acceptance criteria live here and ONLY here - the body's Evidences carries just their count, never their titles or their BDD body.

The decision catalog likewise lives here in full and verbatim, including the low-level entries the body's summary cut.

Keep the spec's BDD content (Given/When/Then/And) verbatim EXCEPT for the numbered lookup tokens the "ZERO references to untracked session docs" rule in `writing-style.md` strips.

That strip outranks the verbatim rule here: it is doc-standards' ban on citing a doc by a number that renumbers on the next edit.

A criterion's own `AC-N:` heading prefix just disappears - the one part of the strip specific to this template's heading shape.

Keep the spec's own criterion grouping as headings, shifted by the heading-level contract above so each criterion nests one level under its group:

```
#### <group from spec - e.g. Happy path / Corner cases / Failure modes>

##### <AC title from spec, "AC-N:" prefix removed>
- **Given** ...
- **When** ...
- **Then** ...
- **And** ...

> Covered by [manual tests](#scenario-N), [`path/to/spec.ts`](https://github.com/<owner>/<repo>/blob/<branch>/path), and/or [contract tests](#anchor).
```

Use whichever combination of links applies - manual + integration + contract; omit any that don't apply.

Do NOT inline payloads/screenshots/log output here. Those live in Evidences; the link puts the reviewer one click away.]
