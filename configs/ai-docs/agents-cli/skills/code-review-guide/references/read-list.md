# Read list

Read this in Step 3, before the writer prompt. It holds how the guide's "Leitura recomendada" block is built: which files, how many, and in what order.

The block lives only in the posted guide comment. Neither the local verdict file nor the PR description holds a read list.

## Inputs

- The tier is the one `SKILL.md` resolved through the risk-tier file, per the `review-risk` skill.
  - A failed re-rating counts as High, as `review-risk` says.

- The concern text is the text `review-risk` defines, trimmed as it says.
  - Empty or whitespace-only text counts as no concern text.

## File cap by tier

The caps are the "Files `code-review-guide` lists" column of the tier table in "Run count by tier" in the `quality-gate` skill: Low none, Medium at most 2, High at most 4.

- Rank each changed hunk by the `review-risk` tier it alone would get, High first, then Medium, then Low, with ties in diff order.

- List files in the order of their highest-ranked hunk.

- Stop at the tier's file cap. A Low PR lists no file.

- On a Low PR with no Human attention entry, omit the block.

## Line cap

- Keep the listed hunks within 1024 changed lines in total, taking the riskiest hunks first.
  - Why: a reviewer's attention is limited, so the list stops at the lines one read can cover.

  - A file whose own hunks exceed 1024 lines is listed with only its highest-ranked hunks, up to 1024 lines.

- State in the block that the rest of a partly listed file is unread.

- A Human attention entry the cap leaves off is marked unread, never dropped. On a Low PR every Human attention entry is marked unread.
  - The entries come from the verdict file's "Human attention" section, defined in [`merge-and-verify-verdict.md`](../../quality-gate/references/merge-and-verify-verdict.md).

## Test files

- Leave `*.spec.*` and `*.test.*` files off the list.
  - Why: a reader's limited attention goes to the code under test, not its test.

- Keep an end-to-end or integration test eligible. The file counts as one when its name matches the rule in `configs/ai-docs/agents-cli/scripts/quality_metrics/related_e2e_specs.py`, the same rule `get-excluded-specs-for-range.py` applies.
  - Why: a workspace test script often leaves these specs out of a plain run, so a changed source may be exercised only by them.

## Concern text

- A changed file matches the concern text when the file's path or any of its changed lines contains a word of the concern text, ignoring case.

- With concern text, list first the files that match it, then fill the rest riskiest first, still within both caps.

- Concern text that matches no changed file leaves the riskiest-first order unchanged; say in the block that no changed file matched it.

- For whitespace-only text, keep the riskiest-first order and say nothing about a match.

## Block shape

- Write one bullet per listed file, as the template's `{file}:{line}` link, with a one-sentence PT-BR reason.

## Posting failure

If the post fails, the run fails loudly and prints the read list in its output, so the developer still has it.
