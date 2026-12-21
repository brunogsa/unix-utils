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

[Instruction] If X is the system your C4L1 diagram describes, show only arrows that start or end at X.

Save arrows between third parties for a diagram of the wider ecosystem or for L2.

[Why] Connections between third parties make it harder to see what the system accepts and provides.

[Example] If a Hub posts orders directly to OMS and bypasses X, omit `Hub --> OMS` from X's L1.

If readers need to know about that connection, mention it in the Hub's label.

## Abstraction level - roles, not fields

[Instruction] In L1, describe roles such as handling orders and invoices, synchronizing data or sending it to several systems. Save specific containers, objects and fields for L2.

[Why] Field names distract readers from each system's role in L1.

[Example] Replace `Integrator --> ERP: reads sales agreements, branches, carriers, segments, payment-info` with `Integrator --> ERP: reads sales agreements and products`.

## Uniform pattern when N entities play the same role

[Instruction] Use the same arrow label wherever entities share a behavior. Add only the details that differ for each entity.

[Why] Identical labels tell readers "these all play the same role" at a glance.

With a different label for every entity, readers have to compare them all to see what they share.

[Example] Four ERPs (Protheus Omicron, Sigma and Rho, plus SAP1 NSB) all play the "1.0 ERP" role.

Start with the same label for each ERP, `Integrator --> <ERP>: reads Acordos and Produtos; syncs Escolas and Produtos`.

Add only the differences for each brand. Omicron adds `+ envia Pedidos e dispara NFs`. NSB adds `+ envia Devoluções`.

## Worked example lives in a sibling file

In the validated [`diagram-c4l1-strangler-fig-example.md`](diagram-c4l1-strangler-fig-example.md), Integrador translates data between platforms (the anti-corruption layer) as one gradually replaces the other (a strangler-fig migration).

It applies every rule above and illustrates four techniques for complex diagrams.

The main node describes the system's role. Subgraphs group systems that share an environment or migrate together.

Colors show migration direction, which a `%%` comment explains. A node label describes a bypass without adding an arrow.

Read the example only for diagrams with many third-party systems or a split between legacy and target systems.
