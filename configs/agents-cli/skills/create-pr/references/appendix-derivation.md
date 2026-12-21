# Appendix derivation - which spec/plan sections reach the PR

Read this after the step 1 interview on every `create-pr` run. Use it to choose appendix sections and extract content from the spec and plan.

- **Choose the appendix sections without asking the user.** Start with the spec and plan you found. Remove sections the body already covers.
  - Read [`pr-page-budget.md`](pr-page-budget.md) to decide how much detail to show and which sections to include or exclude.
  - Write `### References` separately. Keep the appendix even if you cannot find a spec or plan.

- **CRITICAL: Use scripts to extract both parts of the spec and plan verbatim.** The main session derives the section list. The step 2 agent runs the extractors.
  - Use `scripts/extract-md-sections.py` for sections. Put every fenced `mermaid` block from `scripts/extract-mermaid-blocks.py` in Architecture. Leave those diagrams out of the appendix.
  - Summarizing a section or redrawing a diagram can change what reviewers approved. No later check detects that change.
