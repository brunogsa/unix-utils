# PR body budget: non-overlap invariant and one-page goal

Read this before drafting a PR body. Both `pr-writer` and `pr-finalizer` load it through the reference in `SKILL.md`.

## CRITICAL: the non-overlap invariant

**State each fact once.** Each section answers a different question.

- **Give each body section one question.** Keep the answer in that section.
  - Context → why this PR? Changes → what's different?

  - Decisions explain the choice, alternatives and rationale. Architecture shows how the pieces fit. Evidences shows how you verified the change.

- **Keep the diagram and remove bullets that repeat its flows.**
  - Decision bullets add only what diagrams can't: why, discarded options, consequences.

- **GitHub's Files changed tab lists the files** -- so Changes names behavior, not files.
- **CRITICAL: Copy reused content verbatim** -- paste when moved; don't re-author.
  - Paraphrasing hides duplicates as new content.

- **Use the appendix for additional detail.** Remove duplicates at the same altitude.
  - Diagrams live in Architecture, expanded, removed from appendix.
  - Excluded for the same reason, the body owning them: Background/Context, Goals, User Stories, and the plan's task breakdown.
  - Included: Testable Acceptance Criteria with their Automated tests trees, Functional Decisions, Technical Decisions, Non-Functional/Technical Requirements, and any section with no body counterpart.
  - No spec resolved → no acceptance-criteria or decision sections; code carries them.

- **CRITICAL: One subject may appear both places ONLY at different altitudes** -- body summary, appendix full.
  - If the summary and full text are interchangeable, remove the duplicate.
  - Acceptance criteria: body states count, appendix holds Given/When/Then.
  - Decisions: body summarizes, appendix holds full catalog verbatim.

- Reserve References for follow-ups. Omit links that already appear elsewhere.

- Before push: duplicated facts, diagrams, decisions, or links are defects.

## CRITICAL: the one-page goal

**The ideal description fits 64 rendered lines** -- reviewers reach the end without scrolling.

- **CRITICAL: Split those 64 lines across the sections** -- an overrun is recut per the cut order, never absorbed by a section still unwritten.
  - Jira/Linear and related-PR links: **4**.
  - Context: **17** - the heading plus at most 4 paragraphs of at most 4 lines each.
  - Changes: **10** - the heading plus 9 flat bullets, counting the two group labels.
  - Decisions: **15** - 3 headings plus 6 bullets for Functional and 6 for Technical.
  - Architecture: **5** - the heading plus at most 4 diagrams at one line each, every one left expanded.
  - Evidences: **8** for the standard section with one proof category. Additional categories use free space in the 64-line total.
    Tests, manual proof, gaps, risk explanation and guide use collapsed blocks.

  - Appendix: **5** - the heading, at most 1 line of intro, and one collapsed block per subsection.
  - The seven entries sum to exactly 64.

- **Unused Functional allowance transfers to Technical decisions, and back** -- 3 functional decisions free 3 more lines for technical ones.
  - No other pair transfers -- only these two sections' split swings with the PR's product/implementation mix.

- **Count rendered text plus one line per picture.** Every image and Mermaid diagram counts as one line regardless of its rendered size.
  - Blank lines, empty anchors, and collapsed content are free.
  - Count only the rendered `<summary>` of each collapsed `<details>`. This keeps the appendix within 5 lines even as its contents grow.
  - Move supporting details into collapsed blocks before cutting content.

- **CRITICAL: Count a line over ~95 rendered characters as two lines.** GitHub wraps the text in the description column.
  - A bullet that meets the 256-character density cap can still fill nearly three rendered lines.
  - Rendered, not source: a markdown link shows only its label, so a 200-character URL costs nothing.

- Run `~/.claude/skills/create-pr/scripts/check-pr-page-fit.py <file>` to measure the total and each section against the budgets above. It prints the breakdown even on success.
  - It also prints `words: N`, the collapsed word total from `count-doc-length.py`, beside the line verdict.

- **CRITICAL: Measure the ideal description, never the final body** -- a repo template's structure is arbitrary, so the script cannot attribute its lines to a budgeted section.

- **Use this cut order when a section exceeds its budget.** Preserve details in the appendix or collapsed blocks.
  - Repack past wrap width first: 4×90 chars cost 4; same words as 3×120 cost 6.

  - Drop bullets diagrams already encode.
  - Cut Decisions to those changing behavior, cost, or risk.
  - Merge Changes bullets describing the same delta.
  - Move scenario methodology prose to its collapsed block.

- Collapse manual scenarios and the appendix. Keep Context, Changes and Decisions visible for review.

- **Bodies over 64 lines recut through the order until they fit** -- never ship over.
  - Never raise budgets, never skip cut steps.
  - The cut order always provides a way to fit the content.
  - "Irreducible" means the order wasn't run to the end.
  - Keep the PR intact. The appendix holds supporting details, and reviewers can inspect the implementation in the diff.
