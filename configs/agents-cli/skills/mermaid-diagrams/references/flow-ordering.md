# Reading start point and flow ordering

Show where to start reading a static architecture diagram and which order to follow in a multi-step flow.

Use these conventions whenever readers could follow the wrong edge first.

## Mark the start point with `classDef`

Give the first person or system in the flow a distinct fill color so readers know where to begin.

Use the same `start` class across diagrams.

~~~mermaid
flowchart TD
  user(["End User"]):::start
  api["API"]
  user --> api

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

The actor shape `(["…"])` means "person". The highlight tells readers "this is where you start reading."

## Number the flow when ordering matters

For multi-step flows such as Apply → derive → cache → query or login → fetch → render, prefix edge labels with `1.`, `2.`, `3.` to show the order.

Use letters (`1a`, `1b`, `1c`) for actions within one step that run in parallel or can occur in any order.

### Glossary

- **API** accepts orders through `POST /orders`.

- **Postgres** stores orders.

- **React UI** is the order form.

- **Redis** caches the order list, which the API marks stale after a new order.

~~~mermaid
flowchart TD
  user(["End User"]):::start
  ui["React UI"]
  api["API"]
  db[("Postgres")]
  cache[("Redis")]

  user -->|"1. submits form"| ui
  ui -->|"2. POST /orders"| api
  api -->|"3a. write order"| db
  api -->|"3b. invalidate cached list"| cache

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

Choose the labels according to what the order means.

- **Numbers (`1`, `2`, `3`)** show the sequence. Step 2 starts after step 1 finishes.
- **Letters (`1a`, `1b`, `1c`)** group actions within a single step. They can run in parallel or in any order.
- **Phase prefixes** (`1a`...`2a`...) distinguish flows with different triggers, such as "on Apply" and "on tab switch". The number identifies the phase and the letter orders steps within it.

- **Dashed alternatives** like `"1c (fallback). on X failure"` show another path within step 1c.

- **Skip numbers** for structural or tiny diagrams. Number flows with at least three directed edges or branching.

## Don't over-color

One `classDef start` and default styling usually suffice. Use cylinders `[(…)]` for data stores and `"…<br/>external"` for external nodes. Readers have to learn the meaning of each extra color.

## Diff legend for to-be / migration / flowchart-diff diagrams

For a **target ("to-be"), migration or changed state**, use extra color to distinguish added, changed and removed steps from current behavior.

Load [`diagram-lifecycle.md`](diagram-lifecycle.md) for the shared legend for added, changed and removed steps, where to put it and how to define the styles with `classDef`.
