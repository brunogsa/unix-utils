<!--

Remove HTML comments. Keep headings and PT-BR sentences verbatim, in order. Fill all slots but script-stamped {EST1}, {EST2}.

- {BLOB}: https://github.com/<owner>/<repo>/blob/<short_sha>.
- {PATH}, {FILE}, {LINE}: repo path, basename, head line.
- {STACK_GOAL}, {STACK_GOAL_URL}, {BUSINESS_GOAL}, {GOAL_URL}: stack goal, business outcome, each sourced: ticket, project, PR body or title.
- {SOURCES_READ}: every source read, linked.
- {STACK_PR_NUMBER}, {STACK_PR_TITLE}: stacked PR, base first; {PARENT_BRIEF}: parent in 1-2 sentences.
- {DELIVERABLE}: technical deliverable.
- {RISK_LEVEL}: Baixo, Médio, Alto; {RISK_EVIDENCE}: one sentence, ≤200 chars.
- {CHANGE_SUMMARY}: what changes; {CHANGE_FACT}: a counted fact.
- {ENTRADA_SAIDA}: HTTP, DB, queue, topic, cache touched, or "nenhum".
- {TERM}, {CODE_NAME}, {DEFINITION}, {DETAIL}: PT-BR term, code name, meaning, detail.
- {ENTRYPOINT_SENTENCE}: entry points or none; {READ_FROM}: start.
- {FLAG_NAME}, {FLAG_ON}, {FLAG_OFF}: flag, behavior on, off.
- {TESTS_RUN}, {TEST_SCOPE}, {NOT_RUN}: metrics run's tests, scope, unrun kinds.
- {PATH_TITLE}: input → steps → output; {PATH_CONTRACT}: throws or returns errors.
- {FLOW_NUMBER}, {FLOW_TITLE}: number within path, purpose.
- {FLOW_TEST_COUNT}, {CATEGORY_COUNT}: cases, it.each expanded.
- {SPEC_FILE}, {SPEC_PATH}, {DESCRIBE_PATH}: spec name, path, describe titles joined by " › ".
- {TEST_TITLE}: verbatim title.
- {EACH_REST}, {EACH_TOTAL}, {EACH_LINE}: unlisted, all cases, it.each line.
- {SHARED_STEPS}, {EARLIER_PATH}, {EARLIER_FLOW_NUMBER}: shared code, its testing flow.
- {FLOW_INPUT}, {FLOW_OUTPUT}: diagram in, out.
- Rename `functionNode` in node and edges.
- {FUNCTION}, {PARAMS}, {RETURN_TYPE}, {NODE_DOES}: code node label; {EXTERNAL_SYSTEM}, {PROTOCOL}, {CALLS}: an outside system; {EDGE_LABEL}: edge payload, PT-BR.
- {METRIC}, {VALUE}, {LIMIT}, {UNTESTED_LINES}: over-limit metric, or untested lines.
- {TAC_TEXT}, {TAC_URL}: testable criterion verbatim from a spec `#### UTAC-<n>` or plan `#### DTAC-<n>` entry; pinned link.
- {ASSERTS}: PT-BR line on what its assertions check.
- {VERDICT}: sim or não; {JUDGMENT_NOTE}: PT-BR clause backing it.
- {ASSERT_LINE}: the proving assertion's line.

-->

<!-- STACK BLOCK: only for a supplied stack.md (parent or child, any base); goal line picked as below. -->

**Pilha de PRs.** {STACK_GOAL} ([fonte]({STACK_GOAL_URL}))

**Pilha de PRs (objetivo incerto).** {STACK_GOAL} ([fonte]({STACK_GOAL_URL})). A fonte só sugere esse objetivo, sem declará-lo.

**Pilha de PRs.** Objetivo da pilha não encontrado nas fontes lidas: {SOURCES_READ}.

1. #{STACK_PR_NUMBER} {STACK_PR_TITLE}
2. #{STACK_PR_NUMBER} {STACK_PR_TITLE} ◀ este PR
3. #{STACK_PR_NUMBER} {STACK_PR_TITLE}

<!-- Parent brief: only if it situates this PR. -->

{PARENT_BRIEF}

<!-- END STACK BLOCK -->

## ⏱ Camada 1 · o essencial {EST1}

<!-- BUSINESS GOAL: always; keep one line - 1st if a source states it, 2nd if it hints, 3rd if none. Never invent. Stacked: this PR's share. -->

**Objetivo de negócio.** {BUSINESS_GOAL} ([fonte]({GOAL_URL}))

**Objetivo de negócio (incerto).** {BUSINESS_GOAL} ([fonte]({GOAL_URL})). A fonte só sugere esse objetivo, sem declará-lo.

**Objetivo de negócio.** Não encontrado nas fontes lidas: {SOURCES_READ}.

<!-- END BUSINESS GOAL -->

**Entregável.** {DELIVERABLE}

**Risco de mudança: {RISK_LEVEL}.**

<!-- ≤4 bullets, in order: new code's callers, changed existing functions, their callers, other existing-file changes. -->

- {RISK_EVIDENCE}
  - [{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE})

**O que muda.** {CHANGE_SUMMARY} Os termos em itálico estão definidos no Glossário logo abaixo.

<!-- One bullet per counted fact: files, lines, tests. -->

- {CHANGE_FACT}

- Entrada / Saída: {ENTRADA_SAIDA}.

**Glossário.** As abstrações do código que o resto do guia usa.

<!-- Terms and order: doc-sections-standards. Sub-bullet optional. -->

- *{TERM}* (`{CODE_NAME}`, [{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE})): {DEFINITION}

  - {DETAIL}

