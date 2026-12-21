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

"Medium because the immediate failure is under control, but the next change to this frequently edited code could break reads again" explains the choice.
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
- Validar os dados obrigatórios dos sistemas legados. Dados inválidos já geraram notas fiscais com erro em X casos no último mês.
- Pool de conexões do banco sem limite - em pico de volume, o Integrador vai parar.
- Os logs de produção confirmam o uso indevido de credenciais gravadas no código. Esse uso gera dados incorretos e ficou mais frequente em menos de dois sprints.

**SLA esperado:** resolução na sprint corrente.

**Benchmark:** O Google classifica como P1 o débito técnico que pode interromper o serviço. O Spotify usa "code red" para débitos críticos.

### High

**Definição:** débito que degrada observabilidade, segurança ou confiabilidade. Impede o time de detectar ou reagir a problemas.

**Critério objetivo:** o débito cria ponto cego operacional (alerta que não funciona, log que não existe, dashboard incompleto) ou risco de segurança sem exploração ativa conhecida.

**Exemplos:**
- Ajustar o limite que dispara os alarmes de latência. Tantos alarmes desnecessários fazem o time ignorar alertas reais.
- O endpoint funciona hoje, mas não limita a taxa de requisições. Qualquer pico de tráfego o derruba.
- Sem rastreamento distribuído no fluxo de devolução, o time não consegue investigar falhas em produção.

**SLA esperado:** resolução em 1-2 sprints.

**Benchmark:** O Google classifica débitos de observabilidade como P2. O AWS Well-Architected resolve falhas de "operational excellence" em 1-2 ciclos.

### Medium

**Definição:** débito que reduz a velocidade do time ou aumenta o risco de bugs em futuras entregas.

**Critério objetivo:** o débito aumenta o tempo de desenvolvimento de novas funcionalidades (estimativa acima de 20%) **ou** o risco de regressão em áreas que mudam com frequência.

**Exemplos:**
- Incluir indicadores de negócio no painel. Sem esses dados, o time toma decisões no escuro.
- Módulo de mapeamento com 15 if/else aninhados - toda mudança gera bug.
- Os testes de integração falham de forma intermitente e passam só 70% das vezes. O time não pode confiar no resultado da integração contínua.

**SLA esperado:** resolução em 2-4 sprints.

**Benchmark:** O Spotify reserva para o trimestre seguinte os "health check items" que afetam a velocidade do time. O Google inclui débitos técnicos P3 nos OKRs trimestrais.

### Low

**Definição:** débito em área estável, sem impacto na velocidade corrente. Melhoria arquitetural de longo prazo.

**Critério objetivo:** código funciona e é testado, mas não segue o padrão atual do time. Área raramente modificada (< 1 PR/mês).

**Exemplos:**
- Migrar módulo X de callback para async/await (funciona, estilo antigo).
- Consolidar dois clientes HTTP que fazem a mesma coisa em uma abstração única.
- Adicionar tipagem forte a um módulo legado que já tem cobertura de testes.

**SLA esperado:** priorizar no backlog e resolver quando surgir a oportunidade, por exemplo, durante outra mudança na mesma área.
**Benchmark:** regra do Boy Scout - "leave the campground cleaner than you found it". Resolvido quando há PR na área.

### Lowest

**Definição:** débito em código legado que está saindo de uso ou em área que raramente muda e não afeta o time.

**Critério objetivo:** os planos do time indicam retorno mínimo. O módulo ou sistema tem data para sair de uso, ou o código está há mais de 6 meses sem PR.

**Exemplos:**
- Refatorar testes de endpoint SAP que será descontinuado em 2 meses.
- Melhorar os nomes das variáveis de um script de migração que já rodou.
- Atualizar dependência em serviço legado que será substituído.

## Applying the rubric to non-debt tickets (Support / Toil / Bug)

Use the same criteria, reading "o débito" as "o problema que o ticket descreve". Use only the criteria below.

- Active production failure or incorrect data now, with evidence of worsening within two sprints → Highest.
- Unmonitored failure, reliability or security risk, or a costly manual workaround → High.
- Slows the team or requires repeated manual work → Medium unless a High or Highest criterion applies.
- One-off request with no stated deadline or impact, in a stable area → Low.
- Obsolete system or no activity for more than 6 months → Lowest, and raise a `Dúvida` asking whether to cancel the ticket instead.

## The one judgment call that trips people up

Highest requires an *active and worsening* failure. After mitigation, reclassify the debt by **residual** risk.

Often the concern is that the same design could cause the problem to recur the next time someone changes this code. That meets Medium's regression criterion.
Explain that distinction in the comment when it applies. Reviewers most often disagree here.

## Choosing the platform

A key alone cannot identify the platform. `ACME-3160` (Jira) and `ABC-399` (Linear) have the same format.

- A `linear.app` URL, or the user naming Linear → Linear.
- An `*.atlassian.net` URL, or the user naming Jira → Jira.
- A key whose team prefix was already resolved earlier in the session → that platform.
- Otherwise, ask the user which platform.

Read only the reference for the chosen platform, [Jira](references/jira.md) or [Linear](references/linear.md).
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

- **Don't invent evidence.** If the issue lacks counts or production evidence, explain that you used the described risk. Flag the missing evidence as a `Dúvida` for the user.

- Platform-specific notes live in the platform reference.

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do NOT load it.
