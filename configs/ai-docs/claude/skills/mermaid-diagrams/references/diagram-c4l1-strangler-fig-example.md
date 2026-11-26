# C4L1 worked example - strangler-fig migration context

Read this when drawing a C4L1 with many third-party systems or a legacy-vs-target split.

[`diagram-c4l1.md`](diagram-c4l1.md) carries the base rules - edge incidence, roles-not-fields, uniform pattern - and is enough on its own for a simple diagram.

A C4L1 (the Conector de Integração as anti-corruption layer between Plataforma 1.0 and 2.0). It realizes every rule in `diagram-c4l1.md` and adds four techniques worth reusing. Validated with `mmdc` before inclusion.

## Four reusable techniques

[Instruction] **Focal system = one rich, self-documenting node, visually dominant.** Put its mission + responsibilities *inside the label* and give it a distinct `classDef` (thick border) so the eye lands there first.

[Why] In L1 the focal system's contract IS the diagram. A bare `["Conector de Integração"]` box forces the reader to reconstruct its role from the surrounding arrows; a self-documenting node states it outright.

[Instruction] **Subgraph per environment / tenant / lifecycle-group, not per arbitrary cluster.** Group third-party systems by the business unit or migration cohort they belong to (here: Marca A, Marca B, Marca C, Marca D, Plataforma 2.0).

[Why] The grouping is itself information - it tells the reader which systems share a lifecycle and will be retired together. 18 scattered boxes become 5 legible clusters.

[Instruction] **Encode migration direction with color AND state the convention in a `%%` comment.** Legacy clusters red, modern target green, plus a comment naming the scheme.

[Why] Color carries the strangler-fig story; the comment means the next reader never has to guess what red/green mean. An unexplained color forces readers to infer semantics they can't verify.

[Instruction] **A bypass that skips the focal system goes in a node label, not as an arrow.** Configurador's label notes "envia Remessas B2C direto ao Sistema de Pedidos" rather than drawing `config --> orders`.

[Why] Preserves edge-incidence (every arrow touches the focal system) while still recording the bypass fact where it's relevant. The arrow would clutter; the annotation informs.

## The diagram

