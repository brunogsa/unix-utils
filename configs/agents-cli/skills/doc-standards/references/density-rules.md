# Density rules - caps & rewrite patterns

Keep each paragraph on one line in the source. If you insert line breaks, the checker cannot measure the whole paragraph.

Prose paragraphs get more room because they contain 1 to 4 sentences. Bullets contain 1 or 2.

- Prose lines stay **≤512 chars or ≤64 words**.
- Bullets and sub-bullets stay **≤256 chars or ≤32 words**.
- Split long paragraphs or use bullets and sub-bullets to meet the cap.
- Never drop information.

Verify the file's density with [check-doc-format](../../check-doc-format/SKILL.md).

## Why bullets, not just shorter prose

- Readers can miss individual steps when a long paragraph combines them.
- Bullets show which points belong together and which depend on others.

Prefer bullets. Use separate paragraphs only when readers need to follow a continuous argument. This is rare in PRs, specs and plans.

## What the script excludes (and why)

- **Fenced code blocks** (``` … ```) follow code length conventions. Mermaid blocks contain diagrams.
- **Blank lines** separate content.
- **Table rows** start with `|` and wrap when rendered, even when the raw Markdown spans a wide line.
- **HTML-tag-only lines** such as `<details>`, `</details>` and `<summary>…</summary>` provide structure.
- **Link-only lines** contain a single citation `[text](url)` with an optional list or quote marker.
- **Code-span-only lines** contain one literal identifier such as a test title in a single `` `...` `` span with an optional list marker. Splitting it would change the identifier.

Before counting characters and words, the script removes `(https://…)` URLs and remaining `[` and `]` brackets. It measures `[label](url)` as `label`, the text readers see.

## Rewrite patterns

### Dense paragraph → bullets + sub-bullets

The original paragraph contains 470 characters and 60 words. It meets the limits of 512 characters and 64 words, but readers have to search for each change.

```markdown
XYZ-841 (BFF) introduces a new procedure `getSchoolsAgreementsAndSkus` (sibling of `errorCallbacks.*`) that returns the active agreements per school (one per brand via `getMostRecentContractPerBrand`) and their SKUs, allowing the front-end to filter agreements and SKUs through `errorCallbacks.{list,summary}` in passthrough mode (still accepts CNPJ as a parameter for backward compatibility), and adds a guard preventing multi-entity passthrough on the same request.
```

Bullets separate the same changes so readers can scan them.

```markdown
- **XYZ-841 (BFF)** - new procedure + passthrough on the read endpoints.
  - **`contractValidation.getSchoolsAgreementsAndSkus`** (NEW, sibling of `errorCallbacks.*`).
    - Returns active agreements per school (one per brand via `getMostRecentContractPerBrand`) and their SKUs.
  - **`errorCallbacks.{list,summary}` passthrough mode** - accept `salesAgreementId[]` / `sku[]` directly, forward to Integrator.
    - Still accepts CNPJ for backwards compatibility.
  - **Guard** - rejects multi-entity passthrough on the same request (preserves Integrator index usage).
```

### Long bullet → bullet + sub-bullets

The original bullet contains 320 characters and 40 words.

```markdown
- **Eager fetch de SKUs no helper** - sempre busca SKUs para todo agreement sobrevivente, independente de qual aba o operador vai abrir, porque o resultado é cacheado no browser e reusado em todas as 3 abas; uma busca lazy "skip SKUs unless entity=product" forçaria re-derivação ao trocar de aba e derrotaria a arquitetura de cache.
```

Sub-bullets separate the reasons for the decision.

```markdown
- **Eager fetch de SKUs no helper** - sempre busca SKUs para todo agreement sobrevivente, independente de qual aba o operador vai abrir.
  - O resultado é cacheado no browser e reusado em todas as 3 abas.
  - Lazy fetch ("skip SKUs unless entity=product") forçaria re-derivação ao trocar de aba e derrotaria a arquitetura de cache.
```

## Exceptions (single connective sentence between bulleted blocks)

- A short sentence can connect two lists when a bullet would obscure the transition.
- Limit that sentence to 256 characters or 32 words so readers can scan it as quickly as the surrounding bullets.

- The script treats a sentence connecting two lists like any other paragraph. It flags the sentence only when it exceeds 512 characters or 64 words.

- Check the tighter limit of 256 characters or 32 words yourself.
- Split any line the script flags. This exception never excuses a flagged line.

The sentence between the lists explains how often each phase runs.

```markdown
- **Phase 1 (Apply)** - derive agreements + SKUs once, cache the envelope.
- **Phase 2 (Browse)** - read cache, flatten by entity, passthrough to Integrator.

Phase 1 runs once per Apply; Phase 2 runs on every tab/filter/page interaction.

- **Cache miss** - re-Apply invalidates the key and re-derives.
- **Failed brands** - non-blocking warning banner, partial render.
```
