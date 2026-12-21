# Decision quality - examples

These examples show how to title decisions, explain consequences in sub-bullets, justify reuse and keep language consistent under the create-pr writing-style.md rules.

## Decision titles - user-visible surprise, not internal mechanism

The weak title describes only how the code works.

```
**Eager fetch of SKUs in helper**
```

The stronger title tells readers what users will see.

```
**SKUs are loaded even when operator never opens the "Products" tab**
```

Explain how it works in sub-bullets.

## Decisions - spell out the consequence if reversed

If the title leaves the reason unclear, add a sub-bullet explaining what would get worse or break if you reversed the decision.

```
- **1 request to Integrator per tab** - simpler, scales, preserves pagination.
  - Calling errors_callback with >1 entity forces a SCAN in the DB (risk of Integrator degradation).
```

The sub-bullet shows the constraint that makes the choice more than a matter of style.

## Reuse rationale - ONE concrete future use, not a speculative list

These three possible uses leave reviewers guessing whether anyone needs them.

```
Future reuse: drill-down screens, store-readiness gate, debug tools
```

One concrete use gives the reviewer something to verify.

```
Future reuse: determine whether a Store is "data-clean" enough to open, in TICKET-XYZ
```

## Section names AND body prose in PT-BR

Translate section headings and recurring terms in the body.

- **Translate section names**, e.g. `Evidences` → `Evidências`, `References` → `Referências`, `Changes` → `Mudanças`.
- **Translate verbs and structural words in the body**, e.g. `Apply` → `Aplicar`, `Browse` → `Navegação`, `sibling` → `irmã`, `nested` → `aninhada`.
- **Keep engineering terms in English** (`passthrough`, `fan-out`, `trade-off`, `deploy`, `follow-up`, `default`, `cache`, `tab`).

Use the same language in the table of contents and the body so readers can find each section by name.