**Entrypoints.** {ENTRYPOINT_SENTENCE}

- {READ_FROM} ([{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE})).

<!-- READ LIST: pr-proof-section's read list: tests, then code under the tier cap. READ_NOTE: unread remainder, or no changed file matched the concern. -->

**Leitura recomendada.** {READ_NOTE}

- [{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE}): {READ_REASON}

<!-- END READ LIST -->

## ⏱ Camada 2 · fluxos: comportamento pelos testes, depois o diagrama {EST2}

<!-- FEATURE FLAGS BLOCK: only if changed code reads a flag; a bullet each. -->

Feature flags lidas:

- `{FLAG_NAME}` ([{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE}))
  - Ligada: {FLAG_ON}

  - Desligada: {FLAG_OFF}

<!-- END FEATURE FLAGS BLOCK -->

<!-- TAC COVERAGE: always; with no spec among intent sources, only the "não encontrados" line. -->

**Cobertura dos critérios de aceite.** Leia estes testes antes do código: cada critério traz os testes que o cobrem, e o revisor confirma os três julgamentos pela linha citada.

**Critérios de aceite não encontrados** nas fontes lidas: {SOURCES_READ}.

<!-- UNCOVERED: a bullet per untested criterion, above covered ones; omit if none. -->

**UNCOVERED.** Critérios sem nenhum teste:

- {TAC_TEXT} ([fonte]({TAC_URL}))

<!-- END UNCOVERED -->

<!-- TAC: per covered criterion, spec order; a test bullet per covering test. -->

- **Critério:** {TAC_TEXT} ([fonte]({TAC_URL}))
  - [{FILE}:{LINE}]({BLOB}/{SPEC_PATH}#L{LINE}) `{TEST_TITLE}`: {ASSERTS}
    - Título claro: {VERDICT}, {JUDGMENT_NOTE}

    - Título explica o comportamento: {VERDICT}, {JUDGMENT_NOTE}

    - Corpo afirma o comportamento: {VERDICT} ([{FILE}:{ASSERT_LINE}]({BLOB}/{SPEC_PATH}#L{ASSERT_LINE}))

<!-- END TAC -->

<!-- END TAC COVERAGE -->

Cada fluxo abaixo traz primeiro os seus testes, depois o seu diagrama. Cada teste aparece uma vez, no primeiro fluxo que o executa; um fluxo que reusa o mesmo código aponta para lá.

<!-- METRICS LEGEND: only if a node carries ⚠️. -->

Um ⚠️ numa caixa de diagrama marca uma métrica no limite ou acima dele, ou linhas que nenhum dos {TESTS_RUN} testes de {TEST_SCOPE} executa. {NOT_RUN}

<!-- END METRICS LEGEND -->

<!-- USE-CASE PATH: a ### section per path. -->

### {PATH_TITLE}

{PATH_CONTRACT}

<!-- FLOW: a #### section per flow in the path. -->

#### Fluxo {FLOW_NUMBER}: {FLOW_TITLE}

<!-- BACK-REFERENCE: only if an earlier flow tested this code; no anchor. -->

{SHARED_STEPS} são os mesmos de {EARLIER_PATH} · Fluxo {EARLIER_FLOW_NUMBER}, então os testes de lá valem aqui também. Abaixo, só o que é próprio deste fluxo.

<!-- END BACK-REFERENCE -->

**Testes deste fluxo ({FLOW_TEST_COUNT}).**

<!-- CATEGORY: ✅ Happy, 🔶 Corner, ❌ Failure, 📝 Logs, in order, with counts; omit empty ones. Keep the blank after <summary>. -->

<details><summary>✅ Happy ({CATEGORY_COUNT})</summary>

<!-- ≤4 PT-BR key points, before titles. -->

- {KEY_POINT}

<!-- SPEC: per spec file and describe path. -->

📄 [`{SPEC_FILE}`]({BLOB}/{SPEC_PATH}) › {DESCRIBE_PATH}

- `{TEST_TITLE}`

<!-- IT.EACH: past 3 cases, ≤3 sample titles, then "e mais". -->

- `{TEST_TITLE}`

- … e mais {EACH_REST} casos do mesmo `it.each` ({EACH_TOTAL} no total), [no spec]({BLOB}/{SPEC_PATH}#L{EACH_LINE})

</details>

<!-- END CATEGORY -->

<!-- DIAGRAM: split layout per mermaid-diagrams; ⚠️ only on flagged nodes. -->

```mermaid
flowchart TD
  input(("{FLOW_INPUT}")):::ioIn
  functionNode["{FUNCTION}<br/>({PARAMS}) → {RETURN_TYPE}<br/><br/>{NODE_DOES}<br/><br/>⚠️ {FUNCTION}: {METRIC} {VALUE}/{LIMIT}<br/>⚠️ {FUNCTION}: L{UNTESTED_LINES} sem teste"]
  ext{{"{EXTERNAL_SYSTEM} « {PROTOCOL} »<br/><br/>{CALLS}"}}
  out(("{FLOW_OUTPUT}")):::ioOut
  err(("Erro<br/>lançado")):::ioOut

  input -->|"1. {EDGE_LABEL}"| functionNode
  functionNode -->|"2. {EDGE_LABEL}"| ext
  functionNode -->|"3. {EDGE_LABEL}"| out
  functionNode -.->|"{EDGE_LABEL}"| err
  classDef ioIn fill:#000000,color:#ffffff,stroke:#000000
  classDef ioOut fill:#ffffff,color:#000000,stroke:#000000,stroke-width:2px
```

<!-- END FLOW -->

<!-- END USE-CASE PATH -->
