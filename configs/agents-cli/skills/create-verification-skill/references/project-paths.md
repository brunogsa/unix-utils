# Project skill locations

Use this fallback only when the project has no shared skill directory. Respect a project-specific layout and preserve existing links. A project may already have a verification recipe with a different name.

- [Codex](https://learn.chatgpt.com/docs/build-skills) looks under `.agents/skills/` in the repository.
- [Claude Code](https://code.claude.com/docs/en/skills) looks under `.claude/skills/`.

For one client, use its directory. For both, keep one source under `.claude/skills/verify-<app>/` and link `.agents/skills/verify-<app>` to it with a relative symlink if the repo permits links. Codex follows skill directory links.

Resolve both destinations before writing. If either would overwrite a different skill or leave the repository, report the conflict and stop. Verify that both clients' paths resolve to the same file before claiming shared installation. Inspect the actual file directly for a scratch trial.
