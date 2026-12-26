---
words-budget: off
lines-budget: off
---

# Coordinate workers

This guide is for human readers. The steps in [SKILL.md](../SKILL.md) take precedence. Compare each diagram's node IDs with the numbered comments in its pseudo-code to check that both cover every step.

## Glossary

- The **owner** decides which results to accept and integrate.

- The **roster** tracks every attempt for launch and pause checks. It records the ID, parent, worker handle, subprocesses, outcome and any replacement link.

- The **acceptance roster** counts each result once. One or more verified replacements must cover the failed assignment without gaps or overlaps. Unresolved descendants from any attempt block acceptance.

- A **race** means workers try competing solutions to the same problem.

- **Unconfirmed** means the coordinator lacks proof that a worker stopped, even after a timeout.

## Flowchart

### Overview

For plans, see the [implement workflow](../../implement/SKILL.md). For workers sharing a Git index, see the [worktree workflow](../../git-worktrees/SKILL.md).

```mermaid
flowchart TD
  n1["1. Several workers share a goal or a pause must reach nested workers"]:::start
  n1 --> n2["2. Name one integration owner. Workers report to that owner"]
  n2 -->|"Plan"| n2a["2a. /implement owns acceptance, integration and publication"]:::skill
  n2a --> n3
  n2 -->|"Other work"| n3{"3. Explicit pause, shared safety risk or uncertain impact at any point?"}:::gate
  n3 -->|"Yes"| n3a["3a. Pause and resume"]
  n3a -->|"Authorized and reconciled"| n3
  n3a -->|"Still paused"| n3b["3b. Keep acceptance blocked"]
  n3 -->|"No"| n4["4. Map each result, paths, shared resources and prerequisites. Include generated files, state and callers"]
  n4 -->|"Workers would share an index"| n4a["4a. Use /git-worktrees to isolate their edits"]:::skill
  n4a --> n5
  n4 -->|"Separate indexes or no shared edits"| n5["5. Dispatch and verify assignments"]
  n5 -->|"Pause interrupts work"| n3a
  n5 -->|"Caller stops or no more work can proceed"| n6["6. Give the owner verified changes, evidence and holds. Coordination alone authorizes no commits or publication"]
  n6 --> n7["7. Run /dispatch-and-verify-agent with each group’s acceptance roster including all outstanding children"]:::skill
  n7 -->|"Check or required review missing or failed"| n7a["7a. Keep that group on hold"]
  n7 -->|"Checks and reviews pass"| n8["8. Owner decides whether to accept and integrate each group under the caller's stopping rules"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
```

### Dispatch and verify assignments

```mermaid
flowchart TD
  n1["1. Apply /dispatch-and-verify-agent to every assignment, including nested work. Never start lateral sessions automatically"]:::start
  n1 --> n2{"2. More authorized work within the caller's stopping rules?"}:::gate
  n2 -->|"Yes"| n2a{"2a. Clear scope, prerequisites met and explicit permission for any race?"}:::gate
  n2a -->|"No"| n2a1["2a1. Hold this assignment and its dependents. Continue unrelated work"] --> n2
  n2a -->|"Yes"| n2b{"2b. First attempt or independently confirmed original worker, descendants and subprocesses inactive?"}:::gate
  n2b -->|"No"| n2a1
  n2b -->|"Yes"| n2b1["2b1. Check client slots and check-machine-headroom.py before launch. Recheck before heavy work"]:::hook
  n2b1 --> n2c{"2c. Enough capacity within the shared CPU budget including nested workers?"}:::gate
  n2c -->|"No"| n2c1["2c1. Queue excess work. Recheck dependencies and capacity before retrying"] --> n2
  n2c -->|"Yes"| n2d["2d. Give current capacity and roster to /dispatch-and-verify-agent for the launch check"]:::skill
  n2d -->|"Blocked"| n2a1
  n2d -->|"Passed"| n2e["2e. Register fresh ID and parent. Link retries to the original ID for the same work"]:::state
  n2e --> n2f["2f. Launch independent assignments in parallel. Serialize conflicting edits"]
  n2f --> n2g["2g. Record handles, subprocesses and outcomes in one roster. Log attempts in /scratchpad"]:::skill
  n2g -->|"Launch failed even without a handle"| n2a1
  n2g -->|"Result available"| n2h["2h. Run /dispatch-and-verify-agent independently on each result"]:::skill
  n2h -->|"Missing evidence or failed verification"| n2a1
  n2h -->|"Verified"| n2i["2i. Preserve the result and release work whose prerequisites now pass"]:::state --> n2
  n2 -->|"No"| n3["3. Return verified results and remaining holds to the owner"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  class n1 skill
```

### Pause and resume

