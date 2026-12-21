---
# performance-check budget override, not part of the example ADR itself.
# This file's size is set by the document it reproduces, so trimming it would make
# the example unrealistic. Doubled from the 1024w bundled default until it fits.
# No lines-budget: 135 non-blank lines already fits the 256 default.
words-budget: 2048
---

## Contexto

No Sync de Acordos (PIC 1.9 → Integrador → ERPs 1.0), cada Acordo chega em eventos versionados. O `versaoId` cresce de forma monotônica por contrato.

O anti-OLD exige que o Integrador **nunca grave no ERP uma versão anterior à que já gravou**.

Para evitar uma condição de corrida, o Integrador deve processar no máximo 1 evento por `schoolDocNumber#brandSlug#agreementId` de cada vez.

Três características do ambiente influenciam essa decisão.

- **A entrega é at-least-once e pode ser concorrente.**
  - A fila SQS FIFO com `MessageGroupId = schoolDocNumber#brandSlug#agreementId` mantém apenas 1 mensagem em voo por grupo **até a mensagem ser deletada ou o visibility timeout expirar**

  - Enquanto está ativo, o consumer da fila usa um heartbeat para estender o visibility timeout.
  - Se o processo parar ou falhar, a fila entrega a mensagem a outra réplica. Duas réplicas podem processar o mesmo Acordo ao mesmo tempo.

- **O ERP aceita escrita antiga.**
  - Os ERPs 1.0 são idempotentes por `agreementId`, mas aceitam um PUT com versão menor. Alguns nem registram a versão.

- O **dedup por chave no DynamoDB** já compara a data da última modificação na tabela `integrator-syncs-last-upsert-triage` antes de aceitar um sync.

**Como garantir o anti-OLD sob concorrência?**

## Decisão

Adotar **lease-lock no DynamoDB + re-check do anti-OLD dentro do lock** (Alternativa A).

- A Fundação adquire um lock por `schoolDocNumber#brandSlug#agreementId` via conditional write antes da seção crítica.
- Com o lock, a Fundação relê `last_success_version` e só aciona o Tradutor para chamar o ERP se o evento for mais novo.
- Ao adquirir o lock, a Fundação verifica o timestamp `leaseExpiresAt`. A expiração do lease evita deadlock se a instância que detém o lock parar.
- A Fundação usa a mesma chave e a mesma linha do dedup para o lock. Um conditional write adquire o lock e lê `last_success`.

## Justificativa

Entre as opções viáveis no prazo, o lease-lock é o **mais confiável**.

Ele serializa a seção crítica `{ler → PUT ERP → gravar last_success}` por chave, impedindo que duas instâncias vivas passem no check e escrevam no ERP fora de ordem.

A Alternativa B (version guard otimista) deixa uma janela de corrida maior numa entidade crítica (acordo de vendas, V1 Excelente).

A Alternativa C (notification + read-latest) foi descartada porque o PIC 1.9 não expõe o endpoint GET de Acordo que ela exige.

## Alternativas Consideradas

[+] → vantagens
[-] → desvantagens
[~] → trade-off

#### Glossário das alternativas

- **Anti-OLD** descarta eventos cuja versão seja igual ou inferior à última registrada.

- **Callback** informa ao PIC a versão integrada e o `idContratoERP`.

- **Fila SQS FIFO por ERP** entrega eventos agrupados por escola, marca e acordo. O Integrador remove a mensagem após concluir o processamento ou permite nova entrega quando ainda precisa processá-la.

- **Lease-lock** reserva a chave até a liberação ou expiração.

- **Upsert** grava o acordo no ERP.

- **`versaoId`** aumenta a cada alteração do acordo.

- **Version guard** compara a versão em uma escrita condicional no DynamoDB.

### A.) [Escolhida] Lease-lock pessimista + re-check

A Fundação adquire um lock por chave e verifica o anti-OLD novamente com o lock ativo antes de acionar o Tradutor para escrever no ERP.

O lock impede duas instâncias vivas de entrarem na seção crítica ao mesmo tempo.

