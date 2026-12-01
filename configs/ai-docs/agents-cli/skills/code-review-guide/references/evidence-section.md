# Shared PR evidence

Read [the proof catalog](../../evidence-standards/references/catalog.md).
Use the PR merge base and the full snapshot SHA to classify tests.

- Compare relevant tests at both commits. `Preexistentes` contains the same
  behavior assertions, including pure moves and renames. `Novos ou alterados`
  contains added tests and materially changed cases. Record coverage lost
  through removed tests under gaps.

- Group by linked spec, then order by behavior, main flow before failures.
  Copy titles verbatim and expand parameters when their titles are known.
  Use commit permalinks, with an unambiguous short SHA in comment URLs.

- A title read in source is step 2. Claim execution only when the result
  names that test or confirms the identified suite ran in full, with no
  relevant skips. Link the result and cite its execution SHA. A CI badge
  can substantiate its own check, but proves no individual test result by
  itself. Use static source and published results for colleague PRs.

- Stamp every item or a group of items at the same commit. Never infer an
  execution SHA from the inspected head or advance a stamp after a push.
  Record missing execution as a gap. An unsubstantiated manual claim is
  step 1 and uses `Commit: desconhecido` when no SHA can be traced.

- Preserve dated, redacted manual artifacts, their scenario anchors in
  authored bodies, and the existing staleness and RED/GREEN rules. Paste
  published artifacts verbatim. Organize manual runs by flow, riskiest
  first, and then in execution order.

- Name each relevant gap and its consequence. Distinguish absent tests,
  unverified execution, and missing real-system proof. Keep unresolved
  `NOT PROVEN` and `PENDING AFTER DEPLOY`, with owner and timing for the
  latter. Keep agreed proof requirements when the risk changes.

## Markdown contract

Use exactly the following order and labels. Use `- Nenhum.` for empty
categories. Stamp a test file group or its individual entries, using
`Commit: \`<40-character SHA>\``. Each entry carries `Nível N`.

```markdown
## Evidências

<details>
<summary>Testes automatizados</summary>

#### Preexistentes

##### [checkout.spec.ts](https://github.com/owner/repo/blob/abc1234/checkout.spec.ts)

Commit: `0123456789abcdef0123456789abcdef01234567`

- `rejects an expired quote` (Nível 2, encontrado no código)

#### Novos ou alterados

- Nenhum.

</details>

<details>
<summary>Evidências manuais</summary>

- Nenhum.

</details>

<details>
<summary>Cenários sem cobertura</summary>

- Falta verificar a recusa pelo provedor real.

</details>

### Nível de risco

**Categoria de entrega** Backend e integrações · Nível 2 de 6

<details>
<summary>Risco: Médio</summary>

Uma resposta fora do prazo pode atrasar a finalização da compra.
Reverter a versão restaura o fluxo anterior. Falta medir a resposta real.

</details>

<details>
<summary>Guia de review</summary>

- [checkout.ts:42](https://github.com/owner/repo/blob/abc1234/checkout.ts#L42)
  Confira quando a finalização é retomada após o prazo do provedor.

</details>
```

- Show one category line per applicable proof target from the catalog.
  Use `Nível <alcançado> de <exigido>` or `Sem prova de Nível <exigido>`.

- In the manual block each claim is a stamped bullet. Each captured run
  is a nested collapsed `Scenario N - <fluxo>: <verificação>` with its
  anchor when linked from the body. Put `Commit: \`<sha>\` · Nível N` on
  its own line inside the block before the artifact. Checker-output blocks
  use the same stamp and level.

- Use the stored tier and explain likelihood, impact, recovery and the
  missing evidence driving the rating in one short paragraph. State why
  High was used when the rating failed.

- Use the [risk-aware read list](read-list.md) for the final block.
  With zero files, write `- Nenhum.` and any required attention note.
