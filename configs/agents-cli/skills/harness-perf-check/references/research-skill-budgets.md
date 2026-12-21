# Research - skill count, size, and metadata budgets

The project allows up to 128 skills. Each skill gets 500 non-blank lines, 2048 words, 250 characters for its description and 64 for its name.

[`research.md`](research.md) links to all three research files and summarizes the limits in a table.

## Skill size

**Budget: 500 non-blank lines per SKILL.md**

### Anthropic official - skill authoring best practices

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

Anthropic sets these requirements.
- Keep the SKILL.md body **under 500 lines** for best performance.
- Limit `description` to 1024 characters.
- Limit `name` to 64 characters.
- Reference files longer than 100 lines should include a table of contents.
- Keep reference links one level deep.

### Anthropic - skill-creator reference

https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md shows how to write skills and organize SKILL.md, scripts/ and references/ so readers can load details as needed.

---

## Skill count

**Budget: 128 first-party skills**

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

Anthropic describes how Claude selects a skill by its description.

The docs state twice that Claude "choose[s] the right Skill from potentially 100+ available Skills."

The docs give no warning about choosing among 100+ skills.

Loading a skill name and a description of at most 250 characters takes an estimated 30-50 tokens.

At that estimate, 128 skills use about 3,840 to 6,400 tokens, or 1.9% to 3.2% of a 200k context window.

Similar descriptions make it harder for Claude to select the right skill.

The maintainer raised the limit to 128 to allow separate review skills. Anthropic’s example informed that decision. The exact limit remains a project preference.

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

The changelog gives the limit directly.

> "Skill descriptions in the `/skills` listing are now capped at 250 characters to reduce context usage."

The `/skills` listing is what Claude consults when deciding whether to invoke a skill.

- Anything after character 250 **has no effect on which skill Claude selects**.
- Put triggers and essential context within the first 250 characters.

The same issue explains that `SLASH_COMMAND_TOOL_CHAR_BUDGET` raises the total space available for skill metadata. Each description still has a 250-character limit in the listing.

### Anthropic - frontmatter validation hard cap (failure threshold)

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

> "`description`: Must be non-empty. Maximum 1024 characters. Cannot contain XML tags."

Descriptions longer than 1024 characters fail at load time.

The local budget uses 250 characters because Claude selects skills using only that much text.

### Anthropic - skill-creator authoring guidance

*skill-creator SKILL.md* - https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md

Anthropic recommends two ways to write descriptions.
- "Include both what the skill does AND specific contexts for when to use it. All 'when to use' info goes here, not in the body."

- "Make the skill descriptions a little bit 'pushy'." Skills tend to **trigger too rarely**. Name the situations where they apply.

Anthropic’s API docs say the name and description are "always in context".

- Approximately 100 tokens / ~100 words per skill at session start.
- At 128 skills, that estimate would be about 12,800 tokens before any conversation begins.

### Why 250, not 1024

- A description can pass the 1024-character validation limit even though the router reads only its first 250 characters.

- Text beyond 250 characters adds to the metadata loaded every session without helping Claude discover the skill.
- Keep the whole description within the 250 characters the router reads.

### No published empirical ablation

*Berkeley Function Calling Leaderboard (BFCL) v4* - https://gorilla.cs.berkeley.edu/leaderboard.html

BFCL v4 measures how accurately models call functions. No public study isolates how *description length* alone affects tool selection.

- Searches of BFCL, ToolBench and academic repositories found no study that varied only description length.
- The 250-character budget therefore comes from Anthropic’s product limit.

---

## Skill name length

**Budget: 64 characters per skill name**

### Anthropic - frontmatter validation hard cap

*Skill authoring best practices* - https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

> "`name`: Maximum 64 characters. Must contain only lowercase letters, numbers, and hyphens. Cannot contain XML tags. Cannot contain reserved words: 'anthropic', 'claude'."

This budget checks length only. A stricter frontmatter check could cover the character set, reserved words and XML if needed.

### Skill name resolution

Claude Code uses the directory name when the optional `name` field is absent from frontmatter.

- The 64-character limit applies to the explicit field if present. Otherwise, it applies to the `basename` of the skill directory.
- The audit script measures the directory name because that's what Claude Code displays in `/skills` and what users invoke via `/<skill-name>`.

