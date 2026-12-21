# Appendix derivation - which spec/plan sections reach the PR

Read this after the step 1 interview on every `create-pr` run. Use it to choose appendix sections and extract content from the spec and plan.

- **Derive the appendix's section list without asking the user.** Start with the resolved spec and plan. Remove sections the body already covers.
  - Read [`pr-page-budget.md`](pr-page-budget.md) for the altitude rule and which sections to include or exclude.
  - Write `### References` separately. Keep the appendix even when no spec or plan resolves.

- **CRITICAL: Use scripts to extract both parts of the spec and plan verbatim.** The main session derives the section list. The step 2 agent runs the extractors.
  - Sections come from `scripts/extract-md-sections.py`. The Architecture section takes every fenced `mermaid` block from `scripts/extract-mermaid-blocks.py`, leaving those diagrams out of the appendix.
  - Summarizing a section or redrawing a diagram can change what reviewers approved. No later check detects that change.
