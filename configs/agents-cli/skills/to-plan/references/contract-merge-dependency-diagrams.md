# Contract merge dependency diagrams

The [contract merge plan](plan_2027-contract-merge.md) describes each numbered task and pull request in full.

## Glossary

- **Algorithm wiring** covers the OpenAPI contract, merge pipeline, and controller, consumer or order integrations needed to return the new agreement result.

- **Enablement and follow-ups** cover rollout by brand and the SKU output changes that follow the last brand's rollout.

- **Rollout preparation** includes shadow testing to compare original and merged outputs and a fake webhook to resend agreement upserts.

- **Task and pull request dependencies** point from prerequisites to the tasks or pull requests that need them. Overview edges group shared prerequisites.

## Task dependencies

### Task dependency overview

Arrows point from prerequisites to the tasks that need them. `TN` identifies [task N](plan_2027-contract-merge.md#task-breakdown). In the detailed diagrams, each box groups tasks by [pull request](plan_2027-contract-merge.md#pr-breakdown).

The overview groups tasks by phase. Each phase below repeats the prerequisites it needs from earlier phases.

```mermaid
flowchart TD
  foundation["Define and wire the merge algorithm"]
  proof["Prepare rollout scripts"]
  rollout["Enable ALFA, BETA and GAMA"]
  cleanup["Complete SKU output follow-ups"]
  foundation -->|"Requires T8"| proof
  foundation -->|"Requires T8, T9, T11, T12, T13"| rollout
  proof -->|"Requires T19"| rollout
  foundation -->|"Requires T11"| cleanup
  rollout -->|"Requires T22"| cleanup
```

### Define and wire the merge algorithm

**Build the pipeline and ALFA use case**

```mermaid
flowchart LR
  subgraph PR2["PR-2 OpenAPI contract"]
    T1
  end
  subgraph PR3["PR-3 Rename v1"]
    T2
  end
  subgraph PR4["PR-4 Pure pipeline"]
    T3["T3 Classifier"]
    T4["T4 Types and checks"]
    T5["T5 SKU index"]
    T6["T6 Merge and grades"]
  end
  subgraph PR5["PR-5 ALFA use case"]
    T7
  end
  T1 --> T7
  T2 --> T7
  T3 --> T4
  T4 --> T5
  T5 --> T6
  T6 --> T7
```

**Connect the controller, orders and consumers**

```mermaid
flowchart LR
  subgraph PR2["PR-2 OpenAPI contract"]
    T1
  end
  subgraph PR4["PR-4 Pure pipeline"]
    T3["T3 Classifier"]
    T6["T6 Merge and grades"]
  end
  subgraph PR5["PR-5 ALFA use case"]
    T7
  end
  subgraph PR6["PR-6 ALFA controller"]
    T8
  end
  subgraph PR7["PR-7 ALFA orders"]
    T13
  end
  subgraph PR8["PR-8 BETA fork"]
    T9
  end
  subgraph PR9["PR-9 GAMA fork"]
    T11
  end
  subgraph PR10["PR-10 ALFA consumer"]
    T12
  end
  T7 --> T8
  T1 --> T8
  T6 --> T9
  T8 --> T9
  T13 --> T9
  T6 --> T11
  T8 --> T11
  T13 --> T11
  T7 --> T12
  T3 --> T12
  T8 --> T12
  T7 --> T13
  T3 --> T13
  T8 --> T13
```

### Prepare rollout scripts

```mermaid
flowchart LR
  subgraph PR6["PR-6 ALFA controller"]
    T8
  end
  subgraph PR12["PR-12 Agreements by CNPJ"]
    T16
  end
  subgraph PR13["PR-13 Fake webhook"]
    T17
  end
  subgraph PR15["PR-15 Shadow test"]
    T19
  end
  T8 --> T16
  T16 --> T17
  T16 --> T19
  T8 --> T19
```

### Enable ALFA, BETA and GAMA

```mermaid
flowchart LR
  subgraph PR6["PR-6 ALFA controller"]
    T8
  end
  subgraph PR7["PR-7 ALFA orders"]
    T13
  end
  subgraph PR8["PR-8 BETA fork"]
    T9
  end
  subgraph PR9["PR-9 GAMA fork"]
    T11
  end
  subgraph PR10["PR-10 ALFA consumer"]
    T12
  end
  subgraph PR15["PR-15 Shadow test"]
    T19
  end
  subgraph PR16["PR-16 Enable ALFA"]
    T20
  end
  subgraph PR17["PR-17 Enable BETA"]
    T21
  end
  subgraph PR18["PR-18 Enable GAMA"]
    T22
  end
  T8 --> T20
  T12 --> T20
  T13 --> T20
  T19 --> T20
  T9 --> T21
  T20 --> T21
  T11 --> T22
  T21 --> T22
```

### Complete SKU output follow-ups

```mermaid
flowchart LR
  subgraph PR9["PR-9 GAMA fork"]
    T11
  end
  subgraph PR18["PR-18 Enable GAMA"]
    T22
  end
  subgraph PR19["PR-19 Supplementary flag"]
    T23
  end
  subgraph PR21["PR-21 GAMA bonus flag"]
    T25
  end
  T11 --> T23
  T22 --> T23
  T11 --> T25
  T22 --> T25
```

## Pull request dependencies

### Pull request dependency overview

Each arrow means the destination depends on the source. `PRN` identifies [pull request N in the plan](plan_2027-contract-merge.md#pr-breakdown).

The overview shows dependencies between groups. Each group's diagram shows all prerequisites for its pull requests, including those in other groups.

```mermaid
flowchart TD
  foundation["Ship API and algorithm wiring"]
  proof["Ship rollout scripts"]
  rollout["Ship ALFA, BETA and GAMA enablement"]
  cleanup["Ship SKU output follow-ups"]
  foundation -->|"Requires PR6"| proof
  foundation -->|"Requires PR6, PR7, PR8, PR9, PR10"| rollout
  proof -->|"Requires PR15"| rollout
  foundation -->|"Requires PR9"| cleanup
  rollout -->|"Requires PR18"| cleanup
```

### Ship API and algorithm wiring

```mermaid
flowchart TD
  PR2 --> PR3
  PR3 --> PR4
  PR4 --> PR5
  PR5 --> PR6
  PR6 --> PR7
  PR7 --> PR8
  PR8 --> PR9
  PR9 --> PR10
```

### Ship rollout scripts

```mermaid
flowchart TD
  PR6 --> PR12
  PR12 --> PR13
  PR12 --> PR15
  PR6 --> PR15
```

### Ship ALFA, BETA and GAMA enablement

```mermaid
flowchart TD
  PR6 --> PR16
  PR7 --> PR16
  PR10 --> PR16
  PR15 --> PR16
  PR8 --> PR17
  PR16 --> PR17
  PR9 --> PR18
  PR17 --> PR18
```

### Ship SKU output follow-ups

```mermaid
flowchart TD
  PR9 --> PR19
  PR18 --> PR19
  PR9 --> PR21
  PR18 --> PR21
```
