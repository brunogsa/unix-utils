# Merging into the repo's PR template

`pr-finalizer` reads this before applying the repository template. Only the finalizer merges templates, so the main session can skip these rules.

**CRITICAL: The repo's template is the base structure, never the thing being replaced.**

- Keep every section and checkbox, sourced from the ideal description, not re-derived from the diff.

- Preserve every checklist item verbatim and in order. Only the repository template supplies a checklist.

- Mark checklist items `[x]` when applicable.
  - **An item with no local evidence to back it stays unchecked, reported as a caveat.**
    - Example: an e2e/integration check that needs infra this session doesn't have.
    - Never ask whether to go run it; the reviewer verifies and flips it on GitHub.

- Fit extra content from the ideal description into the template when possible. Otherwise add an appendix. Never replace the template.

- **CRITICAL: Always include `## Evidências`.** Rename the English or Portuguese evidence section to match this heading, or add it if missing. Preserve the shared section verbatim.
