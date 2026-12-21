# C4L1 Context Diagram

Show the system under design and its external actors. Use distinct shapes for actors and systems. Omit internal implementation details.

Default to `flowchart TD` for small diagrams. For larger diagrams or those with many subgraphs, render TD and LR and choose the more readable layout.

```mermaid
%% complexity: c4
flowchart TD
  user(["End User"]):::start
  api["Integrator API"]
  acme["Acme Omicron<br/>external"]

  user -->|"1. HTTP requests"| api
  api -->|"2. fetches pricing"| acme

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

## Edge incidence - only edges touching the focal system

[Instruction] In a C4L1 with focal subject X, only show edges whose source OR target is X.

Avoid adding third-party arrows for "completeness". Reserve them for a wider ecosystem diagram or L2.

[Why] Edges between third parties obscure the focal system's contract in an L1 diagram.

[Example] If a Hub posts orders directly to OMS and bypasses X, omit `Hub --> OMS` from X's L1.

Annotate it inside the Hub's node label if context-critical.

## Abstraction level - roles, not fields

[Instruction] Describe roles such as orders, invoices, sync and fan-out in L1. Reserve specific containers, objects and fields for L2.

[Why] L1 explains roles. Field-level detail belongs in L2 and obscures the L1 view.

[Example] Bad (L2 detail in L1): `Integrator --> ERP: reads sales agreements, branches, carriers, segments, payment-info`. Good (L1 role-level): `Integrator --> ERP: reads sales agreements and products`.

## Uniform pattern when N entities play the same role

[Instruction] Use identical edge labels for the behavior that N entities share. Append only differences specific to each entity.

[Why] Identical labels tell readers "these all play the same role" at a glance.

Unique labels force readers to compare every entity to infer its shared role.

[Example] Four ERPs (Protheus Omicron/Sigma/Rho + SAP1 NSB) all play the "1.0 ERP" role.

Uniform skeleton: `Integrator --> <ERP>: reads Acordos and Produtos; syncs Escolas and Produtos`.

Append per-brand deltas only where they apply (Omicron adds `+ envia Pedidos e dispara NFs`; NSB adds `+ envia Devoluções`).

## Worked example lives in a sibling file

The validated migration example in [`diagram-c4l1-strangler-fig-example.md`](diagram-c4l1-strangler-fig-example.md) shows Integrador as the anti-corruption layer during a strangler-fig migration.

It applies every rule above and illustrates four techniques for complex diagrams.

The focal node describes its role. Subgraphs group systems by environment or cohort.

Colors show migration direction, which a `%%` comment explains. A node label describes a bypass without adding an arrow.

Read the example only for diagrams with many third-party systems or a split between legacy and target systems.
