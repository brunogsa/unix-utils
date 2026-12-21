# Living spec and plan conventions

Keep `spec_<slug>.md` and `plan_<slug>.md` untracked in the current working directory (CWD) for the lifetime of the worktree.

Use the same descriptive slug for both filenames, with lowercase words separated by hyphens.

Base them on the ADRs, HLDs and LLDs that stay in the repo. Avoid citing the temporary files in committed material.

Write both documents in English so task titles, acceptance criteria and test references match the code.
Keep the main text brief. Preserve every template section and use `N/A - <reason>` when a section does not apply.

Put execution details in collapsed blocks after the exact top-level heading `# Appendix`.

Describe the behavior in cross-references. Use acceptance criterion (AC) identifiers only where the template requires them for automated tools.

Look for matching files at the top level of the CWD. Show the resolved paths.

A plan may exist without a spec. When the user approves the plan and says to start work, insert the [decision divider](../../../formats/decision-log.md#approval-and-revisions) in each document’s decision log.

During implementation, update both documents when present. Keep entries above the divider frozen and append decisions below it.

If only one spec and plan match, use them without prompting. If several match, number them and ask the user to choose or follow the caller's documented rule for unattended runs.

Quality-gate asks directly in the conversation when it finds multiple matches. Create-pr asks during the initial interview and implement asks during its initial checks.

In unattended runs, quality-gate lists the matches and the flags for choosing one, then stops. Implement requires a plan. Other callers can use the diff alone.

The human owns the spec's requirements and functional decisions. Use short titles, one thought per bullet and concise Given/When/Then scenarios.

Tools find entries by the acceptance criterion headings in the spec and the coverage list headers in the plan. Summarize the behavior wherever a reader needs a cross-reference.

Explain decisions in a commit message or a qualifying code comment so readers can find the rationale after you remove the worktree.
Use doc-standards for bullet gaps and mermaid-diagrams for diagrams. Write durable design documents and the PR description in their readers' language.
