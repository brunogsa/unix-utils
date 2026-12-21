---
name: set-issue-priority
description: >-
  Prioritize, triage, or (re)classify issues in Jira OR Linear against the Integrations team's
  objective rubric (Highest/High/Medium/Low/Lowest). Sets priority, posts a PT-BR rationale,
  and applies the triage label where available. Use for "prioriza", "triar", "refina esses débitos", "set the priority on these",
  "review the priorities of this project", or pasted Jira keys / Linear issue ids or URLs. Covers
  Tech Debt and also Support / Toil / Bug tickets.
compatibility: Needs the issue-tracker skill, plus the jira-cli skill for Jira or the Linear MCP plugin (mcp__plugin_linear_linear__*) for Linear.
---

# Set issue priority

Set the Jira or Linear issue's **priority field** and explain the choice in a **Portuguese comment**.
Add the **triaged marker** where the platform offers the `pre-refined-ai` label.

## Why this exists

A bare "Medium" gives reviewers no reason to accept or challenge the priority. Give them the evidence behind it.
"Medium because the acute failure is already mitigated and what remains is regression
risk in a frequently-touched read path" explains the choice.
Compare the priority with adjacent levels because reviewers most often disagree about where one level ends and the next begins.

## The rubric

Always check the definitions below. The differences between levels are easy to misremember.
Look for evidence of active failures in production, how often the area changes and whether the team plans to retire it.

O Time de Integrações usa estes critérios como referência oficial para priorizar Débito Técnico.
Classifique sempre pelo **critério objetivo**. A "sensação" de importância não basta.
Se o incidente **já foi mitigado**, ele deixou de ser iminente. Reclassifique o débito pelo risco residual, independentemente da gravidade do incidente passado.
Em geral, o risco residual é de regressão (Medium).

### Highest

**Definição:** débito que, se não resolvido, causa incidente iminente. Risco técnico crítico com evidência concreta em produção.

**Critério objetivo:** existe evidência em logs/métricas de que o débito **já está** causando falhas ou dados incorretos, com tendência de agravamento em < 2 sprints.

**Exemplos:**
- Validar dados mandatórios vindos dos legados (dados inválidos já passando e gerando NF com erro - X ocorrências no último mês).
- Pool de conexões do banco sem limite - em pico de volume, o Integrador vai parar.
- Credenciais hardcoded em uso indevido confirmado nos logs de produção, com dados incorretos e frequência crescente em menos de dois sprints.

**SLA esperado:** resolução na sprint corrente.
**Benchmark:** Google trata tech debt com risco de outage como P1; Spotify usa "code red" para débitos críticos.

### High

**Definição:** débito que degrada observabilidade, segurança ou confiabilidade. Impede o time de detectar ou reagir a problemas.

**Critério objetivo:** o débito cria ponto cego operacional (alerta que não funciona, log que não existe, dashboard incompleto) ou risco de segurança sem exploração ativa conhecida.

**Exemplos:**
- Novo threshold para alarmes de latência (alarmes ruidosos = time ignora alertas reais).
- Endpoint sem rate limiting - funciona hoje, mas qualquer spike derruba.
- Ausência de tracing distribuído no fluxo de devolução - impossível debugar em produção.

**SLA esperado:** resolução em 1-2 sprints.
**Benchmark:** Google trata observability debt como P2; AWS Well-Architected resolve gaps de "operational excellence" em 1-2 ciclos.

### Medium

**Definição:** débito que reduz a velocidade do time ou aumenta o risco de bugs em futuras entregas.

**Critério objetivo:** aumenta o tempo de desenvolvimento de novas features (> 20% de overhead estimado) **ou** aumenta o risco de regressão em áreas frequentemente modificadas.

**Exemplos:**
- Inclusão de KPIs de negócio no dashboard (time sem visibilidade = decisões no escuro).
- Módulo de mapeamento com 15 if/else aninhados - toda mudança gera bug.
- Testes de integração flaky que passam 70% das vezes - CI não confiável.

**SLA esperado:** resolução em 2-4 sprints.
**Benchmark:** Spotify coloca "health check items" com impacto em velocity no próximo quarter; Google planeja P3 tech debt em OKRs trimestrais.

### Low

**Definição:** débito em área estável, sem impacto na velocidade corrente. Melhoria arquitetural de longo prazo.

**Critério objetivo:** código funciona e é testado, mas não segue o padrão atual do time. Área raramente modificada (< 1 PR/mês).

