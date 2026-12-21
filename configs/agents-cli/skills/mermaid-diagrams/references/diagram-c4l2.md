# C4L2 Container Diagram

Use C4L2 to show the architecture in a plan or technical design.

**Build on the C4L1 diagram.**

- Copy the actors, systems under design and external systems from the spec's L1.
- Then expand each system you are designing into a `subgraph` that shows its containers (services, caches, modules, queues).
- Keep each external system in a single box. Its own L2 diagram shows what runs inside it.

Preserve actors, external systems and names so readers can find each L1 box and inspect its containers without having to learn a new layout.

## Glossary

- **AuthService** verifies the token that identifies the user.

- **Stripe** is the external service that charges the card.

- The React user interface uses the **tRPC** framework to call the orders procedure on the API server.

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

- Use one `subgraph` for each L1 box representing a system you are designing. Leave each external system as a single box.
- Reuse each L1 box title verbatim as the subgraph title so readers can match L1 to L2.
- Give containers their actual module, service or data store names. Never use placeholders like "Component A".
- Connect arrows between systems directly to the containers involved. Use `Browser --> Auth` in place of `Web --> API`.
- Aim for at most 4 containers per subgraph. Give larger subgraphs their own L3.
- Limit the combined number of subgraphs, external boxes and actors to 6. Above that, split the diagram into two L2 views with different scopes.