```mermaid
flowchart TD
  check["Adquirir lease e checar versão"]:::start
  write["Gravar no ERP e atualizar last_success"]
  notify["Notificar o PIC e remover a mensagem"]
  discard(["Descarte silencioso"])

  check -->|"Lease ocupado: aguardar nova entrega"| check
  check -->|"Versão anterior ou duplicada"| discard
  check -->|"Versão mais recente"| write
  write -->|"ERP confirmou a escrita"| notify

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

#### Adquirir lease e checar versão

```mermaid
sequenceDiagram
  autonumber
  participant Q as Per-ERP SQS FIFO
  participant C as Integrador
  participant D as Dynamo
  Note over C,D: O lease expira pelo timestamp leaseExpiresAt. Outra instância pode adquiri-lo após a expiração.

  Q->>C: deliver event key=school#brand#agreement versaoId=7
  C->>D: acquireLock(key) IF lockHolder absent OR leaseExpiresAt < now
  alt lock held by another Integrador instance
    C->>Q: return message for retry, no callback yet
  else lease acquired
    C->>D: read last_success_version, re-check anti-OLD inside the lock
    D-->>C: last_success = 5
    alt versaoId <= last_success
      C->>D: release lock
      C->>Q: delete message - silent discard
    else versaoId > last_success
      Note over C,D: O Integrador segue para a escrita no ERP com o lease ativo.
    end
  end
```

#### Gravar no ERP e atualizar last_success

```mermaid
sequenceDiagram
  autonumber
  participant C as Integrador
  participant E as ERP 1.0
  participant D as DynamoDB

  C->>E: PUT upsert(agreementId, payload v7)
  E-->>C: 200 OK + idContratoERP
  C->>D: set last_success=7 AND release lock
```

#### Notificar o PIC e remover a mensagem

```mermaid
sequenceDiagram
  autonumber
  participant C as Integrador
  participant P as PIC 1.9
  participant Q as Per-ERP SQS FIFO

  C->>P: callback success versaoId=7 + idContratoERP
  C->>Q: delete message
```

- [+] Entre as opções viáveis, esta tem o menor risco de condição de corrida. Duas instâncias ativas não entram juntas na seção crítica.
- [+] Se a instância que detém o lock parar, outra pode assumir após a expiração do lease. Isso evita deadlock.
- [-] Round-trips extras ao DynamoDB (acquire + release) por evento
- [-] Mais estados e ramos no consumer (lock detido, lease expirado, release em erro)
- [~] **Risco residual.** Em casos raros, uma instância que volta a executar após o lease expirar pode gravar uma versão antiga porque o ERP aceita essa escrita.
  - O re-check antes do PUT e o lease maior que o tempo de processamento reduzem esse risco, mas não o eliminam.

### B.) Version guard otimista (conditional write)

A fila FIFO ordena os eventos. **Um** conditional write aplica o dedup e o anti-OLD e atualiza o estado (`set version=7 IF stored < 7`).

Sem lock, duas instâncias podem entrar na seção crítica ao mesmo tempo. A escrita condicional só detecta o conflito ao gravar.

```mermaid
flowchart TD
  check["Ler e comparar a versão armazenada"]:::start
  write["Gravar no ERP e registrar a versão condicionalmente"]
  notify["Notificar o PIC e remover a mensagem"]
  discard(["Descarte silencioso"])

  check -->|"Versão anterior ou duplicada"| discard
  check -->|"Versão mais recente"| write
  write -->|"Escrita condicional efetuada"| notify

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

#### Ler e comparar a versão armazenada

```mermaid
sequenceDiagram
  autonumber
  participant Q as Per-ERP SQS FIFO
  participant C as Integrador
  participant D as Dynamo

  Q->>C: deliver event key=school#brand#agreement versaoId=7
  C->>D: getItem(key) returns stored high-water version
  D-->>C: stored_version = 5
  alt versaoId <= stored_version (duplicate or old)
    C->>Q: delete message - silent discard, no callback
  else versaoId > stored_version
    Note over C,D: O Integrador segue para a escrita no ERP sem adquirir lock.
  end
```

#### Gravar no ERP e registrar a versão condicionalmente

