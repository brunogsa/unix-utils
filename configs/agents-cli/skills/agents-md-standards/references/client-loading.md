# Client loading

Check the installed client’s documentation and the repository layout. Which instructions load depends on the client, version, settings and working directory.

## Codex CLI

- Inspect global instructions and the path from the project root to the working directory. At each directory, Codex looks for an override, the standard file, then any configured fallback filenames.

- If a package falls outside that path, check its local instructions explicitly. Test from both the root and the package before assuming the client loads them automatically.

[OpenAI's Codex prompting guide](https://developers.openai.com/cookbook/examples/gpt-5/codex_prompting_guide)

## Claude Code

- Check which project instruction files the client is configured to read. Releases with direct `AGENTS.md` support can prefer `CLAUDE.md` or `CLAUDE.local.md` in the default configuration.

- Where direct loading is unavailable, use the documented `@AGENTS.md` import from `CLAUDE.md` or retain an existing working symlink.

- Check nested rules separately. Claude Code loads Claude-specific rules and `AGENTS.md` under different conditions.

[Anthropic's instruction-loading guide](https://code.claude.com/docs/en/memory#agentsmd)

## Verification

- Check which instructions load from each relevant starting directory. Use the client’s diagnostics if available, or a fresh read-only session with a distinctive, harmless instruction.

- Check that symlinks resolve inside the checkout and that a shared instruction loads once. Verify path-scoped rules with an operation that accesses a matching file.

- Report untested clients, settings, versions, or starting directories explicitly.
