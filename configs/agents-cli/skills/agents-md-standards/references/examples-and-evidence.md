# What deserves space in repository instructions?

A useful entry changes what the reader does. Try removing it and asking which command, path or constraint a reader could now get wrong.

## Examples

- **Generated files.** [Ruff](https://github.com/astral-sh/ruff/blob/main/AGENTS.md) tells contributors to run `cargo dev generate-all` after changes to CLI arguments or lint rules. The command is easy to find. Knowing which edits require it is harder.

- **Monorepos.** [Vercel's AI SDK](https://github.com/vercel/ai/blob/main/AGENTS.md) specifies the workspace root for `pnpm type-check`. The directory tells readers which packages the check covers.

- **Infrastructure and dotfiles.** Name the platform, source file and safe local check. In unix-utils, edit tracked configurations. Running the installer changes workstation symlinks.

## Guidance from OpenAI and Anthropic

[OpenAI's engineering team](https://openai.com/index/harness-engineering/) used a short `AGENTS.md` to point into a larger documentation tree. That approach helps when readers need to choose among several guides.

[Anthropic](https://code.claude.com/docs/en/memory) recommends keeping everyday commands and conventions in view, grouping related rules under headings and checking for conflicts. Its target of fewer than 200 lines per `CLAUDE.md` is guidance.

The [AGENTS.md project](https://agents.md/) shows common layouts. Each client decides which files to load.

## What the studies measured

[Gloaguen et al.](https://arxiv.org/abs/2602.11988) found no consistent improvement in task success. Average inference costs rose by more than 20%. General repository overviews did not help in their evaluation.

[Lulla et al.](https://arxiv.org/abs/2601.20404) studied 124 pull requests across 10 repositories. They observed lower median runtime and fewer output tokens with similar task completion behavior.

Neither study establishes a universal length limit. Test a proposed entry on a real task. Can the reader now choose the right command or find the right guide without loading unrelated material?
