---
words-budget: off
lines-budget: off
---

# How address-pr-comments handles PR review threads

The skill keeps your replies when it writes the verdict, groups findings and judges threads automatically. It signs the replies it writes. You resolve threads.

Follow the numbered steps in `SKILL.md` during execution. Match the node IDs below to the comments in the pseudocode.

## Glossary

- **Answered exchange** is an open thread with a final signed reply from your account as its latest comment. [Eligibility rules](../../select-review-threads/SKILL.md)

- A fresh LLM judge performs mandatory **batch review** and focused follow-ups of the addressed findings, committed fixes and exact replies.

- **Checkout** is the local copy of the pull request branch used for verification.

- A **cluster** groups findings that share a fix. Each finding keeps its own evidence.

- **Current exchange** is an open thread whose history still matches the captured comments, so the saved reply answers the intended comment.

- **Mark** is an instruction, note, or question written in the verdict. [Mark grammar](../../../formats/ai-marker.md)

- **Pending reply** is a saved draft held when the thread changes, the verified push fails, or a cited commit is missing on the remote.

- **Pull request** proposes integrating a branch's changes into another branch.

- **Reply draft** is the local Markdown file with exact signed PT-BR replies keyed to threads and source comments.

- **Review thread** is an inline GitHub conversation on a pull request. The skill reads comment bodies only for open threads.

- **Reviewer** is a read-only subagent. Automatic triage and batch review each use a separate, fresh reviewer.

- **Selected reviews** check published changes. You can choose correctness, test quality and refactoring independently. Reviewers only report findings.

- **Thread owner** is the login that opened the thread. The `by` filter matches that login, and `in` matches a path. Matches keep the whole conversation.

- **Verdict finding** records a thread's concern, full comment history, and source identifiers in the run's new Markdown verdict.

- **Verified commit** is the exact commit that passed the checks.

- The **watch allowlist** identifies the threads that `/watch-pr` trusts to authorize fixes. The skill keeps every reply in each selected thread.

## Flowchart

```mermaid
flowchart TD
  n1["1. Validate and fetch open threads"]:::start
  n2["2. Filter threads and save a fresh verdict"]
  n3["3. Turn verdict marks into decisions"]
  n4["4. Apply fixes and recheck repairs"]
  n5["5. Push the verified head and post replies"]
  n6["6. Run selected reviews after publication"]

  n1 -->|"Complete histories"| n2
  n2 -->|"Findings"| n3
  n3 -->|"Selected findings"| n4
  n4 -->|"Verified fixes and replies"| n5
  n5 -->|"Replies processed"| n6

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 1. Validate and fetch open threads

```mermaid
flowchart TD
  n1(["1. Explain that a fresh LLM judge always checks findings, fixes and replies"]):::start
  n2{"2. Automatic mode?"}
  n2a["2a. Select no optional reviews and use defaults without asking"]:::state
  n2b["2b. Ask about checkout, baseline, commands and full-repo checks when applicable"]:::gate
  n2c["2c. Check for new bugs or broken behavior? Default No"]:::gate
  n2d["2d. Check for missing or ineffective tests? Default No"]:::gate
  n2e["2e. Look for simpler code with the same behavior? Default No"]:::gate
  n2f["2f. Ask about watching CI if applicable. Save answers including selected_reviews"]:::state
  n3{"3. Invocation and checkout checks pass?"}
  n4{"4. Called by a watch?"}
  n4a["4a. Run /select-review-threads for trusted threads at the watch head"]:::skill
  n4b["4b. Run /select-review-threads for all eligible threads"]:::skill
  n5{"5. Complete and valid for this scope?"}
  n5a(["5a. Report a failed check or stale selection"])
  n6(["6. Continue with verified histories"])

  n1 --> n2
  n2 -->|"Yes"| n2a --> n3
  n2 -->|"No"| n2b --> n2c --> n2d --> n2e --> n2f --> n3
  n3 -->|"No"| n5a
  n3 -->|"Yes"| n4
  n4 -->|"Yes"| n4a --> n5
  n4 -->|"No"| n4b --> n5
  n5 -->|"Yes"| n6
  n5 -->|"No"| n5a

  classDef gate fill:#fef3c7,stroke:#d97706,color:#111827
  classDef state fill:#f3f4f6,stroke:#6b7280,color:#111827
  classDef skill fill:#dbeafe,stroke:#2563eb,color:#111827
  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 2. Filter threads and save a fresh verdict

