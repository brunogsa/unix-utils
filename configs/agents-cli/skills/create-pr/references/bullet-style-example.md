# Bullet style (referenced by writing-style.md's bullet rules)

## Hard to scan

```markdown
- Fix lib test failures by changing build:deps from selective to full tsc -b
- Auto-create .env from .env.local.example for seamless git worktree support
  - New setup:env script in core/package.json
- Apply Prisma migrations to test DB (port 5433)
  - Fixes 40 pre-existing failures (test DB was never migrated)
```

## Better

```markdown
- **Lib test fix** -- `build:deps` → full `tsc -b`
- **Worktree support** -- `setup:env` auto-creates `.env` from example
- **Test DB migrations** -- new `dbtest:migrate` for port 5433
  - Fixes 40 pre-existing failures (test DB was never migrated)
```

The reviewer scans the bold prefixes (`Lib test fix` / `Worktree support` / `Test DB migrations`) and skips the body of any topic they don't need to dig into.

## Splitting a pasted callout

Bad:

```markdown
- **WARNING:** criar o secret X em QA, Stage e Prod, pois o Terraform não cria e sem ele o pod falha no boot ...
```

That is one 220-word line, far over the density cap. A long `**DECISION:**` or `**WARNING:**` callout never lands whole.

Good:

```markdown
- **WARNING: criar o secret X em QA, Stage e Prod**
  - O Terraform não cria o secret.
  - Sem ele, o pod falha no boot.
```

Split any pasted plan/spec line over the density cap the same way: a lead line plus sub-bullets.

- Cap per `check-density.py`: 256 chars / 32 words for a bullet, 512 / 64 for prose.

- Keep every fact, one thought per sub-bullet, no rewording - verbatim means the content, not the line shape.

## Breaking an over-long paragraph

Bad (6 sentences, one topic, no break -- still unreadable):

```markdown
ABC-574 lets PIC operators declare professor material in `materiais[]` entries. Only Oracle EBS documents a sync flow for it. SAP B1 and Raízes have none, so a `professores[]` payload reaches their mappers undefined. SGE differs: it documents a "no professor material" rule. Its mapper never reads `professores`. So SGE was already safe from that ambiguity.
```

Good: break it after "…undefined." and after "…never reads `professores`." - three paragraphs of 3, 2, and 1 sentences.