**Exemplos:**
- Migrar módulo X de callback para async/await (funciona, estilo antigo).
- Consolidar dois clientes HTTP que fazem a mesma coisa em uma abstração única.
- Adicionar tipagem forte em módulo legado que já tem testes cobrindo.

**SLA esperado:** backlog priorizado, resolução oportunística (ex.: quando já estiver mexendo na área).
**Benchmark:** regra do Boy Scout - "leave the campground cleaner than you found it". Resolvido quando há PR na área.

### Lowest

**Definição:** débito em código legado em descomissionamento ou em área que raramente muda e não impacta o time.

**Critério objetivo:** ROI mínimo dado o roadmap. Módulo/sistema com data de sunset definida, ou código sem PR há > 6 meses.

**Exemplos:**
- Refatorar testes de endpoint SAP que será descontinuado em 2 meses.
- Melhorar naming de variáveis em script de migração que já rodou.
- Atualizar dependência em serviço legado que será substituído.

## Applying the rubric to non-debt tickets (Support / Toil / Bug)

Use the same criteria, reading "o débito" as "o problema que o ticket descreve". No new criteria beyond these:

- Active production failure or incorrect data now, with evidence of worsening within two sprints → Highest.
- Unmonitored failure, reliability or security risk, or a costly manual workaround → High.
- Slows the team or is recurring toil → Medium unless a High or Highest criterion applies.
- One-off request with no stated deadline or impact, in a stable area → Low.
- Obsolete system or no activity for more than 6 months → Lowest, and raise a `Dúvida` asking whether to cancel the ticket instead.

## The one judgment call that trips people up

Highest requires an *active and worsening* failure. After mitigation, reclassify the debt by **residual** risk.
The usual concern is "this
coupling/pattern will bite again on the next change here", which meets Medium's regression criterion.
Explain that distinction in the comment when it applies. Reviewers most often disagree here.

## Choosing the platform

A key alone cannot identify the platform. `ACME-3160` (Jira) and `ABC-399` (Linear) have the same format.

- A `linear.app` URL, or the user naming Linear → Linear.
- An `*.atlassian.net` URL, or the user naming Jira → Jira.
- A key whose team prefix was already resolved earlier in the session → that platform.
- Otherwise, ask the user which platform.

Read only the reference for the chosen platform, `references/jira.md` or `references/linear.md`.
The reference maps rubric levels to platform values. The [issue-tracker skill](../issue-tracker/SKILL.md) makes the calls.

## Workflow

Follow these steps for each issue key or ID. Use the platform reference for the operations and level mapping.

1. **Read the issue and its comments.** Base the rationale on what they say.

2. **Classify** the issue by the *objective criterion* it meets. Identify the adjacent levels to rule out in the rationale.

3. **Confirm the priority values** before writing. Names and numeric codes differ between platforms.

4. **Set the priority.**

5. **Post the rationale comment (Portuguese)** using the structure below and the platform's format.

6. **Mark as triaged** last so the marker means "triaged with justification". Follow the platform reference to preserve existing labels.

7. **Verify** the priority and marker, then report each issue's final state to the user.

For multiple issues, prepare the proposals in one pass. Show a table with each issue's key, current priority, proposed priority and one-line reason.

In batch mode, show the table before any write (steps 4-6). Put changes first and summarize unchanged issues. Apply only the changes the user approves.

## Comment structure

Write a brief Portuguese comment in this format.

```markdown
## Prioridade: <Nível>

**Classificação:** <Nível> - <critério objetivo em uma linha>.

**Por que não <nível acima>:** <por que o critério do nível superior não é atendido>.

**Por que não <nível abaixo>:** <por que este débito é mais grave que o nível inferior>.

**Por que <Nível> (critério objetivo):** <a evidência concreta do card que ancora a escolha>. SLA esperado: <do rubric>.

_Referência: critérios de prioridade do Time de Integrações (pré-refino AI)._
```

The heading shows the rubric level, plus the platform value when it differs, e.g. `## Prioridade: Lowest (Linear: Low)`.

Include only the "por que não" blocks for adjacent levels a reviewer might propose.
A Lowest rating rarely needs "por que não Highest".

## Notes

- **Don't invent evidence.** If the issue lacks occurrence counts or production signals, explain that you used the described risk.
  Flag the missing evidence as a `Dúvida` for the user.
- Platform-specific notes live in the platform reference.

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do NOT load it.
