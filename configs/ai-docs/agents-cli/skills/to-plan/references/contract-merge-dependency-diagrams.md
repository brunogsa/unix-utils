# Contract merge dependency diagrams

[Contract merge plan](plan_2027-contract-merge.md) supplies the full descriptions of each numbered task and pull request.

## Glossary

- **Task and pull request dependencies**. `TN` is task N and `PRN` is pull request N. Arrows run from prerequisites
  to the tasks or pull requests that need them. An overview edge groups the prerequisites shared between phases.

- **Algorithm wiring**. The OpenAPI contract, merge pipeline, and controller, consumer or order integrations needed
  to serve the new agreement result.

- **Rollout preparation**. Replay resends agreement upserts. Shadow testing compares original and merged outputs.
  The v2 stock-keeping unit (SKU) routes expose merged offers and per-SKU errors.

- **Enablement and follow-ups**. The rollout activates the merge for ALFA, BETA and GAMA one brand at a time.
  Follow-ups include Backoffice access limits, contract cleanup and retirement of the `contractMerge2` opt-in.

## Task dependencies

### Task dependency overview

Each arrow means the destination depends on the source. `TN` identifies [the task numbered N in the plan](plan_2027-contract-merge.md#task-breakdown).
The overview shows dependencies between groups. Each detail shows all prerequisites for its own tasks, including
any prerequisite from another group.

```mermaid
flowchart TD
  foundation["Define and wire the merge algorithm"]
  proof["Prepare rollout scripts and v2 SKU behavior"]
  rollout["Enable ALFA, BETA and GAMA"]
  cleanup["Complete client and contract follow-ups"]
  foundation -->|"Requires T7, T8, T9, T11"| proof
  foundation -->|"Requires T8, T9, T11, T12, T13"| rollout
  proof -->|"Requires T18, T19, T31"| rollout
  foundation -->|"Requires T11"| cleanup
  rollout -->|"Requires T20, T22"| cleanup
```

### Define and wire the merge algorithm

```mermaid
flowchart TD
  T1 --> T7
  T2 --> T7
  T3 --> T4
  T4 --> T5
  T5 --> T6
  T6 --> T7
  T7 --> T8
  T1 --> T8
  T6 --> T9
  T8 --> T9
  T13 --> T9
  T6 --> T11
  T10 --> T11
  T8 --> T11
  T13 --> T11
  T7 --> T12
  T3 --> T12
  T8 --> T12
  T7 --> T13
  T3 --> T13
  T8 --> T13
```

### Prepare rollout scripts and v2 SKU behavior

```mermaid
flowchart TD
  T8 --> T16
  T16 --> T17
  T15 --> T18
  T16 --> T18
  T17 --> T18
  T15 --> T19
  T16 --> T19
  T8 --> T19
  T7 --> T29
  T8 --> T29
  T9 --> T29
  T11 --> T29
  T29 --> T31
  T31 --> T19
```

### Enable ALFA, BETA and GAMA

```mermaid
flowchart TD
  T8 --> T20
  T12 --> T20
  T13 --> T20
  T18 --> T20
  T19 --> T20
  T9 --> T21
  T20 --> T21
  T11 --> T22
  T21 --> T22
  T31 --> T20
```

### Complete client and contract follow-ups

```mermaid
flowchart TD
  T11 --> T23
  T22 --> T23
  T11 --> T24
  T22 --> T24
  T11 --> T25
  T22 --> T25
  T11 --> T26
  T14 --> T27
  T20 --> T27
  T22 --> T28
```

## Pull request dependencies

### Pull request dependency overview

Each arrow means the destination depends on the source. `PRN` identifies [pull request N in the plan](plan_2027-contract-merge.md#pr-breakdown).
The overview shows dependencies between groups. Each detail shows all prerequisites for its own pull requests, including
any prerequisite from another group.

```mermaid
flowchart TD
  foundation["Ship API and algorithm wiring"]
  proof["Ship rollout scripts and v2 SKU behavior"]
  rollout["Ship ALFA, BETA and GAMA enablement"]
  cleanup["Ship client and contract follow-ups"]
  foundation -->|"Requires PR5, PR6, PR8, PR9"| proof
  foundation -->|"Requires PR6, PR7, PR8, PR9, PR10"| rollout
  proof -->|"Requires PR14, PR15, PR26"| rollout
  foundation -->|"Requires PR1, PR9"| cleanup
  rollout -->|"Requires PR16, PR18"| cleanup
```

### Ship API and algorithm wiring

```mermaid
flowchart TD
  PR1 --> PR2
  PR2 --> PR3
  PR3 --> PR4
  PR4 --> PR5
  PR5 --> PR6
  PR6 --> PR7
  PR7 --> PR8
  PR8 --> PR9
  PR9 --> PR10
```

### Ship rollout scripts and v2 SKU behavior

```mermaid
flowchart TD
  PR6 --> PR12
  PR12 --> PR13
  PR11 --> PR14
  PR12 --> PR14
  PR13 --> PR14
  PR11 --> PR15
  PR12 --> PR15
  PR6 --> PR15
  PR5 --> PR25
  PR6 --> PR25
  PR8 --> PR25
  PR9 --> PR25
  PR25 --> PR26
  PR26 --> PR15
```

### Ship ALFA, BETA and GAMA enablement

```mermaid
flowchart TD
  PR6 --> PR16
  PR7 --> PR16
  PR10 --> PR16
  PR14 --> PR16
  PR15 --> PR16
  PR8 --> PR17
  PR16 --> PR17
  PR9 --> PR18
  PR17 --> PR18
  PR26 --> PR16
```

### Ship client and contract follow-ups

```mermaid
flowchart TD
  PR9 --> PR19
  PR18 --> PR19
  PR9 --> PR20
  PR18 --> PR20
  PR9 --> PR21
  PR18 --> PR21
  PR9 --> PR22
  PR1 --> PR23
  PR16 --> PR23
  PR18 --> PR24
```
