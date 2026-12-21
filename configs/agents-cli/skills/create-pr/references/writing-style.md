# PR writing style: content, evidence, formatting

## What to write

- **CRITICAL: Write the shortest version that still teaches.** Cut sentences that add nothing for the reviewer.

- **Never repeat what the diff shows.** Omit file names, line counts and statements like "added X function".
  - Explain the reasoning, trade-offs and rejected alternatives the diff cannot show.

- Follow [`pr-template.md`](pr-template.md) for the required sections and their order. Omit a section only if it does not apply.

- **Context section: business context + scannable layers, never one paragraph per ticket** -- from spec Background or commits:
  1. User-facing problem.
  2. Parent goal / epic.
  3. Neighboring dependencies' status.
  4. This PR's scope as bullets+sub-bullets per ticket.

- **CRITICAL: Write Changes as a changelog.** Use one flat line per change. Omit narrative, sub-bullets and the `**Topic** --` prefix.
  - Readers should see every change by scanning the list.

- **Separate planned from incidental** -- two groups in Changes: `**Planejado:**` and `**Descobertas durante o desenvolvimento, também endereçadas:**`.
  - Keep only incidentals changing shared state (docs, conventions, shared infra); drop the group when Architecture/Decisions cover per-ticket scope.

  - Skip diff-visible items (merge resolutions, auto-review responses, refactors, cleanup), grouping small fixes into one bullet.

  - Test: would someone asking "why does X exist?" value it?

- **CRITICAL: Decisions obey the altitude invariant** (`pr-page-budget.md`) -- low-level choices (field, file location, signature, type) go appendix-only.

  - A decision earns the body when it changes behavior, cost, or risk no single file reveals.

- **State the decision, rationale and alternatives in that order.** Put the bold decision and rationale on one line. Use a `Considered:` sub-bullet to explain why you rejected the alternative.

  - Omit `Considered` only when no alternative was weighed - never write "none" or "N/A".

- Put `### Functional` before `### Technical`. Functional choices can divide non-engineers. Technical choices require engineering judgment.
  - Omit an empty subsection; no placeholder.

- Title each decision with the user-visible surprise. Explain the mechanism in sub-bullets and state the consequence of reversing the decision.

- **Reuse rationale: name ONE concrete future use with a ticket ref, never a speculative list.**
- Explain how each new method or function differs from existing ones.
- **"WARNING:" prefix on operational risks** -- on decisions/checklist items needing human coordination (maintenance windows, irreversible migrations).

- **CRITICAL: ZERO references to untracked session docs** -- never name the spec file, plan file, gitignored `.md`, internal task/AC numbers, commit SHAs in prose, or internal dependency files.
  - Check `git ls-files <name>` first. Keep tracked repository files. Replace untracked references with the value itself or remove them.

  - This overrides "copy reused content verbatim". Remove all `UTAC-N`/`DTAC-N`/`PR-N`/`D-N`/`R-N`/`OQ-N` tokens from pasted spec and plan text, including the appendix. Substitute the behavior each names or omit the token.

  - Keep the criteria. Quote their titles in Evidências and the out-of-scope list. Write the stack position as `PR <i> of <n>, base: <branch>`.
    - Why: a bare number means nothing to a reader.

- **Split a pasted plan/spec line over the density cap into a lead line plus sub-bullets, keeping every fact** -- cap and bad/good pair: [`bullet-style-example.md`](bullet-style-example.md#splitting-a-pasted-callout).

- **No shorthand the reviewer can't resolve** -- define team jargon, spec acronyms ("AC", "FR/NFR"), and implementation jargon on first use.

## Evidence

- **CRITICAL: Evidences proves the work was tested** -- automated coverage first, then manual evidence; nothing else belongs here.

- **CRITICAL: Open automated coverage with one line counting new tests and the criteria they cover.** List those criteria below it.
  - "covered by tests at path/spec.ts" isn't evidence; a count checkable against the diff is.

- **CRITICAL: List exactly this PR's acceptance criteria in Evidências, each by its quoted title** -- one bullet per criterion this PR proves, none that another PR of the stack owns.
  - Why: a count hides which criteria this PR proves, and another PR's criterion claims proof this diff lacks.

  - Keep the Given/When/Then body in the appendix only; the bullet carries the title and where its proof sits.

- **List the criteria later PRs own under `### Fora de escopo`, each by its quoted title** -- omit it on a stack's last PR and on a single-PR plan.
  - Why: a reviewer who cannot see what is out of scope flags the missing behavior as a gap.

- **Run `scripts/check-pr-criteria.py check-body` on every body built from a plan** -- step 4 of `SKILL.md` gives the call.

- Include manual evidence only for behavior automation could not verify. Follow [`manual-evidence.md`](manual-evidence.md) and omit this part if automation covers everything.

- **Skip what the checks tab renders as a badge** -- lint, build, security scans; screenshot only UI changes.

## How to format it

- **Bullets** -- bold topic prefix (`**Topic** --`); one short sentence per bullet, sub-bullets only when essential. Examples: [`bullet-style-example.md`](bullet-style-example.md).

- Use one sentence per paragraph only for independent claims, such as CI status, scope and count in Evidences. This rule excludes narrative in Context and Decisions.

  - Group sentences about the same topic in one paragraph. Start a new paragraph when the topic changes. See Contexto in [`pr-description-example.md`](pr-description-example.md).

- **CRITICAL: Cap every narrative paragraph at 2-4 sentences** -- split a longer topic into a second paragraph, or into bullets+sub-bullets of 1-2 sentences each.
  - Bad/good pair: [`bullet-style-example.md`](bullet-style-example.md#breaking-an-over-long-paragraph).

- **Section names AND body prose in PT-BR** -- translate headers and recurring terms; engineering jargon stays English. Examples: [`decision-quality.md`](decision-quality.md).

- **Blank line BEFORE every list** -- else CommonMark merges an ordered list not starting at `1.` into the paragraph above.

- Never use Markdown tables in PR bodies because they break on narrow screens. Always use bullets with evidence in a sub-bullet or inline collapsible block.

- **`>` blockquotes only for quoted content or per-bullet evidence pointers** -- a `>` at a section top inverts the H4 heading hierarchy.

- Follow the [shared JSON formatting rule](../../check-doc-format/SKILL.md) for authored snippets; [PR examples](json-format-example.md) show the compact and multiline shapes.

- **Absolute GitHub URLs for in-repo links** -- relative paths break in notifications/previews; use `https://github.com/<owner>/<repo>/blob/<branch>/<path>` (branch ref for PR-scoped, SHA for permalinks).
