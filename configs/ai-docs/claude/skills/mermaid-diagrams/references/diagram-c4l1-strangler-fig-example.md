# C4L1 worked example - strangler-fig migration context

Read this when drawing a C4L1 with many third-party systems or a legacy-vs-target split.

[`diagram-c4l1.md`](diagram-c4l1.md) carries the base rules - edge incidence, roles-not-fields, uniform pattern - and is enough on its own for a simple diagram.

A real C4L1 (the Integrador as anti-corruption layer between Acme 1.0 and 2.0). It realizes every rule in `diagram-c4l1.md` and adds four techniques worth reusing. Validated with `mmdc` before inclusion.

## Four reusable techniques

[Instruction] **Focal system = one rich, self-documenting node, visually dominant.** Put its mission + responsibilities *inside the label* and give it a distinct `classDef` (thick border) so the eye lands there first.

[Why] In L1 the focal system's contract IS the diagram. A bare `["Integrador"]` box forces the reader to reconstruct its role from the surrounding arrows; a self-documenting node states it outright.

[Instruction] **Subgraph per environment / tenant / lifecycle-group, not per arbitrary cluster.** Group third-party systems by the business unit or migration cohort they belong to (here: Omicron, Sigma, Rho, NSB, Acme 2.0).

[Why] The grouping is itself information - it tells the reader which systems share a lifecycle and will be retired together. 18 scattered boxes become 5 legible clusters.

[Instruction] **Encode migration direction with color AND state the convention in a `%%` comment.** Legacy clusters red, modern target green, plus a comment naming the scheme.

[Why] Color carries the strangler-fig story; the comment means the next reader never has to guess what red/green mean. An unexplained color forces readers to infer semantics they can't verify.

[Instruction] **A bypass that skips the focal system goes in a node label, not as an arrow.** Configurador's label notes "envia Remessas B2C direto ao OMS" rather than drawing `config --> OMS`.

[Why] Preserves edge-incidence (every arrow touches the focal system) while still recording the bypass fact where it's relevant. The arrow would clutter; the annotation informs.

## The diagram

