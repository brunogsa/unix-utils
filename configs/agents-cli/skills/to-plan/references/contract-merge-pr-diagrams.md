# Contract merge pull request dependencies

Each arrow points from a prerequisite to the PR that needs it. `PRN` identifies [pull request N in the plan](plan_2027-contract-merge.md#pr-breakdown).

The plan spans 13 rounds. Round 7 has the most parallel work with three PRs. The counts cover the whole plan. A PR can start when its own prerequisites clear, even while another branch is still busy.

## Rounds 1 through 5 establish the API and pipeline

```mermaid
flowchart LR
  subgraph R1["Round 1 · 1 PR"]
    PR2
  end
  subgraph R2["Round 2 · 1 PR"]
    PR3
  end
  subgraph R3["Round 3 · 1 PR"]
    PR4
  end
  subgraph R4["Round 4 · 1 PR"]
    PR5
  end
  subgraph R5["Round 5 · 1 PR"]
    PR6
  end
  PR2 --> PR3
  PR3 --> PR4
  PR4 --> PR5
  PR5 --> PR6
```

## Rounds 6 through 9 split the integrations and rollout scripts

```mermaid
flowchart LR
  subgraph R5["Round 5 · 1 PR"]
    PR6
  end
  subgraph R6["Round 6 · 2 PRs"]
    PR7
    PR12
  end
  subgraph R7["Round 7 · 3 PRs"]
    PR8
    PR13
    PR15
  end
  subgraph R8["Round 8 · 1 PR"]
    PR9
  end
  subgraph R9["Round 9 · 1 PR"]
    PR10
  end
  PR6 --> PR7
  PR6 --> PR12
  PR7 --> PR8
  PR12 --> PR13
  PR6 --> PR15
  PR12 --> PR15
  PR8 --> PR9
  PR9 --> PR10
```

## Rounds 10 through 13 enable the brands and split the follow-ups

```mermaid
flowchart LR
  subgraph R5["Round 5 · 1 PR"]
    PR6
  end
  subgraph R6["Round 6 · 2 PRs"]
    PR7
  end
  subgraph R7["Round 7 · 3 PRs"]
    PR8
    PR15
  end
  subgraph R8["Round 8 · 1 PR"]
    PR9
  end
  subgraph R9["Round 9 · 1 PR"]
    PR10
  end
  subgraph R10["Round 10 · 1 PR"]
    PR16
  end
  subgraph R11["Round 11 · 1 PR"]
    PR17
  end
  subgraph R12["Round 12 · 1 PR"]
    PR18
  end
  subgraph R13["Round 13 · 2 PRs"]
    PR19
    PR21
  end
  PR6 --> PR16
  PR7 --> PR16
  PR10 --> PR16
  PR15 --> PR16
  PR8 --> PR17
  PR16 --> PR17
  PR9 --> PR18
  PR17 --> PR18
  PR9 --> PR19
  PR18 --> PR19
  PR9 --> PR21
  PR18 --> PR21
```
