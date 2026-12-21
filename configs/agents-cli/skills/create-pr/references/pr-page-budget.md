# PR body budget: non-overlap invariant and one-page goal

Read this before drafting a PR body. Both `pr-writer` and `pr-finalizer` load it through the reference in `SKILL.md`.

## CRITICAL: the non-overlap invariant

**State each fact once.** Each section answers a different question.

- **Give each body section one question.** Keep the answer in that section.
  - Use Context to explain why the PR exists and Changes to describe what differs.

  - Use Decisions to explain the choice, alternatives and rationale. Architecture shows how the pieces fit. Evidences shows how you verified the change.

- **Keep the diagram and remove bullets that repeat its flows.**
  - Use decision bullets only for what the diagrams cannot show, including the reasons, rejected alternatives and consequences.

- **Describe behavior in Changes.** GitHub already lists the files in the Files changed tab.
- **CRITICAL: Copy reused content verbatim.** Paste it unchanged when you move it.
  - Paraphrasing hides duplicates as new content.

- **Use the appendix for additional detail.** Remove anything that repeats the body at the same level of detail.
  - Keep diagrams expanded in Architecture. Remove them from the appendix.
  - Leave Background/Context, Goals, User Stories and the plan’s task breakdown out of the appendix. The body already covers them.
  - Include Testable Acceptance Criteria with their Automated tests trees, Functional Decisions, Technical Decisions, Non-Functional/Technical Requirements and any section the body lacks.
  - If you find no spec, omit the acceptance criteria and decision sections. The code contains that information.

- **CRITICAL: Cover the same subject in both places ONLY if the body summarizes it and the appendix gives the full detail.**
  - If the summary and full text are interchangeable, remove the duplicate.
  - Count acceptance criteria in the body. Put Given/When/Then in the appendix.
  - Summarize decisions in the body. Copy the full catalog verbatim into the appendix.

- Reserve References for follow-ups. Omit links that already appear elsewhere.

- Treat any repeated facts, diagrams, decisions or links as defects before pushing.

## CRITICAL: the one-page goal

**Keep the ideal description within 64 rendered lines** so reviewers can reach the end without scrolling.

- **CRITICAL: Divide the 64 lines among the sections.** If a section runs over, follow the cut order below. Never borrow from a section you have yet to write.
  - Allow **4** lines for Jira/Linear and related PR links.
  - Context gets **17** lines for the heading and up to 4 paragraphs of at most 4 lines each.
  - Changes gets **10** lines for the heading and 9 flat bullets, including both group labels.
  - Decisions gets **15** lines for 3 headings, 6 Functional bullets and 6 Technical bullets.
  - Architecture gets **5** lines for the heading and up to 4 diagrams. Leave every diagram expanded and count one line each.
  - Allow **8** lines for the standard Evidences section with one proof category. Use spare lines from the 64-line total for additional categories.
    - Collapse the blocks for tests, manual proof, gaps, risk explanation and guide.

  - The appendix gets **5** lines for the heading, at most 1 introductory line and one collapsed block per subsection.
  - The seven entries sum to exactly 64.

- **Functional and Technical decisions can use each other’s spare lines.** For example, 3 functional decisions leave 3 extra lines for technical ones.
  - Never transfer lines between any other sections. Only this split depends on the mix of product and implementation decisions.

- **Count rendered text plus one line per picture.** Every image and Mermaid diagram counts as one line regardless of its rendered size.
  - Blank lines, empty anchors, and collapsed content are free.
  - Count only the rendered `<summary>` of each collapsed `<details>`. This keeps the appendix within 5 lines even as its contents grow.
  - Move supporting details into collapsed blocks before cutting content.

- **CRITICAL: Count a line over ~95 rendered characters as two lines.** GitHub wraps the text in the description column.
  - A bullet that meets the 256-character density cap can still fill nearly three rendered lines.
  - Count what readers see. A Markdown link shows only its label, so a 200-character URL costs nothing.

- Run `~/.claude/skills/create-pr/scripts/check-pr-page-fit.py <file>` to measure the total and each section against the budgets above. It prints the breakdown even on success.
  - It also prints `words: N`, the collapsed word total from `count-doc-length.py`, beside the line verdict.

- **CRITICAL: Measure the ideal description, never the final body.** Repository templates vary, so the script cannot tell which section to charge for each line.

- **Use this cut order when a section exceeds its budget.** Preserve details in the appendix or collapsed blocks.
  - First rearrange lines that wrap. Four lines of 90 characters count as 4 lines. The same words in 3 lines of 120 count as 6.

  - Drop bullets that repeat the diagrams.
  - Cut Decisions to those changing behavior, cost, or risk.
  - Merge bullets in Changes that describe the same change.
  - Move details of how you ran each scenario into its collapsed block.

- Collapse manual scenarios and the appendix. Keep Context, Changes and Decisions visible for review.

- **If the body exceeds 64 lines, repeat the cuts in order until it fits.** Never publish an overlong body.
  - Never raise budgets, never skip cut steps.
  - The cut order always provides a way to fit the content.
  - If the body still looks impossible to shorten, you have yet to finish the cut order.
  - Keep the PR intact. The appendix holds supporting details, and reviewers can inspect the implementation in the diff.
