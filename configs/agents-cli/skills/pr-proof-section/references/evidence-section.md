# Shared PR evidence

Use [proof standards](../../proof-standards/SKILL.md) to interpret scores. Classify tests against the PR merge base and full snapshot SHA.

- Compare relevant tests at both commits. Put unchanged behavior assertions, including moves and renames, in `Preexistentes`. Put new tests and materially changed cases in `Novos ou alterados`.
  - Report any coverage lost when tests were removed as a gap.

- Group tests by linked spec, then by behavior, with the main flow before failures. Copy titles verbatim and expand parameters when their titles are known.
  - Use commit permalinks with an unambiguous short SHA in comment URLs.

- A test title in source proves only that you inspected the code. Claim execution only if the result names that test or confirms the full suite ran without relevant skips.
  - Link the result and cite the execution SHA. A CI badge can confirm its own check. It cannot prove an individual test ran.
  - For colleagues' PRs, use source inspection and published results.

- Mark each item or group of items from the same commit with its execution SHA. Never infer it from the inspected head or update it just because someone pushed.
  - Report missing execution as a gap. Put unsupported manual claims with no traceable execution SHA in `Lacunas de verificação`.

- Keep dated, redacted manual evidence, its scenario anchors in authored bodies and the rules for stale evidence and RED/GREEN results.
  - Group manual runs by flow, riskiest first, then by execution order.

- In review comments, put run details, complete JSON payloads and results in separate fenced blocks. Leave incomplete JSON fragments in their original text.

- Indent complete JSON with one field per line. Preserve all tokens, surrounding transcript lines and their order. Link the original run.

- Name each relevant gap and its consequence. Distinguish absent tests, unverified execution, and missing real-system proof.

- Copy proof-review's actual, planned (when available), and required scores for each proof item, including successes. Keep the agreed proof targets when the risk changes.
  - Do not assign actual scores from badges, claims, plans, or counts. Link the reviewed evidence and its execution SHA.

### Publishing captures

Keep each selected manual run's redacted fenced output verbatim. Only omit content inside an oversized payload. Identify the exact omission and keep the request, response and status.

For other text artifacts, include complete redacted text up to 100 lines and 64 KB. Above either limit, include the cited rows and identify the local capture.

For images and videos, include the approved GitHub upload link and identify the local file. Only link to evidence reviewers can open. Redact paths before publication.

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

- Give each catalog target one line. Use `Nível <alcançado> (<evidência>) / Nível <exigido> (<verificação>)` even when the target is met.

- Use `Nível não aferido` in place of the achieved level when the receipts cannot establish it.

- Explain applicable levels in PT-BR using the [proof scale](../../proof-standards/SKILL.md).

- For a shortfall or no assigned level, put `**Falta para o nível exigido** <lacuna específica>` in its own paragraph directly below that category.

- Show only populated gap subsections, in before-merge then after-deploy order. Use `- Nenhum.` directly below the heading if both are empty.

- In before-merge gaps, name the claim, give its evidence levels, and say what observation closes the gap. Use prose for source and tooling issues with no agreed level.

- If a result falls short of the plan, explain why in the relevant verification gap, even when it meets the required level. Keep proof-review’s finding severity in the verdict.

- In after-deploy gaps, use `- <item> · <níveis> · Responsável: <pessoa ou função> · Quando: <momento>`. Omit `<níveis>` for an action with no proof target.

- In the manual block, mark each claim’s bullet with its commit. Nest each run in a collapsed `Scenario N - <fluxo>: <verificação>`. Include its anchor when the body links to it.
  - Put `Commit: \`<sha>\` · Nível N` on its own line before the evidence inside the block. Use the same stamp and level for checker output.

- Use the stored tier. In one short paragraph, explain likelihood, impact, recovery and how missing evidence affected the rating. If rating failed, state why you used High.

- Use the [risk-aware read list](#read-list) to recommend files. If there are none, write `- Nenhum.` and any required attention note.

- After `### Guia de review`, add the optional `### Dependências deste PR` block when the metrics review returns a dependency graph.

- Put that graph in a `mermaid` fence inside `<details><summary>Arquivos alterados e vizinhos diretos</summary>`.

- Omit that block on `no dependency edge` or if the tool refuses because no JS/TS file changed. For any other refusal, replace the fence with `- Grafo não gerado: <motivo>`.

## Read list

Use these rules to choose and order files in **Guia de review**.

The same block appears in authored bodies and review comments.

### Inputs

- Use the tier `SKILL.md` obtained from the risk-tier file through `rate-change-risk`.
  - A failed re-rating counts as High, as `rate-change-risk` says.

- Use the concern text and trimming rules from `rate-change-risk`.
  - Empty or whitespace-only text counts as no concern text.

### File cap by tier

The [risk tier](../../rate-change-risk/SKILL.md) caps code files at zero for Low, 2 for Medium and 4 for High. Test files fall outside this cap, as described below.

- Rank changed hunks by how directly they affect unresolved PR scenarios, then by consequence and likelihood. Break risk ties by matching the concern text, then by diff order.

- List files in the order of their highest-ranked hunk.

- Stop at the tier's file cap for code files. A Low PR lists no code file.

- On a Low PR show the empty marker only if there are no tests to recommend. Include any Human attention entry.

### Line cap

- Keep the listed hunks within 1024 changed lines in total, taking the riskiest hunks first.
  - The limit keeps the list short enough for a reviewer to cover in one sitting.

  - If a file's hunks exceed 1024 lines, list only its highest-ranked hunks within that limit.

- State in the block that the rest of a partly listed file is unread.

- Mark every Human attention entry omitted by the cap as unread. Keep these entries in the block. Mark all of them unread on a Low PR.
  - The entries come from the verdict file's "Human attention" section, defined in [quality-gate](../../quality-gate/SKILL.md).

### Test files

- List changed `*.spec.*` and `*.test.*` files ahead of every code file, ranked among themselves by the same hunk order.
  - The author reads the tests first to learn what the change must do, then checks the code against them.

- Exclude test files from the tier's file cap. Count their hunks toward the line cap.
  - The file cap limits how much code reviewers read after they check the tests.

- Count end-to-end and integration specs as test files. A file counts as one when its name matches the rule in `configs/agents-cli/scripts/quality_metrics/related_e2e_specs.py`, the same rule `get-excluded-specs-for-range.py` applies.
  - A workspace’s default test command often skips these specs. They may be the only tests that exercise a changed file.

### Concern text

- A changed file matches if its path or any changed line contains a word from the concern text. Ignore case.

- Put files that match the concern text ahead of equally risky files.

- If no changed file matches the concern text, keep the riskiest-first order and report the lack of matches in the block.

- For whitespace-only text, keep the riskiest-first order and say nothing about a match.

### Block shape

- Link each `{file}:{line}` to its exact commit. Follow the link with one PT-BR paragraph of up to four sentences.

- State the file's role in the flow, then explain what the PR changes there and how it affects the flow. Use declarative prose.
