---
name: check-doc-format
description: "Check document or comment formatting for specified files and return violations. Use for density, hard wrap, bullet gaps, bullet structure, comment formatting, or rule citations. Reads files without applying fixes."
---

# Check document formatting

Supply the rule and one or more files. Pass the caller's comparison scope and rule options through unchanged. For multiple rules, report each result.

Run the public harness command from the caller's working directory:

```sh
~/unix-utils/configs/ai-docs/agents-cli/scripts/check-doc-format.py <rule> [options] <files...>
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

## Human-facing Markdown and JSON

- Check new Markdown prose with `hard-wrap <file>`. For an existing checkout file use `hard-wrap --changed-only <file>`. For an edited body with an explicit baseline use `hard-wrap --against <original.md> <revised.md>`.

- Check authored JSON with `python3 ~/unix-utils/configs/ai-docs/agents-cli/tools/doc-format/format-human-json.py --check <file>`. For Markdown with an explicit baseline, add `--against <original.md>`.

- Use a compact value up to 128 characters in human-facing JSON files and fences. Use two-space indentation for longer values.

- Use JSON fences for long JSON Lines examples in Markdown and preserve record order. Actual JSON Lines files keep one record per line.

- Preserve generated data, machine-consumed configuration, lockfiles, and byte-exact evidence. Keep automatic formatting out of temporary folders and use the source-comment checker only on source files.
