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

[Follow pr-page-budget.md. Never duplicate the same content in the body and appendix.]

[Keep the whole file, including the appendix, within the 64 rendered lines that pr-page-budget.md allows.

Each section starts with its line allowance. Use pr-page-budget.md for the authoritative budgets, measurement and cut order.

Count one line per image or Mermaid diagram. Skip blank lines and collapsed content. Count only the rendered `<summary>` of a collapsed `<details>`.]

[Use `##` for body sections and `###` for their subsections. The heading levels are mandatory.

Wrap each appendix subsection in `<details>`. This keeps `## Appendix - optional reading` as the nearest heading above the contents of every block.

Change extracted spec and plan section headings to `###`. Move each nested heading down one level too.

`extract-md-sections.py` reproduces level-2 headings verbatim. Without the shift, extracted sections would appear alongside the appendix instead of inside it.]

## Jira link
[Budget: 4 lines. List tickets this PR closes and any related PRs as bullets. For stacked PRs, include `Stacks on #<parent>` per `references/parent-arg.md`. Use the ticket ID from step 1.

The PR's stack position is one more bullet here, per `references/revert-and-stack.md`. It opens with `PR <i> of <n>, base: <branch>`, which `scripts/check-pr-criteria.py check-body` matches.

Omit only when the ticket resolved to "none" and the run is not stacked.]

## Context
[Budget: 17 lines - this heading plus at most 4 paragraphs of at most 4 lines each.

Follow the "Context section" rule in writing-style.md for presenting the business context.

Use Background and Goals from the spec when available. Check the commit messages and diff to confirm what the PR delivers.

Verify the summary against commits. Keep it in this section without adding a separate Summary heading.]

## Changes
[Budget: 10 lines - this heading plus 9 bullets, counting both group labels toward the 9.

Write one flat line per change. Omit narrative, sub-bullets and bold topic prefixes.

Name the behavior that changed in each bullet. GitHub's "Files changed" tab already lists the files.

Use the two groups in the "Separate planned from incidental" rule in writing-style.md. It gives the labels and explains what belongs in each group.

If there is no plan, use the diff and commit messages to write the bullets.

Close this section with the revert steps in one collapsed `<details>`. Count its single summary bullet toward the 9, as described in `references/revert-and-stack.md`.]

## Decisions
[Budget: 15 lines - 3 headings plus 6 bullets for Functional and 6 for Technical, with either subsection free to spend the other's unused allowance.

Put Decisions before Architecture so reviewers know what you chose before they read the diagrams.

Summarize the main decisions here. Follow pr-page-budget.md and copy the full catalog verbatim into the appendix.

Combine the [DECISION: ...] markers from the spec and plan. Remove duplicates and keep only decisions that affect behavior, cost or risk.

Keep choices reviewers can verify by reading code, such as fields, file locations or signatures, in the appendix only.

For each entry, state what you decided, why and what else you considered, in that order.

```
- **<what was decided, stated as the outcome>** - <why, in one clause>.
  - Considered: <the rejected alternative> - <why it lost>.
```

Omit `Considered` only if you weighed no alternatives. Drop every entry the Architecture diagrams already show.

Omit empty subsections. Never add placeholders.]

### Functional
[Include product or behavior choices that someone outside engineering might disagree with.]

### Technical
[Implementation choices only an engineer would weigh in on.]

## Architecture
[Budget: 5 lines - this heading plus at most 4 diagrams, each costing only its one-line caption.

**ALWAYS include this section** - never silently drop it.

Paste every Mermaid diagram from the spec and plan here verbatim. Add highlights if possible. GitHub renders these diagrams directly.

Give each diagram its own `<details open><summary>One-line caption</summary> … </details>`. Expand every diagram by default, even when there are several.

Diagrams are the fastest thing in the PR to review, so they must not start collapsed.]

## Evidências

[Insert the shared evidence section from `pr-proof-section`. See the [evidence sources](../SKILL.md#verification-evidence) and [section contract](../../pr-proof-section/SKILL.md).]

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

Never repeat a link that already appears in "Jira link" or "Context".]

### <spec & plan details>
[Start with the spec and plan you found. Remove every section the body already covers. Never choose the remaining sections by preference.

Follow "Derive the appendix's section list" in SKILL.md for what to include and exclude. Never repeat the lists here. Two copies can fall out of sync.

Omit these subsections entirely if you found neither a spec nor a plan.

Keep each criterion's full BDD text only here. Evidências gives the count and this PR's titles.

Copy the entire decision catalog here verbatim, including low-level choices omitted from the summary.

Keep the spec's BDD content (Given/When/Then/And) verbatim EXCEPT for the numbered lookup tokens the "ZERO references to untracked session docs" rule in `writing-style.md` strips.

Removing lookup tokens takes precedence over verbatim copying. `doc-standards` forbids citing a document by a number that can change on the next edit.

For criterion headings, simply remove the `UTAC-<n>:` or `DTAC-<n>:` prefix. This is the only removal specific to the template’s heading format.

Keep the spec's criterion groups as headings. Shift them as described above so each criterion sits one level below its group.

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