```mermaid
%%{init: {"flowchart": {"defaultRenderer": "elk"}}}%%
flowchart LR
Integrator["<b>Integrador</b><br/>fachada de estrangulamento entre Acme 1.0 e 2.0;<br/>camada anti-corrupção;<br/>encolhe conforme 1.0 desidrata.<br/><br/><b>Responsabilidades:</b><br/>- Publica upserts de Acordos e Produtos (ERPs 1.0 e MDG → OMS, Configurador, Meu Acme B2B)<br/>- Sincroniza Escolas (CRM → ERPs 1.0, filtrando por marca contratada)<br/>- Roteamento de Pedidos de Lojas 1.0 e Atlas 2.0 → OMS (B2B push, B2C push, B2B polling de PDPs)<br/>- Faturamento de Pedidos/Remessas/Devoluções de Lojas 2.0 em ERPs 1.0 (OMS → ERPs 1.0; notifica NF de volta ao OMS)<br/>- Cancelamentos<br/>- Expõe API de Erros (consumida pelo Painel de Erros e pelo módulo Admin B2B)"]:::system

subgraph OMICRON["Omicron 1.0"]
pOmicron["Protheus Omicron<br/>ERP<br/>(Fonte da Verdade: Acordo de Vendas)"]
acmeStoreOmicron["Acme Store Omicron<br/>Loja B2C"]
pdpOmicron["Plataforma de Pedidos Omicron<br/>Loja B2B"]
end

subgraph SIGMA["Sigma 1.0"]
pSigma["Protheus Sigma<br/>ERP<br/>(Fonte da Verdade: Acordo de Vendas)"]
magento["Magento Sigma<br/>Loja B2C (sem cross-sell)"]
acmeStore["Acme Store Sigma<br/>Loja B2C (com cross-sell)"]
pdp["Plataforma de Pedidos Sigma<br/>Loja B2B"]
end

subgraph RHO["Rho 1.0"]
pRho["Protheus Rho<br/>ERP<br/>(Fonte da Verdade: Acordo de Vendas)"]
magentoRho["Magento Rho<br/>Loja B2C"]
lojaB2B1["Loja B2B 1.0"]
end

subgraph NSB["NSB 1.0"]
sap1["SAP1<br/>ERP NSB<br/>(Fonte da Verdade: Acordo de Vendas)"]
end

subgraph Modern["Acme 2.0"]
sfCRM["Salesforce CRM<br/>(Fonte da Verdade: Escolas, RFs)"]
sfOMS["Salesforce OMS<br/>gestão de pedidos B2B e B2C<br/>(Fonte da Verdade: Pedidos, Remessas e Devoluções)"]
mdg["MDG<br/>(Fonte da Verdade: Produtos - Kits e Avulsos)"]
sap4["SAP4 - ERP 2.0<br/>(Fonte da Verdade: Notas Fiscais)"]
tms["TMS 2.0<br/>(Fonte da Verdade: Transportadoras)"]
wms["WMS 2.0<br/>Warehouse Manager"]
hubB2B["Meu Acme B2B 2.0<br/>Loja B2B NSB (inclui módulo Admin B2B)"]
config["Salesforce Configurador<br/>Admin B2C 2.0<br/>(envia Remessas B2C direto ao OMS, sem passar pelo Integrador)"]
atlas["Meu Acme B2C (Atlas)<br/>Loja B2C Omicron e Sigma"]
errorsUI["Painel de Erros<br/>UI de investigação de erros (Integrador e OMS)"]
end

viacep["ViaCEP<br/>API pública na internet<br/>consulta de CEPs"]

%% Painel de erros consome a API de Erros do Integrador
errorsUI -->|"consulta API de Erros"| Integrator

%% Omicron 1.0 - padrão ERP unificado + ciclo de pedido/NF próprio do Omicron
Integrator -->|"lê Acordos e Produtos; sincroniza Escolas e Produtos; envia Pedidos e dispara NFs"| pOmicron
pOmicron -->|"notifica NF emitida"| Integrator
acmeStoreOmicron -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica NF emitida e erros de pedido"| acmeStoreOmicron
Integrator -->|"consulta pedidos B2B e remessas B2C; notifica NF emitida"| pdpOmicron

%% Sigma 1.0 - ERP só faz padrão unificado (pedido/NF Sigma vai pelo OMS)
Integrator -->|"lê Acordos e Produtos; sincroniza Escolas e Produtos"| pSigma
magento -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica erros de pedido"| magento
acmeStore -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica NF emitida e erros de pedido"| acmeStore
Integrator -->|"consulta pedidos B2B e remessas B2C; notifica NF emitida"| pdp

%% Rho 1.0
Integrator -->|"lê Acordos e Produtos; sincroniza Escolas e Produtos; envia Pedidos"| pRho
pRho -->|"notifica mudanças em Acordo de Venda"| Integrator
magentoRho -->|"envia pedidos B2C"| Integrator
Integrator -->|"notifica erros de pedido"| magentoRho
Integrator -->|"consulta pedidos B2B e remessas B2C; notifica NF emitida"| lojaB2B1

%% NSB 1.0 (polling por cron, sem webhooks)
Integrator -->|"lê Acordos e Produtos; sincroniza Escolas e Produtos; envia Pedidos e Devoluções; lê notificações de NF"| sap1

%% Acme 2.0 - apenas edges que tocam o Integrador
sfCRM -->|"publica eventos de upsert de Escolas (por marca contratada)"| Integrator
Integrator -->|"lê Escolas e marcas contratadas por cada Escola"| sfCRM
mdg -->|"publica eventos de upsert de Produtos (info geral; preço/desconto/quantidade vêm do Acordo)"| Integrator
sfOMS -->|"envia Pedidos, Remessas e Devoluções (B2B/B2C) e notificações de NF - para Lojas 2.0 cuja fatura é emitida em ERP 1.0"| Integrator
Integrator -->|"publica eventos de upsert de Acordos e Produtos; envia Pedidos; notifica NF emitida"| sfOMS
Integrator -->|"publica eventos de upsert de Acordos e Produtos"| config
Integrator -->|"publica eventos de upsert de Acordos e Produtos"| hubB2B
hubB2B -->|"lê erros de pedidos via módulo Admin B2B"| Integrator
atlas -->|"envia pedidos B2C"| Integrator

%% Utilitário externo (API pública)
Integrator -->|"consulta CEPs"| viacep

classDef system fill:#dbeafe,stroke:#1d4ed8,stroke-width:3px

%% Coloração strangler-fig: 1.0 legado (sendo estrangulado) em vermelho; 2.0 moderno (alvo) em verde
style OMICRON fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style SIGMA fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style RHO fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style NSB fill:#fee2e2,stroke:#dc2626,stroke-width:2px
style Modern fill:#d1fae5,stroke:#059669,stroke-width:2px
```

## Base rules it also realizes

[Example] It also realizes `diagram-c4l1.md`'s base rules:

- **edge-incidence** - every arrow touches Integrador; the Configurador bypass lives in a label.
- **uniform pattern** - the 4 ERPs share one skeleton label, deltas appended per brand.
- **bidirectional handshakes** - drawn as two role-labeled edges (request out, notification back).
- **ELK renderer** - for a subgraph-heavy layout.
