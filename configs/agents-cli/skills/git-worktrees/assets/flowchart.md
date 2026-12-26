---
words-budget: off
lines-budget: off
---

# Manage isolated Git worktrees

This guide shows human readers which checkouts the coordinator can remove. The [skill](../SKILL.md) takes precedence. Compare each diagram's numbered nodes with the matching pseudo-code comments to check that both views cover the same steps.

## Glossary

- **Accepted tip** is the exact commit the owner approved for integration or publication.
- **Detached check** uses a checkout at a fixed commit without a branch.
- **Disposable worktree** is a checkout with its own Git index and a verified ownership record for one run and item.
- **PR** means pull request. Its branch survives checkout removal.
- **Receipt** records a planned reproducible output's run, relative path and SHA-256 digest.
- **Slot** reserves one of 128 managed checkouts per shared repository across sessions. It grants no worker capacity.
- **Vacant** means Git and the filesystem confirm absence while the same owner retains the slot.

## Flowchart

### Overall flow

For plans, [implement](../../implement/SKILL.md) owns scheduling, readiness, acceptance, integration and publication. [Swarm](../../swarm/SKILL.md) coordinates workers and verifies stops.

```mermaid
flowchart TD
  n1["1. The caller requests one isolated checkout or inputs for an existing checkout"]:::start
  n1 -->|"Caller owns the checkout"| n1a["1a. Provision an existing checkout"]
  n1 -->|"Disposable item, even when only one is ready"| n2["2. Reserve and verify the worktree"]
  n2 -->|"Ready"| n3["3. Hand off the checkout and delegate checks"]
  n3 -->|"Work complete"| n4["4. Clean up each eligible checkout"]
  n1 -->|"Resume, pause, conflict, refusal or uncertainty at any stage"| n1b["1b. Recover the same run"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Provision an existing checkout

```mermaid
flowchart TD
  n1["1. Verify original root, destination registration and required relative paths"]:::start
  n1 --> n2["2. Use tracked inputs at the selected commit. Check other sources outside .worktrees/"]
  n2 --> n3{"3. Missing input, unsafe path, changed link or conflicting destination?"}:::gate
  n3 -->|"Yes"| n3a["3a. Preserve existing contents, report conflicts and missing inputs, and hold dispatch"]
  n3 -->|"No"| n4["4. Link requested inputs by absolute path. Copy only explicitly authorized environment files privately"]:::state
  n4 --> n5["5. Return destination without adopting, dispatching, merging or removing it"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Reserve and verify the worktree

```mermaid
flowchart TD
  n1["1. Validate run and item IDs, base commit, checkout kind and peak helper count"]:::start
  n1 --> n2["2. worktree-lifecycle.py reserves the whole group under the shared repository lock"]:::hook
  n2 -->|"Queued, even on exit zero"| n2a["2a. Queue everything. Never delete for space or fall back to the main checkout"]
  n2 -->|"Reserved"| n3["3. Save ordered slots. Reject collisions and redirects. Verify the primary checkout ignores /.worktrees/"]:::state
  n3 --> n4["4. Record owner, destination and receipts. Create under .worktrees/ at the verified base"]:::state
  n4 --> n5["5. Link only requested primary dependencies. Inspect identity, registration, branch, starting commit and links"]:::hook

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Hand off the checkout and delegate checks

```mermaid
flowchart TD
  n1["1. Return verified path and branch for recording before dispatch. Keep caches outside"]:::start
  n1 --> n2["2. Give /swarm the isolated assignment. Limit checks and scans to this checkout"]:::skill
  n2 --> n3{"3. Another detached check?"}:::gate
  n3 -->|"Yes"| n3a["3a. Delegate run, item and a distinct helper slot per process. Standalone checks reserve independently"]
  n3a --> n3b["3b. reserved_checkout.py checks a fixed commit in a vacant slot and verifies removal"]:::hook
  n3b -->|"Delegated slot vacant or standalone slot released"| n3
  n3 -->|"No"| n4["4. Reconcile vacant and unused helper slots to release them before the item"]:::hook

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Clean up each eligible checkout

```mermaid
flowchart TD
  n1["1. Require /swarm to confirm all writers stopped. Keep exclusive control"]:::skill
  n1 --> n2["2. Require /implement or the owner to confirm acceptance and required integration or publication"]:::skill
  n2 --> n3["3. Verify task integration, matching local and live PR tips, or unchanged detached commit"]:::hook
  n3 --> n4["4. Recheck ownership, identity, registration, inactivity, Git state and all files without following links"]:::hook
  n4 -->|"No edits, unknown files, evidence or changed links. Outputs match receipts"| n5["5. Remove without force. Verify absence on disk and in Git"]:::state
  n5 --> n6["6. Recheck integration before deleting unchanged temporary task branches only. Report slot release"]:::state

  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Recover the same run

```mermaid
flowchart TD
  n1["1. Preserve remaining files, refs and reservations. Report path, branch, reason and pending step"]:::start
  n1 -->|"Authorized resume"| n2["2. Match owner and slot. Recheck workers, files, registration and refs. Skip verified completions"]
  n2 -->|"Pause or uncertainty remains"| n2a["2a. Keep the slot counted. Never sweep other runs"]
  n2 -->|"Creation interrupted or slot unused"| n2b["2b. Reconcile at the original base or confirm absence before releasing or retaining vacancy"]:::hook
  n2 -->|"Cleanup interrupted"| n2c["2c. Recheck acceptance and inactivity. Resume recorded cleanup with the original arguments"]:::hook
  n2b -->|"Verified"| n3["3. Report verified results and capacity changes to the caller for readiness checks"]
  n2c -->|"Verified"| n3
  n2b -->|"Refused"| n1
  n2c -->|"Refused"| n1

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names describe what the coordinator does. This pseudo-code does not run.

### Overall flow

```python
def manage(request):  # 1 ·
    try:
        if request.caller_owned:
            return provision_existing(request)  # 1a ·
        if request.resuming:
            return recover_same_run(request)  # 1b ·
        checkout = reserve_and_verify(request)  # 2 ·
        if checkout.queued:
            return checkout
        hand_off_and_delegate(checkout)  # 3 ·
        return clean_up(checkout)  # 4 ·
    except (Pause, Conflict, Refusal, Uncertainty):
        return recover_same_run(request)  # 1b ·
```

### Provision an existing checkout

```python
def provision_existing(request):
    verify_roots_registration_and_relative_paths(request)  # 1 ·
    inputs = check_tracked_inputs_and_sources_outside_managed_trees(request)  # 2 ·
    if inputs.missing_or_unsafe_or_conflicting:  # 3 ·
        return preserve_report_and_hold(inputs)  # 3a ·
    link_requested_inputs_and_privately_copy_authorized_environment_files(inputs)  # 4 ·
    return request.destination  # 5 ·
```

### Reserve and verify the worktree

```python
def reserve_and_verify(request):
    validate_owner_base_kind_and_peak_helper_count(request)  # 1 ·
    group = reserve_all_under_shared_lock(request)  # 2 ·
    if group.queued:
        return queue_whole_request(request)  # 2a ·
    record_slots_and_verify_paths_and_exclusion(group)  # 3 ·
    checkout = record_intent_and_create_at_verified_base(group)  # 4 ·
    return provision_required_dependencies_and_inspect(checkout)  # 5 ·
```

### Hand off the checkout and delegate checks

```python
def hand_off_and_delegate(checkout):
    return_path_and_branch_for_recording_and_route_caches_outside(checkout)  # 1 ·
    coordinate_with_swarm_in_selected_checkout(checkout)  # 2 ·
    while more_detached_checks():  # 3 ·
        slot = delegate_distinct_helper_slot_or_reserve_standalone()  # 3a ·
        run_detached_check_and_verify_vacancy_or_release(slot)  # 3b ·
    reconcile_and_release_unused_and_vacant_helper_slots(checkout)  # 4 ·
```

### Clean up each eligible checkout

```python
def clean_up(checkout):
    with exclusive_control_and_verified_worker_stops(checkout):  # 1 ·
        tip = require_acceptance_and_integration_or_publication(checkout)  # 2 ·
        verify_destination_or_detached_base(checkout, tip)  # 3 ·
        verify_idle_owner_registration_refs_and_all_contents_without_following_links(checkout)  # 4 ·
        remove_without_force_and_confirm_absence(checkout)  # 5 ·
        return delete_only_reverified_temporary_task_branch_and_report_release(checkout)  # 6 ·
```

### Recover the same run

```python
def recover_same_run(request):
    preserve_and_report_path_branch_reason_and_pending_step(request)  # 1 ·
    if not authorized_to_resume():
        return
    pending = verify_owner_workers_files_registration_and_refs_skip_completed(request)  # 2 ·
    if paused_or_uncertain():
        return keep_reservations()  # 2a ·
    try:
        if pending.creation_or_unused_slot:
            reconcile_base_or_confirm_absence(pending)  # 2b ·
        if pending.cleanup:
            recheck_acceptance_and_stops_then_resume_original_cleanup(pending)  # 2c ·
    except Refusal:
        return preserve_and_report_path_branch_reason_and_pending_step(request)  # 1 ·
    return report_results_and_capacity_for_readiness_check()  # 3 ·
```
