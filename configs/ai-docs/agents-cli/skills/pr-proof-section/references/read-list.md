# Read list

Use these rules to choose and order files in **Guia de review**.

The same block appears in authored bodies and review comments.

## Inputs

- The tier is the one `SKILL.md` resolved through the risk-tier file, per the `rate-change-risk` skill.
  - A failed re-rating counts as High, as `rate-change-risk` says.

- The concern text is the text `rate-change-risk` defines, trimmed as it says.
  - Empty or whitespace-only text counts as no concern text.

## File cap by tier

The [risk tier](../../rate-change-risk/SKILL.md) sets the cap. Low lists zero files, Medium at most 2, and High at most 4 code files. Test files fall outside the cap, per Test files below.

- Rank changed hunks by how directly they contribute to the PR's unresolved scenarios, then by consequence and likelihood. Use concern matches to break risk ties, then diff order.

- List files in the order of their highest-ranked hunk.

- Stop at the tier's file cap for code files. A Low PR lists no code file.

- On a Low PR show the empty marker and any Human attention entry when available.

## Line cap

- Keep the listed hunks within 1024 changed lines in total, taking the riskiest hunks first.
  - Why: a reviewer's attention is limited, so the list stops at the lines one read can cover.

  - A file whose own hunks exceed 1024 lines is listed with only its highest-ranked hunks, up to 1024 lines.

- State in the block that the rest of a partly listed file is unread.

- A Human attention entry the cap leaves off is marked unread, never dropped. On a Low PR every Human attention entry is marked unread.
  - The entries come from the verdict file's "Human attention" section, defined in [quality-gate](../../quality-gate/SKILL.md).

## Test files

- List changed `*.spec.*` and `*.test.*` files ahead of every code file, ranked among themselves by the same hunk order.
  - Why: the author reviews the tests first to learn what the change must do, then scans the code against them.

- Leave test files out of the tier's file cap; the cap counts code files only. The line cap still covers test hunks.
  - Why: the cap bounds the code a reviewer must read, while tests are the reading order's entry point.

- Count end-to-end and integration specs as test files. A file counts as one when its name matches the rule in `configs/ai-docs/agents-cli/scripts/quality_metrics/related_e2e_specs.py`, the same rule `get-excluded-specs-for-range.py` applies.
  - Why: a workspace test script often leaves these specs out of a plain run, so a changed source may be exercised only by them.

## Concern text

- A changed file matches the concern text when the file's path or any of its changed lines contains a word of the concern text, ignoring case.

- With concern text, list a matching file ahead of equally risky files.

- Concern text that matches no changed file leaves the riskiest-first order unchanged; say in the block that no changed file matched it.

- For whitespace-only text, keep the riskiest-first order and say nothing about a match.

## Block shape

- Give each file a commit-pinned `{file}:{line}` link followed by one PT-BR paragraph of up to four sentences.

- State the file's role in the flow, then explain what the PR changes there and how it affects the flow. Use declarative prose.