```mermaid
flowchart TD
  n1["1. Stop new launches and block acceptance, commits, integration, publication and cleanup"]:::start
  n1 --> n2["2. Tell each worker to stop its own work, all nested workers and all subprocesses"]
  n2 --> n3["3. Check client and process state for every ID, including pending launches and nested workers"]
  n3 --> n4{"4. Any new handles?"}:::gate
  n4 -->|"Yes"| n4a["4a. Send the same stop request to each new handle"] --> n3
  n4 -->|"No"| n5["5. Run /dispatch-and-verify-agent with only paused=true, assignments and observed. Exit 1 holds even an empty roster"]:::skill
  n5 --> n6["6. Preserve edits, checkouts and refs. Hold and report pending launches and unconfirmed stops"]
  n6 --> n7["7. Record reason, statuses and next step in authorized notes or chat when writes are forbidden"]:::state
  n7 -->|"Pending launch or unconfirmed stop"| n7a["7a. Monitor launches and workers for changes"] --> n3
  n7 -->|"All inactive"| n8{"8. Authorized to resume?"}:::gate
  n8 -->|"No"| n8a["8a. Stay paused"]
  n8 -->|"Yes"| n9["9. Reconcile live workers, outputs and remote state. Hold uncertain work and reuse verified results once"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
```

## Pseudo-code

Function names describe what the coordinating agent does.

### Overview

```python
def coordinate(goal):  # 1 ·
    owner = name_one_owner(goal)  # 2 ·
    if goal.has_plan:
        owner = implement  # 2a ·
    while True:
        if pause_requested_or_risk_shared_or_impact_unclear():  # 3 ·
            if not pause_and_resume():  # 3a ·
                return keep_acceptance_blocked()  # 3b ·
            continue
        assignments = map_results_paths_resources_and_dependencies(goal)  # 4 ·
        if would_share_index(assignments):
            use_git_worktrees(assignments)  # 4a ·
        # A pause interrupts any phase and returns control to the pause check.
        if dispatch_and_verify_assignments(assignments) == "interrupted":  # 5 ·
            continue
        report_verified_changes_evidence_and_holds(owner)  # 6 ·
        for group in proposed_groups:
            if not dispatch_and_verify_agent_acceptance(group.acceptance_roster, required_reviews):  # 7 ·
                hold(group)  # 7a ·
                continue
            owner.decide_acceptance_and_integration(group, caller.stopping_rules)  # 8 ·
        return
```

### Dispatch and verify assignments

```python
def dispatch_and_verify_assignments(assignments):
    dispatcher = dispatch_and_verify_agent_for_all_levels(assignments)  # 1 ·
    while caller.allows_more_work() and work_can_proceed():  # 2 ·
        task = next_assignment()
        if not scope_and_dependencies_clear_and_any_race_permitted(task):  # 2a ·
            hold_with_dependents(task)  # 2a1 ·
            continue
        if task.is_retry and not independently_confirm_original_tree_inactive(task):  # 2b ·
            hold_with_dependents(task)  # 2a1 ·
            continue
        capacity = check_slots_and_headroom_before_launch_and_heavy_work()  # 2b1 ·
        if not capacity.fits_shared_cpu_budget_including_descendants():  # 2c ·
            queue_for_recheck(task)  # 2c1 ·
            continue
        if not dispatcher.check_launch(task, capacity, roster):  # 2d ·
            hold_with_dependents(task)  # 2a1 ·
            continue
        roster.register(task.fresh_id, task.parent, task.original_id_for_same_work)  # 2e ·
        launch_in_parallel_unless_edits_conflict(task)  # 2f ·
        for attempt in observed_attempts():
            record_handles_processes_outcomes_and_session_notes(attempt)  # 2g ·
            if attempt.failed_launch:
                hold_with_dependents(attempt.task)  # 2a1 ·
            elif dispatcher.verify_result(attempt):  # 2h ·
                preserve_result_and_release_ready_work(attempt)  # 2i ·
            else:
                hold_with_dependents(attempt.task)  # 2a1 ·
    return verified_results_and_holds()  # 3 ·
```

### Pause and resume

```python
def pause_and_resume():
    freeze_launches_acceptance_commits_integration_publication_and_cleanup()  # 1 ·
    tell_each_worker_to_stop_own_work_descendants_and_processes()  # 2 ·
    while True:
        check_worker_and_process_state_for_all_ids_including_pending_launches()  # 3 ·
        if new_handles():  # 4 ·
            send_same_stop_request_to_each_new_handle()  # 4a ·
            continue
        dispatch_and_verify_agent.check_scope(paused=True, assignments=roster.ids, observed=roster.outcomes)  # 5 ·
        preserve_all_work_and_hold_and_report_pending_launches_and_unconfirmed_stops()  # 6 ·
        record_reason_statuses_and_next_step_in_authorized_notes_or_chat()  # 7 ·
        if all_launches_resolved_and_inactivity_confirmed():
            break
        monitor_launches_and_workers_for_changes()  # 7a ·
    if not authorized_to_resume():  # 8 ·
        return False  # 8a ·
    reconcile_workers_outputs_and_remote_state_and_reuse_only_verified_work_once()  # 9 ·
    return True
```
