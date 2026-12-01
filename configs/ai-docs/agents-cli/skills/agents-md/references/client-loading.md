# Client loading

Check the documentation for the installed client and inspect the actual repository layout. Loader behavior depends on the client, version, settings, and working directory.

## Codex CLI

- Inspect global instructions and the path from the project root to the working directory. At each directory, Codex looks for an override, the standard file, then any configured fallback filenames.

- For a package outside the starting directory's instruction chain, check its local instructions explicitly. Probe from both the root and the package before relying on implicit loading.

[OpenAI's Codex prompting guide](https://developers.openai.com/cookbook/examples/gpt-5/codex_prompting_guide)

## Claude Code

- Check which project instruction files the client is configured to read. Releases with direct `AGENTS.md` support can prefer `CLAUDE.md` or `CLAUDE.local.md` in the default configuration.

- Where direct loading is unavailable, use the documented `@AGENTS.md` import from `CLAUDE.md` or retain an existing working symlink.

- Verify nested rules separately because Claude-specific rules and direct `AGENTS.md` loading have different triggers.

[Anthropic's instruction-loading guide](https://code.claude.com/docs/en/memory#agentsmd)

## Verification

- Check the effective instruction file from each relevant starting directory. Use the client's instruction diagnostics if available, or a fresh read-only session with a distinctive, harmless instruction.

- Check that symlinks resolve inside the checkout and that a shared instruction loads once. Verify path-scoped rules with an operation that accesses a matching file.

- Report untested clients, settings, versions, or starting directories explicitly.
