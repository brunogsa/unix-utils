<!--

Remove HTML comments. Keep headings and PT-BR sentences verbatim, in order. Fill everything except script-generated {EST1} and {EST2}.

- {BLOB}: https://github.com/<owner>/<repo>/blob/<short_sha>.
- {PATH}, {FILE}, {LINE}: repo path, filename, line at head.
- {STACK_GOAL}, {STACK_GOAL_URL}, {BUSINESS_GOAL}, {GOAL_URL}: cite a ticket, project, PR body or title for each goal.
- {SOURCES_READ}: link every source read.
- {STACK_PR_NUMBER}, {STACK_PR_TITLE}: base first. {PARENT_BRIEF} summarizes the parent in 1-2 sentences.
- {DELIVERABLE}: technical deliverable.
- {RISK_LEVEL}: Baixo, Médio, Alto. {RISK_EVIDENCE}: one sentence (≤200 characters).
- {CHANGE_SUMMARY}: what changes. {CHANGE_FACT}: one count.
- {ENTRADA_SAIDA}: HTTP, DB, queue, topic, cache touched, or "nenhum".
- {TERM}, {CODE_NAME}, {DEFINITION}, {DETAIL}: PT-BR term, code name, meaning, detail.
- {ENTRYPOINT_SENTENCE}: entry points or none. {READ_FROM}: starting point.
- {FLAG_NAME}, {FLAG_ON}, {FLAG_OFF}: flag, enabled behavior, disabled behavior.
- {TESTS_RUN}, {TEST_SCOPE}, {NOT_RUN}: metrics run's tests, scope, skipped test types.
- {PATH_TITLE}: input → steps → output. {PATH_CONTRACT}: throws or returns errors.
- {FLOW_NUMBER}, {FLOW_TITLE}: number within path, purpose.
- {FLOW_TEST_COUNT}, {CATEGORY_COUNT}: count every it.each case.
- {SPEC_FILE}, {SPEC_PATH}, {DESCRIBE_PATH}: spec name, path, describe titles joined by " › ".
- {TEST_TITLE}: verbatim title.
- {EACH_REST}, {EACH_TOTAL}, {EACH_LINE}: unlisted, all cases, it.each line.
- {SHARED_STEPS}, {EARLIER_PATH}, {EARLIER_FLOW_NUMBER}: shared code, its testing flow.
- {FLOW_INPUT}, {FLOW_OUTPUT}: diagram input and output.
- Rename `functionNode` in node and edges.
- {FUNCTION}, {PARAMS}, {RETURN_TYPE}, {NODE_DOES}: code node. {EXTERNAL_SYSTEM}, {PROTOCOL}, {CALLS}: external system. {EDGE_LABEL}: payload in PT-BR.
- {METRIC}, {VALUE}, {LIMIT}, {UNTESTED_LINES}: over-limit metric, or untested lines.
- {TAC_TEXT}, {TAC_URL}: verbatim spec `#### UTAC-<n>` or plan `#### DTAC-<n>` criterion and commit permalink.
- {ASSERTS}: one PT-BR line explaining what the assertions check.
- {VERDICT}: sim or não. {JUDGMENT_NOTE}: one supporting PT-BR clause.
- {ASSERT_LINE}: supporting assertion's line.

-->

<!-- STACK BLOCK: Only with supplied stack.md (parent or child, any base). Choose the goal as below. -->

**Pilha de PRs.** {STACK_GOAL} ([fonte]({STACK_GOAL_URL}))

**Pilha de PRs (objetivo incerto).** {STACK_GOAL} ([fonte]({STACK_GOAL_URL})). A fonte só sugere esse objetivo, sem declará-lo.

**Pilha de PRs.** Objetivo da pilha não encontrado nas fontes lidas: {SOURCES_READ}.

1. #{STACK_PR_NUMBER} {STACK_PR_TITLE}
2. #{STACK_PR_NUMBER} {STACK_PR_TITLE} ◀ este PR
3. #{STACK_PR_NUMBER} {STACK_PR_TITLE}