```mermaid
sequenceDiagram
  autonumber
  participant C as Integrador
  participant E as ERP 1.0
  participant D as DynamoDB

  C->>E: PUT upsert(agreementId, payload v7)
  E-->>C: 200 OK + idContratoERP
  C->>D: UpdateItem set version=7 IF stored_version < 7
```

#### Notificar o PIC e remover a mensagem

```mermaid
sequenceDiagram
  autonumber
  participant C as Integrador
  participant P as PIC 1.9
  participant Q as Per-ERP SQS FIFO

  C->>P: callback success versaoId=7 + idContratoERP
  C->>Q: delete message
```

- [+] Mais simples - um único conditional write cobre dedup + anti-OLD + atualização de estado
- [+] Sem ciclo de lock (acquire/release), menos round-trips no caminho feliz
- [-] Se o visibility timeout expirar e a fila reenviar a mensagem, duas instâncias podem ler o mesmo `stored_version`, passar na verificação e escrever no ERP em ordem indefinida.
  - A versão antiga pode ficar por último no ERP.

- [-] O conditional write protege a linha do DynamoDB, mas **não** garante a ordem das escritas no ERP. A janela de corrida é maior que a do lock.

- [~] Janela menor na prática graças ao SQS FIFO, mas grande demais para um invariante crítico (acordo de vendas)

### C.) [Descartado] Notification + read-latest do PIC

O webhook sinaliza que "algo mudou". O Integrador busca no PIC a versão mais recente do Acordo e a aplica. A ordem e a duplicação das notificações deixam de importar.

```mermaid
sequenceDiagram
  autonumber
  participant Q as Per-ERP SQS FIFO
  participant C as Integrador
  participant P as PIC 1.9
  participant E as ERP 1.0

  Note over Q,E: Notification + read-latest. Out-of-order becomes irrelevant. Needs a PIC GET-latest endpoint.

  Q->>C: deliver notification key=school#brand#agreement, version ignored
  C->>P: GET latest agreement(key)
  P-->>C: latest payload, always the newest version=N
  C->>E: PUT upsert(agreementId, latest payload)
  E-->>C: 200 OK + idContratoERP
  C->>P: callback success version=N + idContratoERP
  C->>Q: delete message
  Note over C,P: Stale and duplicate notifications all fetch the same latest, so they converge.
```

- [+] Os eventos convergem para a versão mais recente sem lock nem lógica de anti-OLD.
- [+] A operação de "buscar o mais recente" já cobre dedup e anti-OLD.
- [-] **O PIC 1.9 não expõe** o endpoint GET-latest necessário, o que inviabiliza a opção no escopo atual.
- [-] Adiciona uma chamada de leitura por evento e acopla o processamento ao uptime do PIC
- [~] Vale reavaliar essa opção para o rePIC (2.0), que pode oferecer esse GET desde o lançamento.

## Consequências

Aceitamos o custo de mais chamadas ao DynamoDB e o risco de uma escrita antiga.

- Round-trips extras ao DynamoDB (acquire/release) no caminho de cada evento.

- Como os ERPs aceitam escritas antigas, mesmo com lock uma versão antiga pode sobrescrever uma mais recente no ERP 1.0.
  - Isso ocorre se uma instância retomar o processamento após o lease expirar ou se o lock expirar enquanto o processamento ainda estiver em curso.

Para reduzir o risco, verificamos o anti-OLD imediatamente antes do PUT no ERP e usamos um lease maior que o tempo máximo de processamento de 30 min.

## Referências

1. [HLD - Sync de Acordos PIC Acme → ERPs 1.0 (Fase 1)](./example-good-hld.md)
2. [Idempotent consumer pattern - microservices.io](https://microservices.io/post/microservices/patterns/2020/10/16/idempotent-consumer.html)
3. [Optimistic locking with version number - Amazon DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/BestPractices_OptimisticLocking.html)
4. [Idempotency - Powertools for AWS Lambda](https://docs.aws.amazon.com/powertools/typescript/latest/features/idempotency/)
5. [FIFO queue delivery logic - Amazon SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/FIFO-queues-understanding-logic.html)
6. [ACME-2930 - Sync de Acordos PIC Acme → ERPs 1.0](https://acme.atlassian.net/browse/ACME-2930)
