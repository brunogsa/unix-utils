# PR writing style: content, evidence, formatting

## What to write

- **CRITICAL: Write the shortest version that still teaches.** Cut sentences that add nothing for the reviewer.

- Focus the PR summary on behavior that matters to reviewers, risks and evidence. Leave the full list of cases in the tests and the spec appendix when present.

- **Never repeat what the diff shows.** Omit file names, line counts and statements like "added X function".
  - Explain the reasoning, trade-offs and rejected alternatives the diff cannot show.

- Follow [`pr-template.md`](pr-template.md) for the required sections and their order. Omit a section only if it does not apply.

- **Organize the Context section by business topic. Never write one paragraph per ticket.** Use the spec’s Background or commits.
  1. Explain the problem users face.
  2. Describe the larger goal or epic.
  3. Report related dependencies’ status.
  4. Use bullets and sub-bullets to show this PR's scope for each ticket.

- **CRITICAL: Write Changes as a changelog.** Use one flat line per change. Omit narrative, sub-bullets and the `**Topic** --` prefix.
  - Readers should see every change by scanning the list.

- **Separate planned from incidental changes** using the two groups `**Planejado:**` and `**Descobertas durante o desenvolvimento, também endereçadas:**`.
  - Keep only incidental changes to shared documentation, conventions or infrastructure. Omit this group when Architecture and Decisions cover each ticket’s scope.

  - Skip visible merge resolutions, automated review responses, refactors and cleanup. Group small fixes in one bullet.

  - Would this help someone asking "why does X exist?"

- **CRITICAL: Keep low-level decisions about fields, file locations, signatures and types in the appendix only.** Follow `pr-page-budget.md`.

  - Include decisions affecting behavior, cost or risk that no single file reveals.

- **State the decision, rationale and alternatives in that order.** Put the bold decision and rationale on one line. Use a `Considered:` sub-bullet to explain why you rejected the alternative.

  - Omit `Considered` only when you weighed no alternatives. Never write "none" or "N/A".

- Put `### Functional` before `### Technical`. Functional choices can divide non-engineers. Technical choices require engineering judgment.
  - Omit empty subsections without leaving a placeholder.

- Title decisions with what might surprise users. Explain how they work in sub-bullets and what reversing them would change.

- **Justify reuse with ONE concrete future use and a ticket reference. Never list speculative uses.**
- Explain how each new method or function differs from existing ones.
- **Prefix operational risks with "WARNING:"** on decisions or checklist items requiring coordination, such as maintenance windows or irreversible migrations.

- **CRITICAL: ZERO references to untracked session docs.** Never name spec or plan files, gitignored `.md` files, internal task or acceptance criterion numbers, commit SHAs in prose or internal dependency files.
  - Check `git ls-files <name>` first. Keep tracked repository files. Replace untracked references with the value itself or remove them.

  - This overrides "copy reused content verbatim". Remove all `UTAC-N`/`DTAC-N`/`PR-N`/`D-N`/`R-N`/`OQ-N` tokens from pasted spec and plan text, including the appendix. Substitute the behavior each names or omit the token.

  - Keep the criteria. Quote their titles in Evidências and the out-of-scope list. Write the stack position as `PR <i> of <n>, base: <branch>`.
    - A bare number means nothing to a reader.

- **Split pasted plan or spec lines over the density limit into a lead line and sub-bullets. Keep every fact.** See limits and examples in [`bullet-style-example.md`](bullet-style-example.md#splitting-a-pasted-callout).

- **Explain unfamiliar shorthand.** Define team jargon, spec acronyms ("AC", "FR/NFR") and implementation terms on first use.

## Evidence

- **CRITICAL: Use Evidences to prove you tested the change.** Show automated coverage first, then manual evidence. Include nothing else.

- **CRITICAL: Open automated coverage with one line counting new tests and the criteria they cover.** List those criteria below it.
  - Readers can verify counts against the diff. "covered by tests at path/spec.ts" gives no count.

- **CRITICAL: List exactly this PR's acceptance criteria in Evidências.** Quote one title per bullet. Exclude other PRs’ criteria.
  - Counts hide which criteria this PR proves. Another PR’s criterion claims proof this diff lacks.

  - Keep Given/When/Then in the appendix only. Give the title and location of the proof in the bullet.

- **Quote later PRs’ criterion titles under `### Fora de escopo`.** Omit this section on the last PR or a single-PR plan.
  - Otherwise reviewers may flag out-of-scope behavior as missing.

- **Run `scripts/check-pr-criteria.py check-body` on every body built from a plan.** See step 4 of `SKILL.md` for the command.

- Include manual evidence only for behavior automation could not verify. Follow [`manual-evidence.md`](manual-evidence.md) and omit this part if automation covers everything.

- **Skip checks already shown as badges** in the checks tab, including lint, build and security scans. Use screenshots only for UI changes.

## How to format it

- **Start bullets with a bold topic** (`**Topic** --`). Write one short sentence each, adding sub-bullets only when essential. See [`bullet-style-example.md`](bullet-style-example.md).

- Use one sentence per paragraph only for independent claims, such as CI status, scope and count in Evidences. This rule excludes narrative in Context and Decisions.

  - Group sentences about the same topic in one paragraph. Start a new paragraph when the topic changes. See Contexto in [`pr-description-example.md`](pr-description-example.md).

- **CRITICAL: Limit each narrative paragraph to 2-4 sentences.** For longer topics, start a second paragraph or use bullets and sub-bullets of 1-2 sentences each.
  - Compare the two versions in [`bullet-style-example.md`](bullet-style-example.md#breaking-an-over-long-paragraph).

- **Section names AND body prose in PT-BR** means you must translate headings and recurring terms. Keep engineering terms in English. See [`decision-quality.md`](decision-quality.md).

- **Leave a blank line BEFORE every list.** Otherwise CommonMark merges ordered lists starting with a number other than `1.` into the preceding paragraph.

- Never use Markdown tables in PR bodies because they break on narrow screens. Always use bullets with evidence in a sub-bullet or inline collapsible block.

- **Use `>` blockquotes only for quotations or pointers to evidence for individual bullets.** Starting a section with `>` reverses the H4 heading hierarchy.

- Follow the [shared JSON formatting rule](../../check-doc-format/SKILL.md) for snippets you write. [PR examples](json-format-example.md) show both compact and multiline formats.

- **Absolute GitHub URLs are mandatory for repository links.** Relative paths break in previews and notifications. Use `https://github.com/<owner>/<repo>/blob/<branch>/<path>` with a branch for PR links or a SHA for permalinks.
