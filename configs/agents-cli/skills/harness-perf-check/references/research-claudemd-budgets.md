# Research - CLAUDE.md size budgets

This file explains the four CLAUDE.md limits of 260 non-blank lines, 40,000 characters, zero `@path` imports and 32 words per line.

See [`research-instruction-load-budgets.md`](research-instruction-load-budgets.md) for the separate instruction-count and CRITICAL-ratio budgets.

[`research.md`](research.md) links to all three files and summarizes the limits in a table.

## CLAUDE.md length

**Budget: 260 non-blank lines**

### Marker-convention re-derivation (200 → 260)

The original 200-line limit assumed that "a line roughly equals an instruction". That held when each directive stood alone, before the file used markers.

Each `[Instruction]` now has a `[Why]` line and may have `[Example]` lines.

At 100 instructions, the pairs alone use 200 non-blank lines, before headings or the Counting-conventions section.

A 200-line limit would prevent the file from using all 100 instructions.

The 100-instruction limit controls how many rules load. The **260** lines allow 200 for the pairs and about 60 for headings, counting conventions and examples.

The line limit bounds the extra text these markers require.

### Jaroslawicz et al. 2025 - instruction adherence peaks at 150-200

*How Many Instructions Can LLMs Follow at Once?* arXiv:2507.11538

https://arxiv.org/abs/2507.11538

IFScale tested 20 frontier models.

- "Mid-range peaks around 150-200 instructions" before selective attention degrades.
- Best models drop to 68% accuracy at 500 instructions.
- Reasoning models hold up better through 100-250.

The 150-200 peak applies to *instruction count*. The markers measure that directly against the 100-instruction limit. The separate 260-line limit allows room for the markers as explained above.

### Community consensus - 200 ideal, 300 ceiling

- HumanLayer, *Writing a good CLAUDE.md* - https://www.humanlayer.dev/blog/writing-a-good-claude-md
- In anthropics/claude-code#5502, users report Claude following CLAUDE.md less reliably. See https://github.com/anthropics/claude-code/issues/5502

### arXiv 2603.13351 - context interference

*Prompt Complexity Dilutes Structured Reasoning* - https://arxiv.org/html/2603.13351v1

A STAR task scored 100% on its own and 0-30% alongside competing instructions. That supports cutting unnecessary text from CLAUDE.md even below the line limit.

### Anthropic - Claude Code best practices

https://code.claude.com/docs/en/best-practices says "Keep CLAUDE.md short and human-readable." It gives no numeric limit.

---

## CLAUDE.md chars

**Budget: 40,000 characters**

### Claude Code binary - the "Large CLAUDE.md" warning

The calculation comes from the Claude Code 2.1.292 binary (`~/.local/share/claude/versions/2.1.292`, extracted 2026-10-07).

- Function `S7e` computes the per-file instruction limit as `max(40000, round(contextWindow * 0.05 * charsPerToken))`.
- `charsPerToken` is 4 for pre-Claude-5 models and 3 otherwise.
- For a 200k context window, 200000 * 0.05 * 3 = 30,000. The minimum raises this to 40,000.
- A 1M-context model gets 150,000.
- Warning text: "Large <file> will impact performance (<n> chars > <limit>)".
- `<n>` is the JavaScript string length. It matches the character count for text without characters above U+FFFF.
- `check.py` counts code points as the file's bytes minus its UTF-8 continuation bytes (`0x80`-`0xBF`), independent of locale.

The project uses 40,000 because it is the strictest limit across models. A CLAUDE.md that passes avoids the warning.

Claude Code also warns "Instruction files will impact performance: N files, X chars in total > Y".

- Y = `max(120000, per-file limit)`. Claude Code totals all loaded instruction files, including user, project and local CLAUDE.md files and rules directories.
- `check.py` skips this total because it depends on the project the session runs in.

The documentation at https://code.claude.com/docs/en/memory omits the 40k threshold. It says "target under 200 lines per CLAUDE.md file" (see [CLAUDE.md length](#claudemd-length)).

It also says "Claude Code skips a file over 4 MiB" (the binary has `CB=4194304`).

When a Claude Code release changes the warning, byte-search the current binary for `will impact performance` and inspect the limit function the warning calls.

Search by warning text because minified names like `S7e` change every release.

---

## CLAUDE.md imports

**Budget: 0 `@path` imports**

These rules come from the Claude Code 2.1.292 binary (extracted 2026-10-07).

- The import regex is `/(?:^|\s)@((?:[^\s\\]|\\ )+)/g`, applied only to markdown text tokens.
- It skips fenced code blocks and inline code spans, and strips HTML comments.
- A path counts when it starts with `./`, `~/`, `/x`, or `[a-zA-Z0-9._-]`.

The documentation at https://code.claude.com/docs/en/memory explains how imports load.

- "Imports help you organize a long file but don't reduce its context cost, because imported files also load at launch."
- "Each CLAUDE.md, rules file, and `@path` import counts as a separate file."
- "Import parsing skips Markdown code spans and fenced code blocks."

Each CLAUDE.md check in `check.py` sees only the file itself. Imports add text at every launch while escaping those checks, including the 40,000-character warning. That explains the zero limit.

`check.py` follows the parser, so documenting the rule in backticks passes. It deliberately flags `@x` even inside HTML comments because the rule is "never".

To verify the rule again, search the current binary for `(?:^|\s)@((?:[^\s\\]|\\ )+)`. Minified function names change.

---

## CLAUDE.md words per line

**Budget: 32 words per line**

The user chose this limit to support the "Prefer scannable shape" principle in CLAUDE.md. It has no external source.

The limit keeps prose easy to scan.

- 32 words take about two full sentences or 200 characters, near the upper limit for comfortable scanning.
- Most principles should take fewer words.
- Treat 32 words as a maximum.

