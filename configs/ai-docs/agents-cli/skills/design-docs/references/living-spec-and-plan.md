# Living spec and plan conventions

Keep `spec_<slug>.md` and `plan_<slug>.md` in CWD, untracked for the worktree’s lifetime. Pair them with the same descriptive kebab-case slug. Avoid citing these ephemeral files from committed material. Durable ADRs, HLDs and LLDs supply their inputs.

Write the documents in English so task titles, acceptance criteria and test breadcrumbs match the code. Keep the human body brief. Preserve every template section, using its `N/A - <reason>` form when inapplicable. A literal H1 `# Appendix` separates the body from execution detail in collapsed blocks. Use behavior descriptions in cross-references; retain AC identifiers only where the template requires machine-readable anchors.

Discover candidates at the top level of CWD. Show the resolved paths. When several matches exist, the caller obtains a selection or follows its documented unattended ambiguity rule. A plan may exist without a spec. During implementation, keep both documents current and append decisions below the decision divider.

Use the sole spec and plan without prompting. On ambiguity, list the candidates by number. Quality-gate asks inline, create-pr includes the choice in its initial interview, and implement asks during preflight. Unattended quality-gate lists the candidates and selection flags, then stops. Implement requires a plan. Other consumers can use the diff alone.

The human owns the spec's requirements and functional decisions. Keep short titles, one thought per bullet and concise Given/When/Then scenarios. The spec's acceptance-criterion headings and the plan's coverage-list headers are machine anchors. Recap the behavior wherever a human needs a cross-reference.

Put a decision's rationale directly in a commit or a qualifying code comment so it remains accessible after the worktree is removed. Use doc-standards for bullet gaps and mermaid-diagrams for diagrams. Durable design documents and the PR description use their readers' language.
