---
name: format-pr-evidence
description: "Render or validate the PT-BR Evidências section of a PR body or review guide. Rendering writes the requested Markdown fragment locally. Validation reports errors."
---

# Format PR evidence

Pass the pinned base and head, risk rating, intent, proof sources, and the
changed hunks and any findings requiring human attention. For a refresh also supply the
previous body and published CI results. Reuse these prepared inputs.

Choose the [recommended files](references/read-list.md) from the supplied diff and risk rating.
Render the [section](references/evidence-section.md) at the supplied output
path. Use evidence-standards for proof levels. Classify test changes against
the supplied merge base. Preserve execution stamps, omissions and gaps.

Validate the fragment or complete body with the shared harness command
`python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/check-evidence-section.py --risk <tier> <file>`.
Supply `--snapshot <full SHA>` for a complete wrapped review comment.
Return the checked path, or the diagnostic and failing input.
