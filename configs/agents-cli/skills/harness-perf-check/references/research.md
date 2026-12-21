# Research References - Performance-Check Budgets

Use these sources to justify a cut or propose a change to a budget in `SKILL.md`.

The summary table at the bottom answers most questions on its own. Open a sibling file only when you need the full citation for one budget.

## Where each budget's citations live

Open the file for the budget you need. Each covers a separate group of limits.

- [`research-claudemd-budgets.md`](research-claudemd-budgets.md) - how big CLAUDE.md may get.
  - [CLAUDE.md length](research-claudemd-budgets.md#claudemd-length) - 260 non-blank lines.
  - [CLAUDE.md chars](research-claudemd-budgets.md#claudemd-chars) - 40,000 characters.
  - [CLAUDE.md imports](research-claudemd-budgets.md#claudemd-imports) - zero `@path` imports.
  - [CLAUDE.md words per line](research-claudemd-budgets.md#claudemd-words-per-line) - 32 words.

- [`research-skill-budgets.md`](research-skill-budgets.md) - everything measured per skill.
  - [Skill size](research-skill-budgets.md#skill-size) - 500 non-blank lines.
  - [Skill count](research-skill-budgets.md#skill-count) - 128 skills.
  - [Skill words per SKILL.md](research-skill-budgets.md#skill-words-per-skillmd) - 2048 words.
  - [Skill description length](research-skill-budgets.md#skill-description-length) - 250 chars.
  - [Skill name length](research-skill-budgets.md#skill-name-length) - 64 chars.

- [`research-instruction-load-budgets.md`](research-instruction-load-budgets.md) - how many rules a file may carry.
  - [Instruction-count budgets](research-instruction-load-budgets.md#instruction-count-budgets) - 100 in CLAUDE.md, 200 across `*-standards`.
  - [CRITICAL emphasis ratio](research-instruction-load-budgets.md#critical-emphasis-ratio) - 16% per file.

## Summary

| Budget | Value | Anchor |
|---|---|---|
| CLAUDE.md non-blank lines | 260 | Marker-convention re-derivation ([Why] pairs ~2× lines/instruction); count is the real gate |
| CLAUDE.md characters | 40,000 | Floor of Claude Code 2.1.292's "Large CLAUDE.md will impact performance" startup warning |
| CLAUDE.md @path imports | 0 | Imports load at launch but escape every CLAUDE.md budget; Claude Code 2.1.292 import parser |
| CLAUDE.md words per line | 32 | User preference; prose-bloat guard |
| Skill total count | 128 | Maintainer-selected ceiling for first-party skills, with routing guidance informed by Anthropic's documented 100+ scale |
| Skill non-blank lines | 500 | Anthropic official best practice |
| Skill words per SKILL.md | 2048 | User preference; co-binds with 500 lines at ~4 words/line |
| Skill description chars | 250 | Claude Code 2.1.86 `/skills` listing cap |
| Skill name chars | 64 | Anthropic frontmatter validation hard cap |
| CLAUDE.md [Instruction] count | 100 | Deliberately tight share - well under IFScale 500 ceiling |
| *-standards [Instruction] total | 200 | Deliberately tight share - well under IFScale 500 ceiling |
| CRITICAL ratio per file | 16% | Reasoned (Pareto + Miller + ConInstruct); flagged for re-derivation |

When changing a budget, update this file and the table in `SKILL.md`.

If a source changes a limit, update the linked URL and check every skill against the new limit.

Examples include a change to Anthropic's skill-size guidance or the 250-character `/skills` cap.
