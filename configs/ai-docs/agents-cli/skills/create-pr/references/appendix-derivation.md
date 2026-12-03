# Appendix derivation - which spec/plan sections reach the PR

Read this on every `create-pr` run (step 1), after the interview answers are in - the rules for deriving the appendix's section list and for how spec/plan content reaches the PR.

- **Derive the appendix's section list - never ask the user for it** -- it is the resolved spec/plan minus every section the body already renders.
  - Which sections are excluded, which are included, and the altitude rule behind the split: [`pr-page-budget.md`](pr-page-budget.md), a mandatory read already.
  - `### References` joins them there as authored content, so the appendix survives even when no spec/plan resolved.

- **CRITICAL: Both halves of a spec/plan reach the PR by script, never by re-authoring** -- the main session derives the list, and step 2's agent runs the extractors.
  - Sections come from `scripts/extract-md-sections.py`. The Architecture section takes every fenced `mermaid` block from `scripts/extract-mermaid-blocks.py`, leaving those diagrams out of the appendix.
  - A re-summarized section or a re-drawn diagram diverges from what the spec/plan was reviewed against, and nothing downstream catches the divergence.
