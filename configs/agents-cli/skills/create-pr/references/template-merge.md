# Merging into the repo's PR template

`pr-finalizer` reads this before applying the repository template. Only the finalizer merges templates, so the main session can skip these rules.

**CRITICAL: Always build on the repo's template. Never replace it.**

- Keep every section and checkbox. Fill them from the ideal description. Never reconstruct them from the diff.

- Preserve every checklist item verbatim and in order. Only the repository template supplies a checklist.

- Mark checklist items `[x]` when applicable.
  - **Leave items unchecked if you lack local evidence. Report each as a caveat.**
    - For example, an end-to-end or integration check may need infrastructure this session lacks.
    - Never ask whether to run it. The reviewer verifies it and checks the box on GitHub.

- Fit extra content from the ideal description into the template when possible. Otherwise add an appendix. Never replace the template.

- **CRITICAL: Always include `## Evidências`.** Rename the English or Portuguese evidence section to match this heading, or add it if missing. Preserve the shared section verbatim.
