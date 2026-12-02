---
name: check-doc-format
description: "Check document or comment formatting for specified files and return violations. Use for density, hard wrap, bullet gaps, bullet structure, comment formatting, or rule citations. Reads files without applying fixes."
---

# Check document formatting

Supply the rule and one or more files. Pass the caller's comparison scope and rule options through unchanged. For multiple rules, report each result.

Run the public harness command from the caller's working directory:

```sh
~/unix-utils/configs/ai-docs/agents-cli/scripts/check-doc-format <rule> [options] <files...>
```

| Rule | Result |
|---|---|
| `density` | Paragraphs and bullets exceeding the requested caps |
| `hard-wrap` | Prose lines split inside a sentence |
| `bullet-gap` | Missing blank lines between bullets |
| `bullet-structure` | Bullet nesting and structure violations |
| `comments` | Comment formatting violations for the file's language |
| `rule-citations` | Rule references that need their cited sources checked |

Return the underlying diagnostics and exit status. Distinguish a failed check from a clean result. Supply any requested repair to the caller as a separate action.
