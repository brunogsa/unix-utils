---
words-budget: off
lines-budget: off
---

# How address-pr-comments handles PR review threads

A hand-typed reply stays in the conversation used for the verdict, clustering,
and automatic judgment. You close a thread by resolving it. The skill records
its own answers with a signature. The numbered steps in `SKILL.md` govern
execution.

## Glossary

- **Answered exchange** is an open thread with a final signed reply from your account as its latest comment. [Eligibility rules](../../select-review-threads/SKILL.md)

- **Batch review** is one pass over addressed findings, committed fixes, and exact replies. `--skip-batch-judge` skips this pass while preserving ordinary checks.

- **Checkout** is the local copy of the pull request branch used for verification.

- **Cluster** groups findings that share a fix. The apply handoff keeps each finding and its evidence.

- **Current exchange** is an open thread whose history still matches the captured comments, so the saved reply answers the intended comment.

- **Mark** is an instruction, note, or question written in the verdict. [Mark grammar](../../parse-ai-markers/SKILL.md)

- **Pending reply** is a saved draft held when the thread changes, the verified push fails, or a cited commit is missing on the remote.

- **Pull request** proposes integrating a branch's changes into another branch.

- **Reply draft** is the local Markdown file with exact signed PT-BR replies keyed to threads and source comments.

- **Review thread** is an inline GitHub conversation on a pull request. The skill reads comment bodies only for open threads.

- **Reviewer** is a fresh, read-only subagent used for automatic triage and the combined fix and reply review.

- **Thread owner** is the login that opened the thread. The `by` filter matches that login, and `in` matches a path. Matches keep the whole conversation.

- **Verdict finding** records a thread's concern, full comment history, and source identifiers in the run's new Markdown verdict.

- **Verified commit** is the specific commit that passed verification.

- **Watch allowlist** lists the eligible thread IDs that `/watch-pr` trusts to drive fixes. It preserves every reply in each selected thread.

## Flowchart

```mermaid
flowchart TD
  n1["1. Validate and fetch open threads"]:::start
  n2["2. Filter threads and save a fresh verdict"]
  n3["3. Turn verdict marks into decisions"]
  n4["4. Apply fixes and review the draft once"]
  n5["5. Push the verified head and post replies"]
  n6["6. Verify which threads still need an answer"]

  n1 -->|"Complete histories"| n2
  n2 -->|"Findings"| n3
  n3 -->|"Selected fixes or replies"| n4
  n4 -->|"Proved fixes and replies"| n5
  n5 -->|"Auto mode"| n6

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 1. Validate and fetch open threads

```mermaid
flowchart TD
  n1(["1. Run address-pr-comments"]):::start
  n2{"2. Invocation and checkout checks pass?"}
  n3{"3. Called by a watch?"}
  n4["4. Request a verified selection from select-review-threads"]
  n4a["4a. Request a trusted selection for the watch head"]
  n5{"5. Complete and valid for this scope?"}
  n5a(["5a. Report a failed check or stale selection"])
  n6(["6. Continue with verified histories"])

  n1 --> n2
  n2 -->|"Yes"| n3
  n2 -->|"No"| n5a
  n3 -->|"Yes"| n4a --> n5
  n3 -->|"No"| n4 --> n5
  n5 -->|"Yes"| n6
  n5 -->|"No"| n5a

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 2. Filter threads and save a fresh verdict

```mermaid
flowchart TD
  n1(["1. Read the selection and exclusions"]):::start
  n2{"2. Watch run?"}
  n3["3. Consume the verified trusted subset"]
  n4["4. Consume all selected histories"]
  n5["5. Create a fresh verdict, including when empty"]:::state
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
  n3a["3a. Ask the developer to signal when marks are ready"]:::gate
  n3b{"3b. Developer confirmed marks are ready?"}
  n3b1(["3b1. Keep the verdict and pause"])
  n3c["3c. Dispatch reviewer · agent-pinned · serial · background"]:::dispatch
  n4["4. Read developer marks or write reviewer marks"]:::state
  n5{"5. Any selected fixes or replies?"}
  n5a(["5a. Report no work"])
  n6["6. Group shared fixes, retaining each source finding"]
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

### 4. Apply fixes and review the draft once

[Address-verdicts flowchart](../../address-verdicts/SKILL.md)

```mermaid
flowchart TD
  n1(["1. Selected fixes and reply decisions"]):::start
  n2["2. Run /address-verdicts on selected fixes"]:::skill
  n3["3. Run the enabled repo gate and draft signed replies in Markdown"]:::state
  n4{"4. Batch review enabled?"}
  n4a["4a. Dispatch reviewer once · agent-pinned · serial · background"]:::dispatch
  n4b["4b. Apply any required corrections and run focused checks"]
  n5{"5. Final checks pass?"}
  n5a(["5a. Hold publication and report the gap"])
  n6(["6. Finalize verdict and continue to publication"])

  n1 --> n2 --> n3 --> n4
  n4 -->|"Yes"| n4a --> n4b --> n5
  n4 -->|"No"| n5
  n5 -->|"Yes"| n6
  n5 -->|"No"| n5a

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
  n4a["4a. Re-read the destination thread"]
  n4b{"4b. Open and current, with cited commits on remote?"}
  n4b1["4b1. Post exact draft once"]
  n4b2["4b2. Record delivery, skip or hold"]
  n5{"5. Auto mode?"}
  n6["6. Verify fresh thread completion"]
  n7(["7. Run enabled follow-up and report outcomes"])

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

