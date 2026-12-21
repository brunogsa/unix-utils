# Sequence Diagram

Show how calls pass between modules or functions. Use actual code components as actors.

- Always enable `autonumber` so reviewers can refer to steps by number.
- Count each participant or actor lane as one node. If you need more than four lanes, split the diagram where one phase or interaction ends and the next begins.

~~~mermaid
sequenceDiagram
  autonumber
  participant C as UserController
  participant S as AuthService
  participant DB as Postgres: users_db

  C->>S: validateToken(token)
  S->>DB: findUser(userId)
  DB-->>S: User | null
  S-->>C: AuthResult
~~~

## Explicit fan-out, filter parameters, external hops

[Instruction] **Draw one arrow per parallel call.** Use N arrows for N calls. Add `Note: in parallel` when useful.

[Instruction] **Name filter parameters on the arrow.** Replace `summary call` with `summary(entity=X, resolved=false)`.

[Instruction] **Show calls to external systems.** Draw `BFF -> External` for each call or use one arrow per batch with a note so readers can identify the trust boundary.

[Why] Combining participants hides parallel calls, filters and the points where data crosses a trust boundary.

### Glossary

- **BFF** means backend for frontend. It forwards the UI requests to Integrator and relays the responses.

- **GET** is a web request that retrieves data. Here the BFF forwards four GET requests while preserving their filters.

- **UI** is the user interface that sends the four requests.

~~~mermaid
sequenceDiagram
    autonumber
    participant UI
    participant BFF
    participant Int as Integrator
    Note over UI,Int: Fan-out + filters per label + Integrator hop
    UI->>BFF: summary(entity=A, resolved=false)
    UI->>BFF: summary(entity=B, resolved=false)
    UI->>BFF: summary(entity=C, resolved=false)
    UI->>BFF: list(entity=active, resolved=false)
    Note right of UI: 4 calls in parallel
    BFF->>Int: 4 proxied GETs
    Int-->>BFF: typed responses
    BFF-->>UI: typed responses
~~~