```mermaid
flowchart TD
  n1(["1. Read the selection and exclusions"]):::start
  n2{"2. Watch run?"}
  n3["3. Use only verified histories of trusted threads"]
  n4["4. Use all selected thread histories"]
  n5["5. Write a new verdict even if no threads qualify"]:::state
  n6(["6. Continue to marking"])

  n1 --> n2
  n2 -->|"Yes"| n3 --> n5
  n2 -->|"No"| n4 --> n5
  n5 --> n6

  classDef state fill:#f3f4f6,stroke:#6b7280,color:#111827
  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 3. Turn verdict marks into decisions

```mermaid
flowchart TD
  n1(["1. Fresh verdict file"]):::start
  n2{"2. Contains findings?"}
  n3{"3. Automatic mode?"}
  n3a["3a. Ask the developer to confirm when marks are ready"]:::gate
  n3b{"3b. Developer confirmed marks are ready?"}
  n3b1(["3b1. Keep the verdict and pause"])
  n3c["3c. Dispatch reviewer · agent-pinned · serial · background"]:::dispatch
  n4["4. Read developer marks or write reviewer marks"]:::state
  n5{"5. Any selected findings?"}
  n5a(["5a. Report no work"])
  n6["6. Group findings that share a fix. Keep each source finding"]
  n7(["7. Continue to apply and draft"])

  n1 --> n2
  n2 -->|"No"| n5a
  n2 -->|"Yes"| n3
  n3 -->|"No"| n3a --> n3b
  n3b -->|"Yes"| n4
  n3b -->|"No"| n3b1
  n3 -->|"Yes"| n3c --> n4
  n4 --> n5
  n5 -->|"No"| n5a
  n5 -->|"Yes"| n6 --> n7

  classDef gate fill:#fef3c7,stroke:#d97706,color:#111827
  classDef dispatch fill:#ede9fe,stroke:#7c3aed,color:#111827
  classDef state fill:#f3f4f6,stroke:#6b7280,color:#111827
  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 4. Apply fixes and recheck repairs

[Address-verdicts flowchart](../../address-verdicts/SKILL.md)

```mermaid
flowchart TD
  n1(["1. Selected fixes and reply decisions"]):::start
  n2["2. Run /address-verdicts only if there are selected fixes"]:::skill
  n3["3. Gather focused proof and draft signed replies in Markdown"]:::state
  n4["4. Dispatch fresh reviewer for fixes and drafts · agent-pinned · serial · background"]:::dispatch
  n5{"5. After independent confirmation, what does the saved decision permit?"}
  n5a(["5a. Hold publication and report the gap"])
  n6["6. Batch authorized repairs, revise drafts and run focused checks"]
  n7{"7. Do caller checks pass at the reviewed HEAD with current approvals?"}
  n8(["8. Finalize verdict and continue to publication"])

  n1 --> n2 --> n3 --> n4 --> n5
  n5 -->|"Authorized repair"| n6 --> n4
  n5 -->|"Independently verified"| n7
  n7 -->|"Pending runner repairs"| n6
  n5 -->|"Otherwise"| n5a
  n7 -->|"Yes"| n8
  n7 -->|"Failure"| n5a

  classDef skill fill:#dbeafe,stroke:#2563eb,color:#111827
  classDef state fill:#f3f4f6,stroke:#6b7280,color:#111827
  classDef dispatch fill:#ede9fe,stroke:#7c3aed,color:#111827
  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 5. Push the verified head and post replies

```mermaid
flowchart TD
  n1(["1. Final verdict and local draft"]):::start
  n2{"2. Live PR and fix sources unchanged?"}
  n3{"3. New verified commits?"}
  n3a{"3a. Verified batch push succeeds?"}
  n2a(["2a. Report pending replies"])
  n4{"4. More drafted replies?"}
  n4a["4a. Reread the destination thread"]
  n4b{"4b. Open and current, with cited commits on remote?"}
  n4b1["4b1. Post exact draft once"]
  n4b2["4b2. Record delivery, skip or hold"]
  n5{"5. Auto mode?"}
  n6["6. Reread threads to verify completion"]
  n7(["7. Continue to selected reviews"])

  n1 --> n2
  n2 -->|"Yes"| n3
  n2 -->|"No"| n2a
  n3 -->|"Yes"| n3a
  n3 -->|"No"| n4
  n3a -->|"Yes"| n4
  n3a -->|"No"| n2a
  n4 -->|"Yes"| n4a --> n4b
  n4b -->|"Yes"| n4b1 --> n4
  n4b -->|"No"| n4b2 --> n4
  n4 -->|"No"| n5
  n5 -->|"Yes"| n6 --> n7
  n5 -->|"No"| n7

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 6. Run selected reviews after publication

[Review choices](../../../internal-skills/review-fix-diff/SKILL.md)

```mermaid
flowchart TD
  n1(["1. Replies processed"]):::start
  n2{"2. Any selected reviews?"}
  n2a{"2a. Did the batch push fixes?"}
  n2a1[["2a1. Follow the linked review steps with selected_reviews on the pushed range"]]:::skill
  n2a2["2a2. Record results for selected reviews only"]
  n2a3["2a3. Record that selected reviews had no changes to check"]
  n3(["3. Continue to optional merge and watch, then report"])
  n1 --> n2
  n2 -->|"Yes"| n2a
  n2a -->|"Yes"| n2a1 --> n2a2 --> n3
  n2a -->|"No"| n2a3 --> n3
  n2 -->|"No"| n3

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
  classDef skill fill:#dbeafe,stroke:#2563eb,color:#111827
```

## Pseudo-code

Function names describe workflow actions.

