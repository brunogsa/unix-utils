---
words-budget: off
lines-budget: off
---

# How the coordinator verifies assignments and routes review findings

This diagram is for human readers. [The skill](../SKILL.md) takes precedence if the steps differ. Match each numbered node to its pseudo-code comment within the same phase.

## Glossary

- `--check-scope` makes `check-subagent-dispatch-policy.py` check a proposed launch or verify required outcomes. Only exit 0 permits progress.
  - For launch, set `authorized` from authority and prerequisites and `capacity` from available slots and machine headroom. Compare proposed `writes` with `writes_allowed`.
  - Set `action` to `work` for ordinary tasks. For `race`, `lateral` or `publish`, list explicit grants in top-level `permissions`.
  - For acceptance, mark checked evidence `verified`. Other outcomes include `running`, `failed_launch`, `stopped`, `unconfirmed` and `missing_evidence`. Omit unknown observations.
- Agent-pinned means the role sets the model and effort. Background workers can run in parallel (∥). The coordinator waits for each foreground worker.
- An ID identifies one assignment attempt in dispatch checks or one defect across repairs in review.
- A pending round has saved work that the caller can resume under the same index.
- A sibling runs under the same coordinator as the discovery worker, after that worker releases its slot.

## Flowchart

### Select and validate the assignment

```mermaid
flowchart TD
  n1["1. Read client dispatch rules and verify permissions"]:::start --> n2{"2. Review assignment?"}:::gate
  n2 -->|"No"| n2a["2a. Use /swarm for group coordination and pauses, even with one worker"]:::skill
  n2a --> n2b["2b. Check each launch and replacement, then verify results"]
  n2b -->|"Held"| n2b1["2b1. Preserve work and report the hold"]
  n2b -->|"Verified"| n2c{"2c. Whole harness request, tasklist task or plan task ready for acceptance?"}:::gate
  n2c -->|"No"| n2d["2d. Return verified outputs to the caller"]
  n2c -->|"Yes"| n2e["2e. Select a fresh harness-reviewer for the complete change"]
  n2e --> n3
  n2 -->|"Yes"| n3["3. Apply /proof-standards masking before storage or dispatch<br/>Load /reviewer-standards and pin assignment and revision"]:::skill
  n3 --> n4["4. Replay saved approvals read-only with review-state.py from file or stdin"]:::hook
  n4 -->|"Invalid or uncertain"| n4a["4a. Stop for reconciliation"]
  n4 -->|"New assignment or pending"| n5["5. Under lock, check trusted history and current limits before saving or resuming"]:::state
  n5 --> n6["6. Collect evidence"]
  n4 -->|"Finished round"| n7["7. Act on saved decision"]
  n6 --> n7
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Check each launch and replacement, then verify results

[Swarm coordination and pauses](../../swarm/SKILL.md)

```mermaid
flowchart TD
  n1["1. Verify caller, role, scope and prerequisites<br/>Reserve owner and child slots within machine capacity"]:::start
  n1 --> n2{"2. check-subagent-dispatch-policy.py --check-scope<br/>All prior attempts, observed outcomes, fresh launch ID and applicable grants"}:::hook
  n2 -->|"Exit 1"| n2a["2a. Preserve work and report the hold"]
  n2 -->|"Other error"| n2b["2b. Correct inputs or restore the check before retrying"]
  n2 -->|"Exit 0"| n3["3. Register the ID before launch<br/>Keep every attempt for launch and pause checks"]:::state
  n3 --> n4["4. Assign specialist scope, evidence and child limits<br/>agent-pinned · serial or ∥ · background"]:::dispatch
  n4 --> n5{"5. Launch failed, turn cap reached or 16 minutes of silence across the worker and descendants?"}:::gate
  n5 -->|"Yes"| n5a["5a. Request stops for the worker, descendants and subprocesses"]
  n5a --> n5b{"5b. Independently confirmed worker, descendants, subprocesses and pending launches inactive, even without handles?"}:::gate
  n5b -->|"No or uncertain"| n2a
  n5b -->|"Yes"| n5c["5c. Link retry scope outside JSON<br/>Transfer stopped owner's task and history to one replacement"]:::state
  n5c -->|"Recheck with fresh ID and full history"| n1
  n5 -->|"Result"| n6["6. Check claims, evidence and writes against scope<br/>Recheck findings independently"]
  n6 --> n7["7. Acceptance only: independently verify replacements cover failed scope exactly once<br/>Retain descendants unless separately replaced"]
  n7 --> n8{"8. --check-scope with paused=false, required assignments including descendants and known observed outcomes<br/>Omit launch and permissions"}:::hook
  n8 -->|"Exit 1 or missing evidence, permissions violated or reviews outstanding"| n2a
  n8 -->|"Other error"| n2b
  n8 -->|"Exit 0 with checked evidence and required approvals"| n9["9. Return verified results to the owner"]
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Collect evidence

