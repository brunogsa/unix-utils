---
name: pr-proof-section
description: "Render or validate the PT-BR Evidências section of a PR body or review guide. Rendering writes the requested Markdown fragment locally. Validation reports errors."
---

# Format PR evidence

For validation alone, skip rendering and go straight to the [validation step](#validation).

## Render or refresh

Supply the exact base and head commits, risk rating, intent, proof sources, changed hunks and any findings that need human attention.

For a refresh, also supply the previous body and published CI results. Reuse these prepared inputs.

Use the [rendering rules and example](references/evidence-section.md) to write the section at the supplied path. Choose the [recommended files](references/evidence-section.md#read-list) from the diff and risk rating.

Use proof-standards for proof levels. Compare tests with the supplied merge base. Keep the recorded execution commits, omissions and gaps.

## Validation

Validate the fragment or complete body with `python3 ~/unix-utils/configs/agents-cli/scripts/check-proof-section.py --risk <tier> <file>`.

Supply `--snapshot <full SHA>` for a complete wrapped review comment. Return the checked path, or the diagnostic and failing input.
