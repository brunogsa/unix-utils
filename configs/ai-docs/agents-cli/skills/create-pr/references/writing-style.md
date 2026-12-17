# PR writing style: content, evidence, formatting

## What to write

- **CRITICAL: Write the shortest version that still teaches** -- cut every sentence a reviewer gains nothing from.

- **Never restate what the diff already shows** -- a file name, line count, or "added X function" is noise.
  - Reserve prose for the *why* the diff can't show: reasoning, trade-off, discarded alternative.

- **Required PR structure** -- [`pr-template.md`](pr-template.md) owns the section list and order; every section is mandatory unless N/A.

- **Context section: business context + scannable layers, never one paragraph per ticket** -- from spec Background or commits:
  1. User-facing problem.
  2. Parent goal / epic.
  3. Neighboring dependencies' status.
  4. This PR's scope as bullets+sub-bullets per ticket.

- **CRITICAL: Changes reads as a changelog, not a narrative** -- flat one-line bullets in patch-notes voice, no sub-bullets, no `**Topic** --` prefix.
  - Skimming them gives the whole delta.

- **Separate planned from incidental** -- two groups in Changes: `**Planejado:**` and `**Descobertas durante o desenvolvimento, também endereçadas:**`.
  - Keep only incidentals changing shared state (docs, conventions, shared infra); drop the group when Architecture/Decisions cover per-ticket scope.

  - Skip diff-visible items (merge resolutions, auto-review responses, refactors, cleanup), grouping small fixes into one bullet.

  - Test: would someone asking "why does X exist?" value it?

- **CRITICAL: Decisions obey the altitude invariant** (`pr-page-budget.md`) -- low-level choices (field, file location, signature, type) go appendix-only.

  - A decision earns the body when it changes behavior, cost, or risk no single file reveals.

- **Every body decision carries decided → why → considered, in that order** -- a bold decision-plus-why line, then a `Considered:` sub-bullet naming the rejected alternative and why.

  - Omit `Considered` only when no alternative was weighed - never write "none" or "N/A".

- **Decisions split into `### Functional` then `### Technical`** -- functional: a non-engineer could disagree; technical: an engineer weighs in.
  - Omit an empty subsection; no placeholder.

- **Decisions: title the user-visible surprise, not the internal mechanism** -- mechanism goes in sub-bullets; state the reversal consequence plainly.

- **Reuse rationale: name ONE concrete future use with a ticket ref, never a speculative list.**
- **Explain differences, not just names** -- say how a new method/function differs from existing ones.
- **"WARNING:" prefix on operational risks** -- on decisions/checklist items needing human coordination (maintenance windows, irreversible migrations).

- **CRITICAL: ZERO references to untracked session docs** -- never name the spec file, plan file, gitignored `.md`, internal task/AC numbers, commit SHAs in prose, or internal dependency files.
  - Verify with `git ls-files <name>` first; substitute the value of an untracked one or delete it - a tracked repo file stays.

  - Outranks "copy reused content verbatim": strip every `UTAC-N`/`DTAC-N`/`PR-N`/`D-N`/`R-N`/`OQ-N` token from pasted spec/plan text, appendix included - replace each with the behavior it names, or drop it.

  - The strip removes lookup numbers, never the criteria themselves: Evidências and the out-of-scope list quote each criterion by its title, and the stack-position bullet reads `PR <i> of <n>, base: <branch>`.
    - Why: a bare number means nothing to a reader.

- **Split a pasted plan/spec line over the density cap into a lead line plus sub-bullets, keeping every fact** -- cap and bad/good pair: [`bullet-style-example.md`](bullet-style-example.md#splitting-a-pasted-callout).

- **No shorthand the reviewer can't resolve** -- define team jargon, spec acronyms ("AC", "FR/NFR"), and implementation jargon on first use.

## Evidence

- **CRITICAL: Evidences proves the work was tested** -- automated coverage first, then manual evidence; nothing else belongs here.

- **CRITICAL: Automated coverage opens with ONE counted line** -- the count of tests added and of criteria they cover; the criteria list below it names which ones.
  - "covered by tests at path/spec.ts" isn't evidence; a count checkable against the diff is.

- **CRITICAL: List exactly this PR's acceptance criteria in Evidências, each by its quoted title** -- one bullet per criterion this PR proves, none that another PR of the stack owns.
  - Why: a count hides which criteria this PR proves, and another PR's criterion claims proof this diff lacks.

  - Keep the Given/When/Then body in the appendix only; the bullet carries the title and where its proof sits.

- **List the criteria later PRs own under `### Fora de escopo`, each by its quoted title** -- omit it on a stack's last PR and on a single-PR plan.
  - Why: a reviewer who cannot see what is out of scope flags the missing behavior as a gap.

- **Run `scripts/check-pr-criteria.py check-body` on every body built from a plan** -- step 4 of `SKILL.md` gives the call.

- **Manual evidence covers only what automation could not prove; rules in [`manual-evidence.md`](manual-evidence.md)** -- omit the whole part if fully automated.

- **Skip what the checks tab renders as a badge** -- lint, build, security scans; screenshot only UI changes.

## How to format it

- **Bullets** -- bold topic prefix (`**Topic** --`); one short sentence per bullet, sub-bullets only when essential. Examples: [`bullet-style-example.md`](bullet-style-example.md).

- **One sentence per paragraph applies ONLY to stacked atomic claims, never to narrative** -- like Evidences' unrelated CI status, scope and count; never Context or Decisions prose.

  - In narrative, keep same-topic sentences in ONE paragraph and break only where the topic shifts; [`pr-description-example.md`](pr-description-example.md)'s Contexto models it.

- **CRITICAL: Cap every narrative paragraph at 2-4 sentences** -- split a longer topic into a second paragraph, or into bullets+sub-bullets of 1-2 sentences each.
  - Bad/good pair: [`bullet-style-example.md`](bullet-style-example.md#breaking-an-over-long-paragraph).

- **Section names AND body prose in PT-BR** -- translate headers and recurring terms; engineering jargon stays English. Examples: [`decision-quality.md`](decision-quality.md).

- **Blank line BEFORE every list** -- else CommonMark merges an ordered list not starting at `1.` into the paragraph above.

- **Never use markdown tables in PR bodies** -- they break on narrow widths; use bullets, evidence as a sub-bullet or inline collapsible.

- **`>` blockquotes only for quoted content or per-bullet evidence pointers** -- a `>` at a section top inverts the H4 heading hierarchy.

- Follow the [shared JSON formatting rule](../../check-doc-format/SKILL.md) for authored snippets; [PR examples](json-format-example.md) show the compact and multiline shapes.

- **Absolute GitHub URLs for in-repo links** -- relative paths break in notifications/previews; use `https://github.com/<owner>/<repo>/blob/<branch>/<path>` (branch ref for PR-scoped, SHA for permalinks).