```mermaid
flowchart TD
  n1["1. Resume missing work for the pinned round"]:::start --> n2["2. Fresh specialists verify assigned scope · agent-pinned · ∥ · background"]:::dispatch
  n2 --> n2a["2a. Reuse valid receipts or seek authorized reproduction<br/>Record observations, limits and gaps"]
  n2a --> n3["3. Save masked submissions separately from rulings and confirm worker release"]:::state
  n3 --> n4{"4. Outstanding IDs after matching claims, severity and other pinned inputs?"}:::gate
  n4 -->|"Yes"| n4a["4a. Fresh sibling reviewer · agent-pinned · serial · foreground<br/>Judge defect and severity only"]:::dispatch
  n4a --> n4b["4b. Release judge and check one supported ruling per ID on claim and severity"]
  n4b -->|"Incomplete or disputed"| n4b1["4b1. Hold for evidence or independent resolution before merge"]:::state
  n4b -->|"Complete"| n5{"5. Missing specialist sign-off?"}:::gate
  n4 -->|"No"| n5
  n5 -->|"Yes"| n5a["5a. Fresh specialist · agent-pinned · serial · foreground<br/>Recheck repairs and effects within unchanged scope"]:::dispatch
  n5a --> n6["6. Link failed checks to confirmed findings<br/>Save current results with review-state.py"]:::state
  n5 -->|"No"| n6
  n6 --> n7["7. Send only confirmed findings, severity, evidence or limits, pending IDs, paths and decision fields"]
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Act on the saved decision

```mermaid
flowchart TD
  n1["1. Read review-state.py decision<br/>Aim for two automatic rounds, maximum four"]:::start --> n2{"2. Result?"}:::gate
  n2 -->|"Pass"| n2a["2a. Carry approval through integration for unchanged scope, patch and valid evidence"]
  n2a -->|"Coverage gap"| n2a1["2a1. Rerun invalidated checks and review uncovered changes, including conflict resolutions"]
  n2 -->|"Other block or single review"| n2b["2b. Report gaps and resolve only within existing authority"]
  n2 -->|"Pending"| n2c["2c. Resume missing evidence in place"]
  n2 -->|"Automatic failure at round four or beyond"| n2d["2d. Report defects, attempts and evidence<br/>Hold task and dependents for user approval<br/>Continue independent work"]:::state
  n2 -->|"Fail"| n3{"3. Can review again?"}:::gate
  n3 -->|"No"| n2b
  n3 -->|"Yes"| n4{"4. Action per open ID?"}:::gate
  n4 -->|"Challenge after first stall"| n4a["4a. Save revised diagnosis and fixer's choice, then replay before repair"]:::state
  n4 -->|"Recovery after second stall"| n4b["4b. Record handoff and continue independent work"]:::state
  n4 -->|"Investigate"| n4h{"4h. Prior worker finished and authorized investigation claimed?"}:::gate
  n4h -->|"Yes, revision still approved"| n4d["4d. Send a fresh read-only investigator"]:::dispatch
  n4h -->|"No or unknown"| n4b
  n4d --> n4e["4e. Confirm cause independently, save fixer's new authorized choice and replay"]:::state
  n4e --> n4
  n4 -->|"Reserve repair"| n4f{"4f. Won the final repair reservation and rechecked approval?"}:::gate
  n4f -->|"Yes"| n4c
  n4f -->|"No"| n4b
  n4 -->|"Repair"| n4c["4c. Fixer justifies repairs, honors accepted or reserved choices · agent-pinned · serial · foreground"]:::dispatch
  n4c -->|"Save choices with measured revision and validate assignment"| n1
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names describe the coordinator's actions. Each phase uses its own diagram IDs.