### 6. Run optional reviews after publication

[Shared review flowchart](../../prepare-review-context/SKILL.md)

```mermaid
flowchart TD
  n1(["1. Replies processed"]) --> n2{"2. Review tails enabled?"}
  n2 -->|"Yes"| n3[["3. Call /review-fix-diff"]]:::skill
  n2 -->|"No"| n4(["4. Continue to optional follow-up and report"])
  n3 --> n4

  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
```

## Pseudo-code

Function names describe workflow actions.

```python
def address_pr_comments(pr, filters, auto, in_watch, skip_batch_judge, check_completion):
    if check_completion:
        return read_live_thread_completion(pr, filters, trusted_only=True)
    options = preflight(pr, auto, in_watch)
    selection = select_review_threads(pr, filters, options, trusted_only=in_watch)
    while True:
        batch = address_selected_batch(pr, selection, options, auto, skip_batch_judge)
        completion = refresh_and_verify_threads(pr, filters, options) if auto else None
        if in_watch or not can_continue(completion, batch):
            run_enabled_follow_up(options, batch)
            return report_outcomes(batch, completion)
        selection = completion.selection


def address_selected_batch(pr, selection, options, auto, skip_batch_judge):
    eligible = selection.actionable_threads
    verdict = create_new_verdict(pr, eligible.with_full_history())
    if not verdict.findings:
        return report_no_findings(verdict)

    if auto:
        rulings = reviewer_triage(verdict, options.pr_head)
        require_complete_evidenced_rulings(rulings, verdict)
        write_ruling_marks_and_reply_decisions(verdict, rulings)
    elif not ask_when_marks_are_ready(verdict):
        return report_marking_paused(verdict)

    selected = read_settled_verdict_decisions(verdict)
    if not selected:
        return report_no_work(verdict)

    clustered_fixes = cluster_selected_fixes(selected, verdict)
    capture_enabled_repo_gate_baseline(options)
    applied = empty_fix_results(options)
    if clustered_fixes:
        applied = apply_exact_verdict_fixes(verdict, clustered_fixes, options)
    applied = run_enabled_repo_gate(options, applied)
    draft = write_signed_reply_draft(verdict, selected, applied)
    if not skip_batch_judge:
        review = reviewer_check_batch_once(verdict, applied, draft)
        if not review.valid:
            return hold_publication(verdict, draft, review.errors)
        if review.corrections:
            applied = correct_exact_verdict_fixes_once(verdict, applied, review)
            revise_exact_reply_draft(draft, applied, review)
            prove_corrections_with_focused_checks(applied, draft, review)

    final = check_final_batch(applied, draft, options)
    finalize_settled_verdict_fixes(verdict, final)
    if not final.can_publish:
        return hold_publication(verdict, draft, final.errors)

    if not check_live_pr_and_fix_sources(final):
        return report_pending_replies(verdict, draft)
    if final.commits and not push_verified_head_once(final):
        return report_pending_replies(verdict, draft)
    for reply in draft:
        current = refetch_open_exchange(reply.thread_id)
        if same_reply_already_exists(current, reply):
            record_already_posted(reply)
        elif differs_from_captured_exchange(current, reply):
            record_pending_reply(reply)
        elif cited_commits_are_on_remote(reply):
            post_exact_draft_body_and_record_result(reply)
        else:
            record_pending_reply(reply)

    # 6.1 to 6.4 · Run the enabled report-only tails over the batch range.
    if options.review_tails:
        call_review_common_tails(options.start_commit, final)
    return record_batch_outcomes(verdict, draft)
```
