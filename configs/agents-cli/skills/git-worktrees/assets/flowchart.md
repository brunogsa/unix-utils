---
words-budget: off
lines-budget: off
---

# Run tasks in worktrees

The coordinating agent gives each eligible task its own Git worktree, then merges accepted branches in task order. The [git-worktrees skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **∥ background dispatch** lets agents run at the same time while the caller receives and checks reports.

- **Caller and acceptance check** refer to the workflow that starts a group of tasks and how it checks each report to decide whether to merge, retry or stop.

- **Review proof** includes the `proofs/` directory and manual proof files in the worktree root. Keep the worktree and branch if either is present.

- **Fast-forward-only merge** advances the main branch to an accepted branch after rebase. The option is `--ff-only`.

- **In-flight ledger** lists tasks, branches, and paths before agents start. The caller checks this record to avoid assigning any task twice.

- **Rebase and conflict**. A rebase replays an accepted branch's commits on the current main checkout. If Git cannot apply a change, abort the rebase and keep the worktree for recovery.

- **Top-up** means checking for more eligible tasks during a run. Compare proposed paths with those used by active tasks and check for uncommitted changes in the main checkout.

- **Wave** means two to four eligible tasks started together. The caller supplies candidate IDs, file paths, a common base commit and a short name unique to this run.

- **Worktree** is a separate checkout with its own Git index. Each agent can stage changes without affecting what other agents stage.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  filter["Filter eligible tasks"]:::start
  dispatch["Create and dispatch the wave"]
  integrate["Rebase and integrate accepted branches"]
  fallback(["Return remaining tasks for main-checkout dispatch"])
  halt(["Halt and retain worktrees"])
  complete(["Return cleanup results to caller"])

  filter -->|"Two or more eligible tasks"| dispatch
  filter -->|"Fewer than two"| fallback
  dispatch -->|"Caller retries a report"| dispatch
  dispatch -->|"All reports accepted"| integrate
  dispatch -->|"Caller halts the wave"| halt
  integrate -->|"Next accepted branch"| integrate
  integrate -->|"Rebase conflict"| halt
  integrate -->|"All accepted branches integrated"| complete

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Filter eligible tasks

If tasks share a file, keep the lowest task ID. Continue with the remaining candidates in [Create and dispatch the wave](#create-and-dispatch-the-wave).

```mermaid
flowchart TD
  n1(["1. Caller supplies candidate IDs, per-item paths, a common base commit, and a run slug"]):::start
  n1 --> n2["2. Defer tasks sharing paths with lower-ID candidates"]
  n2 --> n3["3. Defer tasks touching uncommitted paths in the main checkout"]
  n3 --> n4["4. Cap the wave at four tasks"]
  n4 --> n5{"5. At least two eligible tasks?"}
  n5 -->|"No"| n5a(["5a. Return the set to the caller for main-checkout dispatch"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Create and dispatch the wave

Use [swarm](../../swarm/SKILL.md) to coordinate workers within the available capacity.

After all reports pass the acceptance check, continue to [Rebase and integrate accepted branches](#rebase-and-integrate-accepted-branches).

```mermaid
flowchart TD
  n6{"6. Eligible item still needs a worktree?"}
  n6 -->|"Yes"| n6a["6a. Create a sibling checkout and branch from the common base commit"]:::state
  n6a --> n6b["6b. Link needed artifacts and read-only dependencies, and copy environment files"]:::state
  n6b --> n6c["6c. Record the item's branch and checkout in the caller's ledger when present"]:::state
  n6c --> n6
  n6 -->|"No"| n7["7. Swarm dispatches eligible workers (caller configuration · ∥ · background) with checkout and branch"]:::dispatch
  n7 -.->|"If the caller queries again mid-wave"| n7a["7a. Exclude in-flight items and check live siblings for path overlap"]
  n7 --> n8["8. Run the caller's acceptance check as each report arrives"]
  n8 --> n9{"9. All reports accepted?"}
  n9 -->|"No"| n9a["9a. Retry in place or halt per caller rules (caller configuration · ∥ · background)"]:::dispatch
  n9a -->|"Next report"| n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Rebase and integrate accepted branches

Process the accepted branches in ascending task ID order.

```mermaid
flowchart TD
  n10{"10. Accepted branch still unmerged?"}
  n10 -->|"Yes"| n10a["10a. Rebase the branch inside its own worktree"]
  n10a --> n10b{"10b. Rebase succeeded?"}
  n10b -->|"Conflict"| n10b1(["10b1. Abort the rebase, report the branch, and halt with cleanup stopped"])
  n10b -->|"Yes"| n10c["10c. Fast-forward merge the accepted branch in the main checkout"]:::state
  n10c --> n10d{"10d. Worktree contains review proof?"}
  n10d -->|"Yes"| n10d1["10d1. Retain and report the worktree and branch"] --> n10
  n10d -->|"No"| n10e{"10e. Worktree removal succeeded without forcing?"}
  n10e -->|"Yes"| n10e1["10e1. Delete the merged branch in a separate call"]:::state
  n10e1 --> n10
  n10e -->|"No"| n10e2["10e2. Retain and report the worktree and branch with the Git error"] --> n10
  n10 -->|"No"| n11(["11. Return to caller with caller-created worktrees available"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The pseudo-code shows what the coordinating agent does. It does not run.

```python
# 1 · Caller owns candidate selection and supplies the common base commit.
def git_worktrees(candidates, files_by_item, base_commit, slug):
    wave = defer_file_overlaps(candidates, files_by_item) # 2 ·
    wave = defer_main_checkout_overlaps(wave)             # 3 ·
    wave = wave[:4]                                      # 4 ·
    if len(wave) < 2:                                    # 5 ·
        return hand_back(wave)                          # 5a ·

    for item in wave:                                    # 6 ·
        # 6a · Use parallel/<slug>/t<id> and sibling <repo>-<slug>-t<id>.
        create_sibling_worktree(item, base_commit, slug)
        # 6b · Symlink shared artifacts and ignored dependencies. A task
        # that modifies dependencies removes the link before installing.
        # Copy .env* files so each checkout keeps its own environment.
        provision_workspace(item)
        if ledger_exists():
            mark_in_flight(item, item.branch, item.path)  # 6c ·

    # 7 · Give swarm each worktree path and branch. Queue work beyond capacity.
    reports = swarm(wave, within_capacity=True)
    # 7a · A caller with no ledger dispatches once. Any top-up accounts
    # for live tasks and repeats both path-overlap checks.
    if caller_requests_top_up():
        evaluate_against_live_work(wave)
    while True:
        check_each_new_report(reports)                   # 8 ·
        if all_accepted(wave):                           # 9 ·
            break
        # 9a · Retry only the affected item in its own checkout. Pending
        # items wait, and terminal failures follow the caller's abort rules.
        reports = retry_or_wait_according_to_caller()

    for item in accepted_branches_in_id_order(wave):      # 10 ·
        result = rebase_inside_worktree(item)             # 10a ·
        if not result.succeeded:                         # 10b ·
            abort_rebase_and_halt_preserving_wave(item)  # 10b1 ·
        fast_forward_in_main_checkout(item)               # 10c ·
        if contains_review_proof(item):                   # 10d ·
            report_retained_worktree_and_branch(item)    # 10d1 ·
            continue
        removal = remove_worktree_without_force(item)     # 10e ·
        if removal.succeeded:
            delete_merged_branch(item)                   # 10e1 ·
        else:
            report_retained_with_git_error(item, removal) # 10e2 ·

    return done()                                        # 11 ·
```
