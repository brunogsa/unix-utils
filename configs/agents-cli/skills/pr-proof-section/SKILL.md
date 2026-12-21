---
name: pr-proof-section
description: "Render or validate the PT-BR Evidências section of a PR body or review guide. Rendering writes the requested Markdown fragment locally. Validation reports errors."
---

# Format PR evidence

Supply the exact base and head commits, risk rating, intent, proof sources, changed hunks and any findings that need human attention.
For a refresh, also supply the previous body and published CI results. Reuse these prepared inputs.

Choose the [recommended files](references/read-list.md) from the supplied diff and risk rating. Render the [section](references/evidence-section.md) at the supplied output path.

Use proof-standards for proof levels. Compare tests with the supplied merge base. Keep the recorded execution commits, omissions and gaps.

Validate the fragment or complete body with `python3 ~/unix-utils/configs/agents-cli/scripts/check-proof-section.py --risk <tier> <file>`.
Supply `--snapshot <full SHA>` for a complete wrapped review comment. Return the checked path, or the diagnostic and failing input.
