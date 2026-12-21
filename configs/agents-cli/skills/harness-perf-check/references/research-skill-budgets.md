# Research - skill count, size, and metadata budgets

Citations behind the skill budgets: 500 non-blank lines, 2048 words, 128 total skills, 250 description chars, and 64 name chars.

[`research.md`](research.md) indexes all three research files and carries the summary table.

## Skill size

**Budget: 500 non-blank lines per SKILL.md**

### Anthropic official - skill authoring best practices

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

Explicit mandates:
- SKILL.md body **under 500 lines** for optimal performance
- `description` max 1024 chars
- `name` max 64 chars
- Reference files >100 lines should include a table of contents
- Reference links one level deep

### Anthropic - skill-creator reference

https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md - progressive-disclosure folder layout (SKILL.md + scripts/ + references/) and writing patterns.

---

## Skill count

**Budget: 128 first-party skills**

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

Anthropic describes how Claude selects a skill by its description.

The docs state twice that Claude "choose[s] the right Skill from potentially 100+ available Skills."

The docs describe routing among 100+ skills without warning about that count.

Loading a skill name and a description of at most 250 characters takes an estimated 30-50 tokens.

At that estimate, 128 skills use about 3,840 to 6,400 tokens, or 1.9% to 3.2% of a 200k context window.

Similar descriptions make it harder for Claude to select the right skill.

The maintainer raised the ceiling to 128 to allow distinct review skills. Anthropic's routing scale is context for the choice. The local budget remains a project preference.

---

## Skill words per SKILL.md

**Budget: 2048 words per SKILL.md**

The user chose this limit to align with the 500-line cap. It has no external source.

- At ~4 words per line (typical for imperative instructions with bullets), 500 lines ≈ 2000 words.
- The 2048-word limit allows 48 words above that estimate.
- Reading a skill of that length takes about 8-10 minutes.

---

## Skill description length

**Budget: 250 characters per `description` frontmatter field**

### Claude Code - `/skills` display cap (the routing-effective limit)

*Claude Code changelog v2.1.86* - https://github.com/anthropics/claude-code/issues/40121

Verbatim from the changelog:

> "Skill descriptions in the `/skills` listing are now capped at 250 characters to reduce context usage."

The `/skills` listing is what Claude consults when deciding whether to invoke a skill.

- Anything past character 250 in your description **does not participate in routing**.
- Front-load triggers and core context within those 250.

The same issue clarifies that `SLASH_COMMAND_TOOL_CHAR_BUDGET` increases the overall metadata budget across skills but does not remove the per-description 250-char cap.

### Anthropic - frontmatter validation hard cap (failure threshold)

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

> "`description`: Must be non-empty. Maximum 1024 characters. Cannot contain XML tags."

Descriptions longer than 1024 characters fail at load time.

The local budget uses 250 characters because routing stops there.

### Anthropic - skill-creator authoring guidance

*skill-creator SKILL.md* - https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md

Two concrete patterns for the description:
- "Include both what the skill does AND specific contexts for when to use it. All 'when to use' info goes here, not in the body."

- "Make the skill descriptions a little bit 'pushy'." Skills tend to **under-trigger**; explicit trigger contexts help.

Per Anthropic's API docs the metadata layer (name + description) is "always in context":

- Approximately 100 tokens / ~100 words per skill at session start.
- At 128 skills, that estimate would be about 12,800 tokens before any conversation begins.

### Why 250, not 1024

- A description can pass the 1024-character validation limit even though the router reads only its first 250 characters.

- Text beyond 250 characters adds to the metadata loaded every session without helping Claude discover the skill.
- Keep the whole description within the 250 characters the router reads.

### No published empirical ablation

*Berkeley Function Calling Leaderboard (BFCL) v4* - https://gorilla.cs.berkeley.edu/leaderboard.html

BFCL v4 measures function-calling accuracy broadly, but no public study isolates *description length* as an independent variable affecting routing.

- Search results across BFCL, ToolBench, and academic repositories surfaced no description-length ablation.
- The 250 budget therefore anchors on Anthropic's product cap, not an evaluation result.

---

## Skill name length

**Budget: 64 characters per skill name**

### Anthropic - frontmatter validation hard cap

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

> "`name`: Maximum 64 characters. Must contain only lowercase letters, numbers, and hyphens. Cannot contain XML tags. Cannot contain reserved words: 'anthropic', 'claude'."

This budget checks length only. A stricter frontmatter check could cover the character set, reserved words and XML if needed.

### Skill name resolution

Claude Code uses the directory name when the optional `name` field is absent from frontmatter.

- The 64-char cap applies to whichever resolves: explicit field if present, else `basename` of the skill directory.
- The audit script measures the directory name because that's what Claude Code displays in `/skills` and what users invoke via `/<skill-name>`.

