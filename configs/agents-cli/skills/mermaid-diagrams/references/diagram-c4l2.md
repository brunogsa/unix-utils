# C4L2 Container Diagram

Use C4L2 to show the architecture in a plan or technical design.

**Build on the C4L1 diagram.**

- Copy the actors, systems under design and external systems from the spec's L1.
- Then expand each system-under-design box with a `subgraph` exposing its internal containers (services, caches, modules, queues).
- Leave external systems opaque. Their own L2 diagrams describe their internals.

Preserve actors, external systems and names so readers can find each L1 box and inspect its containers without having to learn a new layout.

## Glossary

- **AuthService** verifies the token that identifies the user.

- **Stripe** is the external service that charges the card.

- **tRPC** is the framework the React user interface uses to call the orders procedure on the API server.

~~~mermaid
%% complexity: c4
flowchart TD
  user(["End User"]):::start

  subgraph Web["Web App"]
    Browser["React UI"]
    Cache[("Browser cache")]
  end

  subgraph API["API Server"]
    Auth["AuthService"]
    Orders["OrdersController"]
  end

  ext["Stripe<br/>external"]

  user -->|"1. HTTP"| Browser
  Browser -->|"2a. tRPC"| Orders
  Browser -->|"2b. reads / writes"| Cache
  Orders -->|"3a. verifies token"| Auth
  Orders -->|"3b. charges card"| ext

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

## Conventions

- One `subgraph` per system-under-design box L1 had. External systems stay opaque (no subgraph).
- Reuse each L1 box title verbatim as the subgraph title so readers can match L1 to L2.
- Containers follow naming rules: real module/service/store names, never "Component A".
- Cross-boundary edges terminate at the inner container, not the wrapper: `Browser --> Auth`, not `Web --> API`.
- Aim for at most 4 containers per subgraph. Give larger subgraphs their own L3.
- Limit the combined number of subgraphs, external boxes and actors to 6. Above that, split the diagram into two L2 views with different scopes.
