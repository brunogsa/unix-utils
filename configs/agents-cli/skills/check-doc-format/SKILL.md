---
name: check-doc-format
description: "Check document or comment formatting for specified files and return violations. Use for density, hard wrap, bullet gaps, bullet structure, comment formatting, or rule citations. Reads files without applying fixes."
---

# Check document formatting

Supply the rule and one or more files. Keep the caller's choice of what to compare and pass the rule options unchanged. Report a separate result for each rule.

Run the public command from the caller's working directory.

```sh
~/unix-utils/configs/agents-cli/scripts/check-doc-format.py <rule> [options] <files...>
```

| Rule | Result |
|---|---|
| `density` | Paragraphs and bullets exceeding the requested caps |
| `hard-wrap` | Prose lines split inside a sentence |
| `bullet-gap` | Missing blank lines between bullets |
| `bullet-structure` | Bullet nesting and structure violations |
| `comments` | Comment formatting violations for the file's language |
| `rule-citations` | Citations to check against the files that define the rules |

Return the diagnostics and exit status. Distinguish a failed check from a clean result. Provide any requested fix separately.

## Human-facing Markdown and JSON

For density checks and `markdown-standards-fixer`, pass only files you created or edited this session. Otherwise an old violation can look like a result of your changes.

Ask the user before dispatching the fixer.

- For new Markdown prose, run `hard-wrap <file>`. For existing files in the checkout, run `hard-wrap --changed-only <file>`. If you have the original text for comparison, run `hard-wrap --against <original.md> <revised.md>`.

- Check JSON you wrote with `python3 ~/unix-utils/configs/agents-cli/tools/doc-format/format-human-json.py --check <file>`. When comparing Markdown with an explicit baseline, add `--against <original.md>`.

- In JSON files and code blocks intended for readers, keep values up to 128 characters on one line. Use two-space indentation for longer values.

- Use JSON fences for long JSON Lines examples in Markdown and preserve record order. Actual JSON Lines files keep one record per line.

- Preserve generated data, configuration that software reads, lockfiles and evidence that must match byte for byte. Never automatically format temporary folders. Check source comments only in source files.
