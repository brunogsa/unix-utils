# Decision quality - examples

Examples for the create-pr writing-style.md rules covering decision titles, consequence sub-bullets, reuse rationale, and language consistency.

## Decision titles - user-visible surprise, not internal mechanism

Bad title (mechanism - describes how it works internally):

```
**Eager fetch of SKUs in helper**
```

Good title (user-visible behavior the reader needs to know):

```
**SKUs are loaded even when operator never opens the "Products" tab**
```

Explain the internal mechanism in sub-bullets.

## Decisions - spell out the consequence if reversed

When the rationale isn't self-evident from the title, add a sub-bullet describing what degrades or breaks if the decision is reversed:

```
- **1 request to Integrator per tab** - simpler, scales, preserves pagination.
  - Calling errors_callback with >1 entity forces a SCAN in the DB (risk of Integrator degradation).
```

The sub-bullet explains the constraint behind what may otherwise look like a style preference.

## Reuse rationale - ONE concrete future use, not a speculative list

Bad (three speculative uses look weaker than one):

```
Future reuse: drill-down screens, store-readiness gate, debug tools
```

Good (one concrete use the reviewer can verify):

```
Future reuse: determine whether a Store is "data-clean" enough to open, in TICKET-XYZ
```

## Section names AND body prose in PT-BR

Translate section headings and recurring terms in the body.

- **Section names**: `Evidences` → `Evidências`, `References` → `Referências`, `Changes` → `Mudanças`.
- **Body prose** (verbs and structural words): `Apply` → `Aplicar`, `Browse` → `Navegação`, `sibling` → `irmã`, `nested` → `aninhada`.
- **Keep English**: engineering jargon (`passthrough`, `fan-out`, `trade-off`, `deploy`, `follow-up`, `default`, `cache`, `tab`).

Use the same language in the table of contents and the body so readers can find each section by name.
