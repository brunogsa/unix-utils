# Harness reading list

Use these sources to compare agent workflows or choose how to explain a technical task. The December 2026 diary and the original Phase 8 checklist remain in Git at `bdce47ebea35fbb44f60444cb37156fa26c7e2a0`.

## Agent workflows

- [Cursor's pstack](https://github.com/cursor/plugins/tree/main/pstack) covers design principles, playbooks and parallel reviews.

- [Matt Pocock's skills](https://github.com/mattpocock/skills) include interviews, domain modeling, research and tickets.

- [HumanLayer's skills](https://github.com/humanlayer/skills) and [context engineering guide](https://github.com/humanlayer/advanced-context-engineering-for-coding-agents) cover research, planning and context management.

- [gstack](https://github.com/garrytan/gstack) covers product, design and engineering reviews.

- [Superpowers](https://github.com/obra/superpowers) shows how to isolate work with Git worktrees.

- [Claude Code Hooks](https://github.com/karanb192/claude-code-hooks) and [cc-safe-setup](https://github.com/yurukusa/cc-safe-setup) illustrate safeguards for local commands.

- [Spec Kit](https://github.com/github/spec-kit) shows how projects organize work around specifications.

- [Frontend Slides](https://github.com/zarazhangrui/frontend-slides) covers presentation design.

- [Vercel's skills CLI](https://github.com/vercel-labs/skills) manages skill installations.

## Technical writing

The December review compared [pstack's writing guidance](https://github.com/cursor/plugins/blob/559923e0c8236ab1ca43d0ccf56a634248053548/pstack/skills/technical-writing/SKILL.md#L1-L59) with the original sources below. It did not measure how these practices affect agent performance.

### Choose the document

Use the [Diátaxis compass](https://diataxis.fr/compass/) to identify what the reader needs. The [framework](https://diataxis.fr/) and [application guide](https://diataxis.fr/how-to-use-diataxis/) also apply to individual sections.

- [Tutorials](https://diataxis.fr/tutorials/) guide someone through a first attempt.

- [How-to guides](https://diataxis.fr/how-to-guides/) help someone finish a task.

- [Reference](https://diataxis.fr/reference/) gives readers facts they can look up.

- [Explanation](https://diataxis.fr/explanation/) gives readers the reasons behind a decision.

### Make instructions easy to follow

- Google's [style guide](https://developers.google.com/style) covers [procedures](https://developers.google.com/style/procedures), [notices](https://developers.google.com/style/notices) and [headings](https://developers.google.com/style/headings).

- For readers working across languages, see [Google's translation guidance](https://developers.google.com/style/translation) and the [Global English Style Guide excerpt](https://www.sas.com/content/dam/sasdam/documents/20260302/the-global-english-style-guide-excerpt.pdf). The review covered only the excerpt's introduction.

- Compare [Microsoft's guidance on voice](https://learn.microsoft.com/en-us/style-guide/brand-voice-above-all-simple-human) with [Rio Grande do Sul's plain language and accessibility guidance](https://matriz.rs.gov.br/linguagem-simples-e-acessibilidade) for Brazilian Portuguese.

- [ASD-STE100](https://www.asd-ste100.org/about_STE.html) defines a controlled form of technical English. Its rules for [procedures](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf#page=87) and [sentence length](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf#page=110) apply to that form of English.

### Compare the original harness

The review used the following files at local commit `c2b2278de1df9efca9273c2c3a70de41bc7a0f20`. If GitHub lacks that commit, use `git show c2b2278de1df:configs/agents-cli/AGENTS.md` with the corresponding path.

- [Clear writing in AGENTS.md](https://github.com/brunogsa/unix-utils/blob/c2b2278de1df9efca9273c2c3a70de41bc7a0f20/configs/agents-cli/AGENTS.md#L52-L73)

- [Six engineering document types in design-docs](https://github.com/brunogsa/unix-utils/blob/c2b2278de1df9efca9273c2c3a70de41bc7a0f20/configs/agents-cli/skills/design-docs/SKILL.md#L120-L178)

- [Document quality rules in doc-standards](https://github.com/brunogsa/unix-utils/blob/c2b2278de1df9efca9273c2c3a70de41bc7a0f20/configs/agents-cli/skills/doc-standards/SKILL.md#L49-L82)
