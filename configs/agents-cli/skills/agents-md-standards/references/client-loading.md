# Which instructions does the client load?

Check the installed version, settings and starting directory before relying on a file.

## Codex CLI

[Codex discovery rules](https://developers.openai.com/codex/guides/agents-md/) apply at session start.

- In the Codex home directory, the first nonempty file wins. Codex checks `AGENTS.override.md` before `AGENTS.md`.

- In the project, Codex walks from the root to the working directory. Each directory contributes at most one file. It checks the override, then `AGENTS.md`, then configured fallback names.

- Instructions closer to the working directory take precedence. The combined project files must fit `project_doc_max_bytes`, which defaults to 32 KiB.

Starting at the root can leave package instructions outside the search path. Check them explicitly before working in that package.

## Claude Code

[Claude Code's loading guide](https://code.claude.com/docs/en/memory#agentsmd) describes direct `AGENTS.md` support starting in v2.1.277.

By default, a project `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working directory or an ancestor takes precedence over direct `AGENTS.md` loading. Check the Project instructions setting for overrides.

When direct loading applies, opening a file in a subdirectory with the Read tool can load that directory's `AGENTS.md`. Check for local Claude files there too.

If the client needs both files or lacks direct support, `CLAUDE.md` can import `@AGENTS.md`. Keep a working symlink when it already supplies the shared instructions.

A Markdown link points readers to a document. An import adds the document's contents to the session, so splitting a long file into imports saves no context.

## Verify the result

- Start fresh sessions at the root and in the affected package. Check the client's diagnostics or ask it to identify a distinctive, harmless rule in each file.

- Confirm that symlinks resolve inside the checkout and each shared file loads once. Access a matching file to test rules that depend on the path.

- Report any clients, versions, settings or starting directories you could not test.