```python
def address_pr_comments(pr, filters, auto, in_watch, check_completion):
    if check_completion:
        return read_live_thread_completion(pr, filters, trusted_only=True)
    # 1 · Explain that the batch judge always checks findings, fixes and replies.
    explain_mandatory_batch_judgment()
    options = gather_preflight_inputs(pr, auto, in_watch)
    if auto:  # 2 · Use defaults without asking.
        options.selected_reviews = []  # 2a · No optional reviews
    else:
        # 2b · Ask about the checkout and each applicable check.
        ask_checkout_and_check_questions(options)
        options.selected_reviews = choose_independently(default=False, reviews=[
            "correctness",  # 2c · Bugs and regressions
            "testing",  # 2d · Missing or ineffective tests
            "refactor",  # 2e · Simpler code with the same behavior
        ])
        ask_watch_if_applicable_and_save(options)  # 2f · Save the choices
    validate_invocation_and_checkout(options)  # 3 · Validate preflight
    if in_watch:  # 4 · Watch scope
        selection = select_trusted_threads(pr, filters, options)  # 4a · Trusted only
    else:
        selection = select_review_threads(pr, filters, options)  # 4b · Eligible threads
    if not selection.valid:  # 5 · Verify scope
        return report_failed_selection(selection)  # 5a · Stop
    while True:
        batch = address_selected_batch(pr, selection, options, auto)  # 6 · Verified histories
        completion = refresh_and_verify_threads(pr, filters, options) if auto else None  # 5 · Check auto mode
        if options.selected_reviews:  # 2 · Review only published fixes.
            if batch.pushed_fixes:  # 2a · Check for a published range
                reports = review_fix_diff(batch.base, batch.pushed_head, options.selected_reviews)  # 2a1 · Dispatch
                record_selected_results(reports, options.selected_reviews)  # 2a2 · Save results
            else:
                record_no_changes(options.selected_reviews)  # 2a3 · No changes to check
        if in_watch or not can_continue(completion, batch):
            run_requested_merge_and_enabled_watch(options, batch)
            return report_outcomes(batch, completion)
        selection = completion.selection


def address_selected_batch(pr, selection, options, auto):
    eligible = selection.actionable_threads
    verdict = create_new_verdict(pr, eligible.with_full_history())
    if not verdict.findings:
        return report_no_findings(verdict)

    if auto:
        rulings = reviewer_triage(verdict, options.pr_head)  # 3c · Fresh triage
        require_complete_evidenced_rulings(rulings, verdict)
        write_ruling_marks_and_reply_decisions(verdict, rulings)
    # 3a · Ask for confirmation in manual mode.
    elif not ask_when_marks_are_ready(verdict):  # 3b · Check readiness
        return report_marking_paused(verdict)  # 3b1 · Pause

    selected = read_settled_verdict_decisions(verdict)
    if not selected:
        return report_no_work(verdict)

    clustered_fixes = cluster_selected_fixes(selected, verdict)
    capture_enabled_repo_gate_baseline(options)
    applied = empty_fix_results(options)
    if clustered_fixes:
        applied = apply_exact_verdict_fixes(verdict, clustered_fixes, focused_inputs(options))
    draft = write_signed_reply_draft(verdict, selected, applied)
    while True:
        rows = fresh_reviewer_check_actual_fixes_and_exact_drafts(verdict, selected, applied, draft)  # 4 ·
        review = validate_confirm_once_and_replay(rows)  # 5 ·
        if review.verified_fixes_and_drafts:
            gate = caller_check_verified_head_once_if_enabled(applied, draft, options)  # 7 ·
            if gate.pending_repairs and general_repairs_open(options):
                applied = save_repair_commits_and_attempts(gate)
                refresh_focused_proof_and_exact_drafts(applied, draft)
            if gate.pending_repairs or not gate.clear:
            if not gate.clear:
                return hold_publication(verdict, draft, gate.errors)
            break
        if not review.permits_selected_repairs:
            return hold_publication(verdict, draft, review.errors)  # 5a ·
        applied = correct_exact_authorized_fixes(verdict, applied, review)  # 6 ·
        revise_exact_reply_draft(draft, applied, review)
        run_focused_checks_and_queue_fresh_review(applied, draft, review)
    final = check_final_batch(applied, draft, options)
    if not final.can_publish:
        return hold_publication(verdict, draft, final.errors)
    finalize_settled_verdict_fixes(verdict, final)  # 8 · Finalize

    if not check_live_pr_and_fix_sources(final):
        return report_pending_replies(verdict, draft)  # 2a · Hold stale work
    if final.commits and not push_verified_head_once(final):  # 3a · Push verified fixes
        return report_pending_replies(verdict, draft)
    for reply in draft:
        current = refetch_open_exchange(reply.thread_id)  # 4a · Read live history
        if same_reply_already_exists(current, reply):  # 4b · Check the exchange
            record_already_posted(reply)  # 4b2 · Skip duplicate
        elif differs_from_captured_exchange(current, reply):
            record_pending_reply(reply)
        elif cited_commits_are_on_remote(reply):
            post_exact_draft_body_and_record_result(reply)  # 4b1 · Publish
        else:
            record_pending_reply(reply)

    return record_batch_outcomes(verdict, draft)
```
