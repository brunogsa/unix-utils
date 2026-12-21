# Read list

Use these rules to choose and order files in **Guia de review**.

The same block appears in authored bodies and review comments.

## Inputs

- Use the tier `SKILL.md` obtained from the risk-tier file through `rate-change-risk`.
  - A failed re-rating counts as High, as `rate-change-risk` says.

- Use the concern text and trimming rules from `rate-change-risk`.
  - Empty or whitespace-only text counts as no concern text.

## File cap by tier

The [risk tier](../../rate-change-risk/SKILL.md) caps code files at zero for Low, 2 for Medium and 4 for High.
Test files fall outside this cap, as described below.

- Rank changed hunks by how directly they contribute to the PR's unresolved scenarios, then by consequence and likelihood. Use concern matches to break risk ties, then diff order.

- List files in the order of their highest-ranked hunk.

- Stop at the tier's file cap for code files. A Low PR lists no code file.

- On a Low PR show the empty marker and any Human attention entry when available.

## Line cap

- Keep the listed hunks within 1024 changed lines in total, taking the riskiest hunks first.
  - Why: a reviewer's attention is limited, so the list stops at the lines one read can cover.

  - If a file's hunks exceed 1024 lines, list only its highest-ranked hunks within that limit.

- State in the block that the rest of a partly listed file is unread.

- Mark every Human attention entry omitted by the cap as unread. Keep these entries in the block. Mark all of them unread on a Low PR.
  - The entries come from the verdict file's "Human attention" section, defined in [quality-gate](../../quality-gate/SKILL.md).

## Test files

- List changed `*.spec.*` and `*.test.*` files ahead of every code file, ranked among themselves by the same hunk order.
  - Why: the author reviews the tests first to learn what the change must do, then scans the code against them.

- Exclude test files from the tier's file cap. Count their hunks toward the line cap.
  - The file cap limits how much code reviewers read after they check the tests.

- Count end-to-end and integration specs as test files. A file counts as one when its name matches the rule in `configs/agents-cli/scripts/quality_metrics/related_e2e_specs.py`, the same rule `get-excluded-specs-for-range.py` applies.
  - Why: a workspace test script often leaves these specs out of a plain run, so a changed source may be exercised only by them.

## Concern text

- A changed file matches the concern text when the file's path or any of its changed lines contains a word of the concern text, ignoring case.

- With concern text, list a matching file ahead of equally risky files.

- If no changed file matches the concern text, keep the riskiest-first order and report the lack of matches in the block.

- For whitespace-only text, keep the riskiest-first order and say nothing about a match.

## Block shape

- Give each file a commit-pinned `{file}:{line}` link followed by one PT-BR paragraph of up to four sentences.

- State the file's role in the flow, then explain what the PR changes there and how it affects the flow. Use declarative prose.

