# Research References - Performance-Check Budgets

Use these sources to justify a cut or propose a change to a budget in `SKILL.md`.

Start with the summary table below. Open another file only when you need the full citation for a limit.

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

- [`research-instruction-load-budgets.md`](research-instruction-load-budgets.md) explains the local count limits and the evidence behind them.
  - [Instruction-count budgets](research-instruction-load-budgets.md#instruction-count-budgets) cover the four components of Instruction Load and the independent checks.
  - [CRITICAL emphasis ratio](research-instruction-load-budgets.md#critical-emphasis-ratio) - 16% per file.

## Summary

| Budget | Value | Anchor |
|---|---|---|
| CLAUDE.md non-blank lines | 260 | Each [Why] adds a line per instruction. The separate instruction count limits how many rules fit. |
| CLAUDE.md characters | 40,000 | Lowest threshold for Claude Code 2.1.292’s "Large CLAUDE.md will impact performance" startup warning |
| CLAUDE.md @path imports | 0 | Claude Code 2.1.292 loads imports at launch, but the CLAUDE.md limits miss them. |
| CLAUDE.md words per line | 32 | The user chose this limit to keep lines easy to scan. |
| Skill total count | 128 | The maintainer chose this limit for first-party skills. Anthropic describes choosing among 100+ skills. |
| Skill non-blank lines | 500 | Anthropic official best practice |
| Skill words per SKILL.md | 2048 | The user chose this to match 500 lines at about 4 words per line. |
| Skill description chars | 250 | Claude Code 2.1.86 `/skills` listing cap |
| Skill name chars | 64 | Anthropic frontmatter validation hard cap |
| Global instructions | 32 | Count marked rules once. |
| Common standards | 128 | Apply this limit independently to marked rules and declared budgets. |
| Canonical roles | 16 | Count originals across both clients. |
| Discoverable skills | 64 | Include up to 16 authored principles. |
| Instruction Load | 512 | Sum the four counts using measured rules. Each component must also pass. The temporary cap will return to 256. |
| CRITICAL ratio per file | 16% | Estimate based on Pareto, Miller and ConInstruct. Recalculate when measurements become available. |

When changing a budget, update this file and the table in `SKILL.md`.

If a source changes a limit, update the linked URL and check every skill against the new limit.

Examples include a change to Anthropic's skill-size guidance or the 250-character `/skills` cap.