```mermaid
%%{init: {"flowchart": {"defaultRenderer": "elk"}}}%%
flowchart LR
Integrator["<b>Conector de Integração</b><br/>fachada de estrangulamento entre Plataforma 1.0 e 2.0;<br/>camada anti-corrupção;<br/>encolhe conforme 1.0 desidrata.<br/><br/><b>Responsabilidades:</b><br/>- Publica upserts de Acordos e Produtos (ERPs 1.0 e Cadastro Mestre → Sistema de Pedidos, Configurador, Portal B2B)<br/>- Sincroniza Clientes (CRM → ERPs 1.0, filtrando por marca contratada)<br/>- Roteamento de Pedidos de Lojas 1.0 e Portal B2C 2.0 → Sistema de Pedidos (B2B push, B2C push, B2B polling de plataformas de pedidos)<br/>- Faturamento de Pedidos/Remessas/Devoluções de Lojas 2.0 em ERPs 1.0 (Sistema de Pedidos → ERPs 1.0; notifica Documento Fiscal de volta ao Sistema de Pedidos)<br/>- Cancelamentos<br/>- Expõe API de Erros (consumida pelo Painel de Erros e pelo módulo Admin B2B)"]:::system

subgraph MARCAA["Marca A 1.0"]
erpA["ERP legado A<br/>ERP<br/>(Fonte da Verdade: Contrato)"]
storeA["Loja Online Marca A<br/>Loja B2C"]
ordersA["Plataforma de Pedidos Marca A<br/>Loja B2B"]
end

subgraph MARCAB["Marca B 1.0"]
erpB["ERP legado B<br/>ERP<br/>(Fonte da Verdade: Contrato)"]
ecomB["E-commerce Marca B<br/>Loja B2C (sem cross-sell)"]
storeB["Loja Online Marca B<br/>Loja B2C (com cross-sell)"]
ordersB["Plataforma de Pedidos Marca B<br/>Loja B2B"]
end

subgraph MARCAC["Marca C 1.0"]
erpC["ERP legado C<br/>ERP<br/>(Fonte da Verdade: Contrato)"]
ecomC["E-commerce Marca C<br/>Loja B2C"]
b2bC["Loja B2B 1.0"]
end

subgraph MARCAD["Marca D 1.0"]
erpD["ERP legado D<br/>ERP Marca D<br/>(Fonte da Verdade: Contrato)"]
end

subgraph Modern["Plataforma 2.0"]
crm["CRM<br/>(Fonte da Verdade: Clientes, Representantes)"]
orders["Sistema de Pedidos<br/>gestão de pedidos B2B e B2C<br/>(Fonte da Verdade: Pedidos, Remessas e Devoluções)"]
mdm["Cadastro Mestre<br/>(Fonte da Verdade: Produtos - Kits e Avulsos)"]
erpFin["ERP 2.0 (financeiro)<br/>(Fonte da Verdade: Documentos Fiscais)"]
tms["TMS 2.0<br/>(Fonte da Verdade: Transportadoras)"]
wms["WMS 2.0<br/>Warehouse Manager"]
portalB2B["Portal B2B 2.0<br/>Loja B2B Marca D (inclui módulo Admin B2B)"]
config["Configurador<br/>Admin B2C 2.0<br/>(envia Remessas B2C direto ao Sistema de Pedidos, sem passar pelo Conector de Integração)"]
portalB2C["Portal B2C 2.0<br/>Loja B2C Marca A e Marca B"]
errorsUI["Painel de Erros<br/>UI de investigação de erros (Conector de Integração e Sistema de Pedidos)"]
end

viacep["ViaCEP<br/>API pública na internet<br/>consulta de CEPs"]

%% Painel de erros consome a API de Erros do Conector de Integração
errorsUI -->|"consulta API de Erros"| Integrator

%% Marca A 1.0 - padrão ERP unificado + ciclo de pedido/documento fiscal próprio da Marca A
Integrator -->|"lê Acordos e Produtos; sincroniza Clientes e Produtos; envia Pedidos e dispara Documentos Fiscais"| erpA
erpA -->|"notifica Documento Fiscal emitido"| Integrator
storeA -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica Documento Fiscal emitido e erros de pedido"| storeA
Integrator -->|"consulta pedidos B2B e remessas B2C; notifica Documento Fiscal emitido"| ordersA

%% Marca B 1.0 - ERP só faz padrão unificado (pedido/documento fiscal da Marca B vai pelo Sistema de Pedidos)
Integrator -->|"lê Acordos e Produtos; sincroniza Clientes e Produtos"| erpB
ecomB -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica erros de pedido"| ecomB
storeB -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica Documento Fiscal emitido e erros de pedido"| storeB
Integrator -->|"consulta pedidos B2B e remessas B2C; notifica Documento Fiscal emitido"| ordersB

%% Marca C 1.0
Integrator -->|"lê Acordos e Produtos; sincroniza Clientes e Produtos; envia Pedidos"| erpC
erpC -->|"notifica mudanças em Contrato"| Integrator
ecomC -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica erros de pedido"| ecomC
Integrator -->|"consulta pedidos B2B e remessas B2C; notifica Documento Fiscal emitido"| b2bC

%% Marca D 1.0 (polling por cron, sem webhooks)
Integrator -->|"lê Acordos e Produtos; sincroniza Clientes e Produtos; envia Pedidos e Devoluções; lê notificações de Documento Fiscal"| erpD

%% Plataforma 2.0 - apenas edges que tocam o Conector de Integração
crm -->|"publica eventos de upsert de Clientes (por marca contratada)"| Integrator
Integrator -->|"lê Clientes e marcas contratadas por cada Cliente"| crm
mdm -->|"publica eventos de upsert de Produtos (info geral; preço/desconto/quantidade vêm do Contrato)"| Integrator
orders -->|"envia Pedidos, Remessas e Devoluções (B2B/B2C) e notificações de Documento Fiscal - para Lojas 2.0 cuja fatura é emitida em ERP 1.0"| Integrator
Integrator -->|"publica eventos de upsert de Acordos e Produtos; envia Pedidos; notifica Documento Fiscal emitido"| orders
Integrator -->|"publica eventos de upsert de Acordos e Produtos"| config
Integrator -->|"publica eventos de upsert de Acordos e Produtos"| portalB2B
portalB2B -->|"lê erros de pedidos via módulo Admin B2B"| Integrator
portalB2C -->|"envia pedidos B2C"| Integrator

%% Utilitário externo (API pública)
Integrator -->|"consulta CEPs"| viacep

classDef system fill:#dbeafe,stroke:#1d4ed8,stroke-width:3px

%% Coloração strangler-fig: 1.0 legado (sendo estrangulado) em vermelho; 2.0 moderno (alvo) em verde
style MARCAA fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style MARCAB fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style MARCAC fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style MARCAD fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style Modern fill:#d1fae5,stroke:#059669,stroke-width:2px
```

## Base rules it also realizes

[Example] It also realizes `diagram-c4l1.md`'s base rules:

- **edge-incidence** - every arrow touches the Conector de Integração; the Configurador bypass lives in a label.
- **uniform pattern** - the 4 ERPs share one skeleton label, deltas appended per brand.
- **bidirectional handshakes** - drawn as two role-labeled edges (request out, notification back).
- **ELK renderer** - for a subgraph-heavy layout.