<!-- Summarize the parent only if it clarifies this PR. -->

{PARENT_BRIEF}

<!-- END STACK BLOCK -->

## ⏱ Camada 1 · o essencial {EST1}

<!-- BUSINESS GOAL: Keep one line. First if explicit, second if implied, third if absent. Never invent. For stacks, describe this PR's contribution. -->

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

<!-- Separate bullets count files, lines, tests. -->

- {CHANGE_FACT}

- Entrada / Saída: {ENTRADA_SAIDA}.

**Glossário.** As abstrações do código que o resto do guia usa.

<!-- Terms and order: doc-sections-standards. Sub-bullet optional. -->

- *{TERM}* (`{CODE_NAME}`, [{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE})): {DEFINITION}

  - {DETAIL}

**Entrypoints.** {ENTRYPOINT_SENTENCE}

- {READ_FROM} ([{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE})).

<!-- READ LIST: Follow pr-proof-section. List tests, then code within the tier limit. READ_NOTE lists unread files or parts of files, or says no changed file matches the concern. -->

**Leitura recomendada.** {READ_NOTE}

- [{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE}): {READ_REASON}

<!-- END READ LIST -->

## ⏱ Camada 2 · fluxos: comportamento pelos testes, depois o diagrama {EST2}

<!-- FEATURE FLAGS BLOCK: One bullet per flag read by changed code. Omit if none. -->

Feature flags lidas:

- `{FLAG_NAME}` ([{FILE}:{LINE}]({BLOB}/{PATH}#L{LINE}))
  - Ligada: {FLAG_ON}

  - Desligada: {FLAG_OFF}

<!-- END FEATURE FLAGS BLOCK -->

<!-- TAC COVERAGE: Always include. Without a spec among intent sources, keep only "não encontrados". -->

**Cobertura dos critérios de aceite.** Leia estes testes antes do código: cada critério traz os testes que o cobrem, e o revisor confirma os três julgamentos pela linha citada.

**Critérios de aceite não encontrados** nas fontes lidas: {SOURCES_READ}.

<!-- UNCOVERED: List untested criteria first, one per bullet. Omit if none. -->

**UNCOVERED.** Critérios sem nenhum teste:

- {TAC_TEXT} ([fonte]({TAC_URL}))

<!-- END UNCOVERED -->

<!-- TAC: Follow spec order for covered criteria. List each covering test separately. -->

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

<!-- BACK-REFERENCE: Only if an earlier flow tested this code. Omit anchors. -->

{SHARED_STEPS} são os mesmos de {EARLIER_PATH} · Fluxo {EARLIER_FLOW_NUMBER}, então os testes de lá valem aqui também. Abaixo, só o que é próprio deste fluxo.

<!-- END BACK-REFERENCE -->

**Testes deste fluxo ({FLOW_TEST_COUNT}).**

<!-- CATEGORY: ✅ Happy, 🔶 Corner, ❌ Failure, 📝 Logs in order with counts. Skip empty categories. Keep the blank after <summary>. -->

<details><summary>✅ Happy ({CATEGORY_COUNT})</summary>

<!-- ≤4 PT-BR key points, before titles. -->

- {KEY_POINT}

<!-- SPEC: per spec file and describe path. -->

📄 [`{SPEC_FILE}`]({BLOB}/{SPEC_PATH}) › {DESCRIBE_PATH}

- `{TEST_TITLE}`

<!-- IT.EACH: For >3 cases, show ≤3 titles then "e mais". -->

- `{TEST_TITLE}`

- … e mais {EACH_REST} casos do mesmo `it.each` ({EACH_TOTAL} no total), [no spec]({BLOB}/{SPEC_PATH}#L{EACH_LINE})

</details>

<!-- END CATEGORY -->

<!-- DIAGRAM: Use mermaid-diagrams' split layout. Reserve ⚠️ for flagged nodes. -->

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
