# Shared PR evidence

Use [proof standards](../../proof-standards/SKILL.md) to interpret scores. Compare tests at the PR merge base and full snapshot SHA.

- Classify unchanged assertions (including moves and renames) as `Preexistentes`, new or materially changed cases as `Novos ou alterados`. Report lost coverage from removals.

- Group by linked spec then behavior, main flow first. Quote titles verbatim, expanding known parameter titles. Use commit permalinks with unambiguous short SHAs in comment URLs.

- Source titles prove inspection only. Require named results or full-suite confirmation without relevant skips to claim execution. Badges prove only their own checks. For colleagues' PRs use source and published results.

- Link results. Stamp each item or same-commit group with its execution SHA. Never infer it from head or update it on push.

- Record missing execution and manual claims without traceable SHAs in `Lacunas de verificação`. Explain each gap's impact, distinguishing missing tests, execution and real-system proof.

- Copy proof-review's actual, planned (if available) and required scores even for successes. Preserve agreed targets across risk changes.
  - Link reviewed evidence and execution SHA. Never score from badges, claims, plans or counts.

### Publishing captures

Keep dated redacted evidence, authored scenario anchors and stale evidence and RED/GREEN rules. Order manual flows by risk, then runs chronologically.

- Preserve redacted fenced output verbatim. Identify exact omissions inside oversized payloads only. Keep request, response and status.

- In review comments fence run details, complete JSON and results separately. Leave incomplete JSON in its original text.
  - Indent complete JSON one field per line, preserving tokens, transcript lines and order. Link the original run.

- Publish complete redacted text for other artifacts through 100 lines and 64 KB. Above either limit, include cited rows and identify the local capture.

- Identify local images and videos with approved GitHub upload links. Redact paths before publication. Link only to evidence reviewers can open.

## Markdown contract

Use the exact order and labels below. Write `- Nenhum.` for empty categories. Mark each test file group or its entries with `Commit: \`<40-character SHA>\``. Each entry carries `Nível N`.

```markdown
## Evidências

### Testes automatizados

<details>
<summary>Resultados por arquivo</summary>

#### Preexistentes

##### [checkout.spec.ts](https://github.com/owner/repo/blob/abc1234/checkout.spec.ts)

Commit: `0123456789abcdef0123456789abcdef01234567`

- `rejects an expired quote` (Nível 2, encontrado no código)

#### Novos ou alterados

- Nenhum.

</details>

### Evidências manuais

- Nenhum.

### Lacunas de verificação

#### Antes do merge

- Recusa pelo provedor · Nível 2 (inspeção de código) / Nível 6 (execução em QA) · Enviar a cotação vencida ao provedor em QA.

### Nível de risco

**Categoria de entrega** Backend e integrações · Nível 2 (inspeção de código) / Nível 6 (execução com o provedor real)

**Falta para o nível exigido** Falta executar o fluxo com o provedor real.

<details>
<summary>Risco: Médio</summary>

Uma resposta fora do prazo pode atrasar a finalização da compra. Reverter a versão restaura o fluxo anterior. Falta medir a resposta real.

</details>

### Guia de review

<details>
<summary>Arquivos recomendados</summary>

- [checkout.ts:42](https://github.com/owner/repo/blob/abc1234/checkout.ts#L42) Este arquivo coordena a finalização da compra após consultar o provedor. O PR retoma a finalização quando a primeira consulta excede o prazo e a tentativa seguinte recebe uma resposta.

</details>
```

- Explain [proof levels](../../proof-standards/SKILL.md) in PT-BR. Give each catalog target one line even on success.
  - Use `Nível <alcançado> (<evidência>) / Nível <exigido> (<verificação>)` or substitute `Nível não aferido` for unsupported achievements.

- For unmet or unassigned levels add a separate paragraph immediately below the category, `**Falta para o nível exigido** <lacuna específica>`.

- Show populated gaps only, before merge then after deploy. If empty put `- Nenhum.` directly under the heading.

- Before merge state the claim, levels and observation needed to close it. Describe source/tooling issues without agreed levels in prose.
  - Explain why results missed the plan in that gap even when requirements pass. Keep proof-review severity in the verdict.

- After deployment use `- <item> · <níveis> · Responsável: <pessoa ou função> · Quando: <momento>`. Omit `<níveis>` without a proof target.

- Stamp manual claim bullets with commits. Collapse each run under `Scenario N - <fluxo>: <verificação>` with its anchor when the body links to it.
  - Inside, precede evidence with a separate `Commit: \`<sha>\` · Nível N` line. Match checker stamps and levels.

- Explain stored risk tier, likelihood, impact, recovery and missing evidence's influence in one short paragraph. Explain High on rating failure.

- Use the [read list](#read-list). Without files write `- Nenhum.` and required attention notes.

- After `### Guia de review` put the metrics review's dependency graph under `### Dependências deste PR` in a `mermaid` fence inside `<details><summary>Arquivos alterados e vizinhos diretos</summary>`.
  - Omit this section for `no dependency edge` or refusal because no JS/TS changed. Otherwise replace refused graphs with `- Grafo não gerado: <motivo>`.

## Read list

Use this **Guia de review** block in bodies and comments.

### Inputs

- Use the tier `SKILL.md` obtained from the [risk tier](../../rate-change-risk/SKILL.md) file through `rate-change-risk`. Apply its concern trimming rules. Failed re-rating means High.

### File cap by tier

- Cap code files at Low 0, Medium 2, High 4.

- Rank changed hunks by direct effect on unresolved PR scenarios, then consequence and likelihood. Break ties by matching files first, then diff order. Rank files by best hunk.

### Concern text

- Match any concern word against paths or changed lines case-insensitively. If none match, report that in the block without reordering.
  - Skip blank concerns silently without reordering.

### Test files

- List changed `*.spec.*` and `*.test.*` first, using the same ranking within tests.
  - Include integration and end-to-end specs matching `configs/agents-cli/scripts/quality_metrics/related_e2e_specs.py`, as in `get-excluded-specs-for-range.py`. Tests bypass only the file cap.

### Line cap

- Take only the highest-ranked hunks within 1024 changed lines overall. Mark the rest of partly listed files unread in the block.

- Retain [Human attention](../../quality-gate/SKILL.md) verdict entries, marking capped entries unread and all unread at Low. At Low use the empty marker only without recommended tests.

### Block shape

- Link each `{file}:{line}` to its exact commit. Follow with one declarative PT-BR paragraph of up to four sentences explaining the file's role, change and effect on the flow.
