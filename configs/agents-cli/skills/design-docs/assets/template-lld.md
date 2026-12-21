<!--
Read these LLD authoring notes, then delete this comment block before publishing.

Purpose of an LLD:
- Write one LLD per component or integration.
- Give another engineer enough detail to implement it without guessing.
- Focus on the TO-BE. Describe the AS-IS only for the part that changes.

How an LLD complements one or more HLDs
- Link to the relevant HLDs without repeating them.
- HLDs explain what stakeholders and engineers agreed to build for the epic and why. They cover scope, architecture ADRs and alternatives.
- The LLD tells implementers, reviewers and testers how to build one component. Detail the code design, data model, contracts, mappings, error handling, concurrency and observability.
- If a detail changes the choice of approach, put it in an HLD. If it changes only the code, put it here.

- Link to the HLDs' architecture ADRs. Include only local, tactical Design Records (DRs) here.

Keep it simple:
- Delete any section that does not apply (e.g. mockups for a backend-only change, AS-IS for greenfield).
- A section is worth keeping only if it removes ambiguity for the implementer.
- Keep the knowns-first section order of premises, decisions, risks, open questions and detailed design. Refer only to earlier sections.
- The design-docs skill allows references to the appendix from any section.
-->

# LLD - TODO (título - componente / integração)

Owner: TODO
Status: TODO
Documentos relacionados: TODO (1+ HLDs e, às vezes, outros LLDs - links)

## 1. Contexto

### 1.1. Propósito de um LLD

TODO

### 1.2. Escopo deste LLD

TODO - Em um parágrafo, resuma o que o componente faz e quais restrições deve respeitar, sem repetir os documentos relacionados.
Indique o que este LLD detalha ou define e o que fica fora do escopo.

## 2. Requisitos / Critérios de Aceite (testáveis)

### 2.1. Funcionais

TODO - Descreva os requisitos funcionais em alto nível. Resuma os critérios de aceite concretos e testáveis e inclua um link para o spec.

### 2.2. Não-Funcionais (técnicos)

TODO - Liste metas e restrições de latência, throughput e disponibilidade, entre outras. Detalhe como atendê-las nas seções de erros, observabilidade e configuração, adiante.

## 3. AS-IS - apenas o que muda

### 3.1. Implementação e comportamento atuais relevantes

TODO

### 3.2. Contratos atuais a alterar (endpoints / eventos / schema de dados)

TODO

## 4. TO-BE - Design detalhado

### 4.1. Premissas

> Tratadas como verdade pelo design; se alguma cair, o LLD precisa ser revisitado.

#### PR-01 - <resumo escaneável da premissa>

TODO

### 4.2. Decisões de design (DRs)

TODO - Registre as decisões táticas locais e inclua links para os ADRs de arquitetura do HLD.

#### D-01 - <resumo escaneável da decisão>

TODO

#### D-02 - <resumo escaneável da decisão>

TODO

### 4.3. Riscos e pontos de atenção (de implementação)

#### R-01 - <resumo escaneável do risco>

TODO

### 4.4. Perguntas em aberto

> Registro único do doc - inclui perguntas sobre o AS-IS. Meta: chegar a "Nenhuma".
> Cada pergunta é uma sub-seção com título-resumo; ao fechar, vira premissa/decisão/risco ou é embutida na solução/mapeamento, e sai daqui.

#### OQ-01 - <resumo escaneável da pergunta>

TODO

### 4.5. Design de código (componentes, classes, responsabilidades, interfaces)

TODO - Inclua um diagrama Mermaid de componentes que mostre quem chama quem e o que cada componente faz. Uma tabela sozinha não basta.

### 4.6. Modelo de dados (DER, tabelas, chaves, índices, TTL, migrações)

TODO

### 4.7. Contratos de API / Eventos (request/response, status codes, auth, validação, exemplos)

TODO

### 4.8. Mapeamentos de/para (campo a campo)

TODO

### 4.9. Diagramas (design de código/componentes, fluxograma, sequência, máquina de estados - incl. caminhos de erro)

TODO

### 4.10. Erros, idempotência e concorrência (retry/backoff, DLQ, locks)

TODO

### 4.11. Observabilidade e sustentação (logs, métricas, alarmes)

TODO

### 4.12. Configuração e segurança (feature flags, segredos, authz, PII)

TODO

### 4.13. Estratégia de testes e UAT (alto nível, p/ alinhamento)

TODO - Descreva a estratégia de testes e UAT em alto nível. Resuma os testes e inclua um link para os títulos no plan.
Mostre os casos de borda e de falha em texto ou diagramas nas seções de diagramas e de erros.

### 4.14. Task breakdown (títulos), dependências e estratégia de launch

TODO - Liste os títulos das tarefas para estimar o esforço, planejar o trabalho em paralelo e identificar dependências entre times.
Descreva a estratégia de launch, incluindo FF, rollout incremental e a decisão sobre migração e backfill.
Deixe as tarefas por commit, os caminhos de arquivos e os passos de execução no plan.

## 5. Apêndice

### 5.1. Terminologia

TODO

### 5.2. Mockups (se houver UI)

TODO

### 5.3. FAQ

TODO
