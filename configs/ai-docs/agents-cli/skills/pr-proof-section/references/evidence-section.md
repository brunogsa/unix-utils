# Shared PR evidence

Read [the proof catalog](../../proof-standards/SKILL.md).
Use the PR merge base and the full snapshot SHA to classify tests.

- Compare relevant tests at both commits. `Preexistentes` contains the same
  behavior assertions, including pure moves and renames. `Novos ou alterados`
  contains added tests and materially changed cases. Record coverage lost
  through removed tests under gaps.

- Group by linked spec, then order by behavior, main flow before failures.
  Copy titles verbatim and expand parameters when their titles are known.
  Use commit permalinks, with an unambiguous short SHA in comment URLs.

- A title read in source supports source inspection. Claim execution only when the result
  names that test or confirms the identified suite ran in full, with no
  relevant skips. Link the result and cite its execution SHA. A CI badge
  can substantiate its own check, but proves no individual test result by
  itself. Use static source and published results for colleague PRs.

- Stamp every item or a group of items at the same commit. Never infer an
  execution SHA from the inspected head or advance a stamp after a push.
  Record missing execution as a gap. Use `Nível real não aferido` for an
  unsupported claim and `Commit: desconhecido` when no execution SHA can be traced.

- Preserve dated, redacted manual artifacts, their scenario anchors in authored bodies, and the existing staleness and RED/GREEN rules. Organize manual runs by flow, riskiest first, and then in execution order.

- In review comments, give run metadata, complete JSON payloads and results their own fences. Leave incomplete JSON fragments in their original text.

- Indent complete JSON with one field per line. Preserve all tokens, surrounding transcript lines and their order. Link the original run.

- Name each relevant gap and its consequence. Distinguish absent tests, unverified execution, and missing real-system proof.

- Copy proof-review's actual, planned (when available), and required scores for each proof item, including successes. Keep the agreed proof targets when the risk changes. Do not assign actual scores from badges, claims, plans, or counts. Link the reviewed evidence and its execution SHA.

## Markdown contract

Use exactly the following order and labels. Use `- Nenhum.` for empty
categories. Stamp a test file group or its individual entries, using
`Commit: \`<40-character SHA>\`` or `Commit: desconhecido`. Each entry carries
`Nível real <N>/7` or `Nível real não aferido`.

```markdown
## Evidências

### Testes automatizados

<details>
<summary>Resultados por arquivo</summary>

#### Preexistentes

##### [checkout.spec.ts](https://github.com/owner/repo/blob/abc1234/checkout.spec.ts)

Commit: `0123456789abcdef0123456789abcdef01234567`

- `rejects an expired quote` (Nível real 2/7, encontrado no código)

#### Novos ou alterados

- Nenhum.

</details>

### Evidências manuais

- Nenhum.

### Lacunas de verificação

#### Antes do merge

- Recusa pelo provedor · Nível real 2/7 (inspeção de código) / Nível planejado 6/7 / Nível exigido 6/7 · Enviar a cotação vencida ao provedor em QA.

### Nível de risco

**Recusa pelo provedor** Nível real 2/7 (inspeção de código) / Nível planejado 6/7 / Nível exigido 6/7 (Backend e integrações)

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

- Give each proof item one line. Use `Nível real <N>/7 (<evidência>) / Nível planejado <M>/7 / Nível exigido <R>/7 (<categoria>)` even when the target is met. Omit the planned level when unavailable.

- Use `Nível real não aferido` in place of the achieved level when the receipts cannot establish it.

- Explain applicable levels in PT-BR using the [proof scale](../../proof-standards/SKILL.md).

- For a required shortfall or unassessed actual level, put `**Falta para o nível exigido** <lacuna específica>` directly below that item. Translate the proof-review `NOT PROVEN` finding and keep its severity. Explain a planned shortfall even when the required level is met. Keep `PENDING AFTER DEPLOY` as `Pendente após o deploy` with its owner and timing.

- Show only populated gap subsections, in before-merge then after-deploy order. Use `- Nenhum.` directly below the heading if both are empty.

- In before-merge gaps, name the claim, give its evidence levels, and say what observation closes the gap. Use prose for source and tooling issues with no agreed level.

- In after-deploy gaps, use `- <item> · <níveis> · Responsável: <pessoa ou função> · Quando: <momento>`. Omit `<níveis>` for an action with no proof target.

- In the manual block each claim is a stamped bullet. Each captured run
  is a nested collapsed `Scenario N - <fluxo>: <verificação>` with its
  anchor when linked from the body. Put `Commit: \`<sha>\` · Nível real <N>/7` on
  its own line inside the block before the artifact. Use `Commit: desconhecido`
  and `Nível real não aferido` when appropriate. Checker-output blocks
  use the same stamp and level.

- Use the stored tier and explain likelihood, impact, recovery and the
  missing evidence driving the rating in one short paragraph. State why
  High was used when the rating failed.

- Use the [risk-aware read list](read-list.md) for the read-list block.
  With zero files, write `- Nenhum.` and any required attention note.

- After `### Guia de review`, add the optional `### Dependências deste PR` block when the metrics leg returns a dependency graph.

- Put that graph in a `mermaid` fence inside `<details><summary>Arquivos alterados e vizinhos diretos</summary>`.

- Omit that block on `no dependency edge` or on a refusal for no changed JS/TS file. For any other refusal, write `- Grafo não gerado: <motivo>` in place of the fence.