```python
# Select and validate the assignment
read_client_rules_and_check_permissions()  # 1
if not review_requested():  # 2
    assignments = coordinate_work_and_pauses_with_swarm()  # 2a
    outputs = check_launches_replacements_and_results(assignments)  # 2b
    if held(outputs):
        return preserve_work_and_report_hold()  # 2b1
    if not whole_harness_request_or_task_ready(outputs):  # 2c
        return outputs  # 2d
    select_fresh_harness_reviewer_for_complete_change(outputs)  # 2e
apply_proof_masking_before_storage_and_dispatch()  # 3
load_reviewer_standards_and_pin_assignment()  # 3
decision = replay_saved_history_read_only_from_file_or_stdin()  # 4
if invalid_or_uncertain(decision):
    return reconcile_before_action()  # 4a
if decision.result == "pending":
    check_trusted_history_and_current_limits_under_lock_then_save_or_resume()  # 5
    decision = collect_evidence()  # 6
return act_on_saved_decision(decision)  # 7

def check_launches_replacements_and_results(assignments):
    for attempt in bounded_attempts(assignments):  # 1
        verify_caller_role_scope_prerequisites_and_reserve_capacity(attempt)  # 1
        status = check_scope(paused=False, assignments=all_attempts, observed=known_outcomes,  # 2
                             launch=fresh_launch(attempt), permissions=applicable_grants)  # 2
        if status == 1:
            return preserve_work_and_report_hold()  # 2a
        if status != 0:
            return correct_inputs_or_restore_check_before_retry()  # 2b
        register_id_in_launch_and_pause_history(attempt)  # 3
        result = launch_and_supervise_specialist_with_limits(attempt)  # 4
        if launch_failed_or_turn_cap_or_group_silent_for_16_minutes(result):  # 5
            request_stop_for_worker_descendants_and_subprocesses(attempt)  # 5a
            if not independently_confirm_inactivity_including_pending_launches_without_handles(attempt):  # 5b
                return preserve_work_and_report_hold()  # 2a
            link_smaller_retry_and_transfer_stopped_owner_history_once(attempt)  # 5c
            continue
        verify_scope_writes_evidence_and_recheck_findings(result)  # 6
    required = substitute_independently_verified_scope_once_and_keep_unreplaced_descendants(assignments)  # 7
    status = check_scope(paused=False, assignments=required, observed=known_outcomes_for(required))  # 8
    if status == 1 or evidence_missing_or_writes_prohibited_or_reviews_outstanding():
        return preserve_work_and_report_hold()  # 2a
    if status != 0:
        return correct_inputs_or_restore_check_before_retry()  # 2b
    return verified_results(required)  # 9

def collect_evidence():
    resume_missing_steps()  # 1
    workers = dispatch_missing_specialists_in_parallel(pending_round.reviewers)  # 2
    reuse_receipts_or_seek_authorized_reproduction_and_record_limits(workers)  # 2a
    save_masked_submissions_separately_and_confirm_release(workers)  # 3
    ids = preview_dispatch().judge_ids
    if outstanding_after_matching_claim_severity_and_pinned_inputs(ids):  # 4
        batch = dispatch_fresh_sibling_reviewer_for_defects_and_severity(instructions=applicable_rules, evidence=pinned_excerpts_by_id(ids))  # 4a
        if not release_judge_and_verify_one_claim_and_severity_ruling_per_id(batch):  # 4b
            return hold_for_proof_or_independent_resolution_before_merge()  # 4b1
    if missing_sign_off():  # 5
        request_sign_off_on_selected_repairs_and_effects_for_unchanged_scope_with_full_diff_as_context()  # 5a
    decision = save_checks_with_confirmed_findings()  # 6
    findings = confirmed_only_with_severity_and_new_evidence_or_limits()  # 7
    send_to_owner(findings, pending_ids, artifact_paths, required_fields(decision))  # 7
    return decision

def act_on_saved_decision(decision):
    read_saved_decision_targeting_two_automatic_rounds(decision)  # 1
    match decision.result:  # 2
        case "pass":
            if same_scope_patch_and_valid_evidence_at_integration():
                return carry_approval_forward()  # 2a
            return rerun_invalidated_checks_and_review_uncovered_changes()  # 2a1
        case "blocked" if automatic_failure_at_four_or_more(decision):
            report_defects_attempts_and_evidence()  # 2d
            hold_task_and_dependents_until_explicit_user_approval()  # 2d
            return continue_independent_work()  # 2d
        case "blocked":
            return report_and_resolve_gaps_within_authority()  # 2b
        case "pending":
            return resume_same_round()  # 2c
    if report_only() or not decision.can_review:  # 3
        return report_and_resolve_gaps_within_authority()  # 2b
    for defect, action in decision.actions.items():  # 4
        if action == "challenge":
            save_first_stall_diagnosis_and_fixer_choice_then_replay(defect)  # 4a
        if action == "recovery":
            save_second_stall_handoff_and_continue_independent_work(defect)  # 4b
        if action in {"investigate", "reserve_repair"} and not worker_returned_and_approved(defect):  # 4h
            continue
        if action == "investigate" and claim_investigation(defect) and approval_current():
            evidence = investigate_independently(defect)  # 4d
            action = confirm_cause_save_authorized_fixer_choice_and_replay(defect, evidence)  # 4e
        if action == "reserve_repair" and claim_final_repair(defect) and approval_current():  # 4f
            include_final_repair(defect)
    if authorized_repairs():
        fixer_justifies_choices_and_applies_batch_honoring_accepted_or_reserved_approaches()  # 4c
        return save_choices_pin_revision_and_validate_assignment()  # 4c
```
