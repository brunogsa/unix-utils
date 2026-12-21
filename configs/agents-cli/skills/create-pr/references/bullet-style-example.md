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

The bold prefixes `Lib test fix`, `Worktree support` and `Test DB migrations` let reviewers skip topics they don't need.

## Splitting a pasted callout

This warning tries to fit everything on one line.

```markdown
- **WARNING:** criar o secret X em QA, Stage e Prod, pois o Terraform não cria e sem ele o pod falha no boot ...
```

The original callout ran to 220 words on one line. Split long `**DECISION:**` and `**WARNING:**` callouts to meet the density cap.

Here the warning leads with the action and gives each reason its own line.

```markdown
- **WARNING: criar o secret X em QA, Stage e Prod**
  - O Terraform não cria o secret.
  - Sem ele, o pod falha no boot.
```

Split any pasted plan or spec line over the density cap into a lead line and sub-bullets.

- `check-density.py` limits bullets to 256 characters and 32 words, and prose to 512 characters and 64 words.

- Keep the wording and every fact intact. Change only the line breaks and bullet structure, with one thought per sub-bullet.

## Breaking an over-long paragraph

These 6 sentences cover one topic, but the lack of breaks makes them hard to read.

```markdown
ABC-574 lets PIC operators declare professor material in `materiais[]` entries. Only Oracle EBS documents a sync flow for it. SAP B1 and Raízes have none, so a `professores[]` payload reaches their mappers undefined. SGE differs: it documents a "no professor material" rule. Its mapper never reads `professores`. So SGE was already safe from that ambiguity.
```

Break after "…undefined." and after "…never reads `professores`." to get three paragraphs of 3, 2 and 1 sentences.
