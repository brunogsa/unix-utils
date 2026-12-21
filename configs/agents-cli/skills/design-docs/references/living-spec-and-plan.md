# Living spec and plan conventions

Keep `spec_<slug>.md` and `plan_<slug>.md` untracked in the current working directory (CWD) for the lifetime of the worktree.
Use the same descriptive kebab-case slug for both.
Base them on durable ADRs, HLDs and LLDs. Avoid citing the temporary files in committed material.

Write both documents in English so task titles, acceptance criteria and test references match the code.
Keep the main text brief. Preserve every template section and use `N/A - <reason>` when a section does not apply.
Put execution details in collapsed blocks after the literal H1 `# Appendix`.
Describe the behavior in cross-references. Keep AC identifiers only where the template requires machine-readable anchors.

Look for candidates at the top level of CWD. Show the resolved paths.
A plan may exist without a spec. During implementation, update both documents and append decisions below the decision divider.

Use the sole spec and plan without prompting. If several match, number the candidates and ask the user to choose or follow the caller's documented unattended rule.
Quality-gate asks inline, create-pr asks during the initial interview and implement asks during preflight.
Unattended quality-gate lists the candidates and selection flags, then stops. Implement requires a plan. Other consumers can use the diff alone.

The human owns the spec's requirements and functional decisions. Use short titles, one thought per bullet and concise Given/When/Then scenarios.
Tools use the spec's acceptance-criterion headings and the plan's coverage-list headers as anchors. Summarize the behavior wherever a reader needs a cross-reference.

Explain decisions in a commit message or a qualifying code comment so readers can find the rationale after you remove the worktree.
Use doc-standards for bullet gaps and mermaid-diagrams for diagrams. Write durable design documents and the PR description in their readers' language.
