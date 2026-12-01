---
words-budget: 2048
lines-budget: 512
---

# How address-pr-comments handles PR review threads

Your latest hand-typed reply can stop a thread from reaching the automatic judge. If someone replies later and the thread passes the other filters, your reply travels with the conversation. The [skill instructions](../SKILL.md) govern the workflow. Pseudo-code comments match the diagram node IDs.

## Glossary

- **Review thread** is an inline GitHub conversation on a diff. The fetch also collects top-level comments and review summaries.

- **`ME`** is the signed-in GitHub login. Hand-typed replies and replies posted by the skill share the login. The skill identifies its own replies by signature and trace. [Eligibility rules](../references/self-ai-gate.md).

- **Thread owner** is the login that opened an inline thread or authored a top-level item. A matching owner keeps the whole conversation. [Ownership rules](../references/by-filter-ownership.md).

- **Verdict finding** records the concern, source, and latest captured comment. It quotes eligible developer replies in order.

- **`pr-review` footer** identifies who raised a finding. [Verdict writer](../references/fetch-cluster-propose.md#3h-write-the-verdict-file).

- **Developer mark** is a designation in the local verdict. `AI!` requests a fix, `AI` supplies a note, and `AI?` asks for an answer. [Mark grammar](../../address-verdicts/references/mark-grammar.md).

- **Judge ruling** is `AI!` to edit, `none` to reply with evidence, or `AI?` to ask the PR author. The judge reads the complete comment history. [Judge inputs](../references/candidate-and-judge-contracts.md#judge-brief).

- **Cluster** groups related findings. An apply cluster records the general rule and matching sites on lines the PR adds or changes.

- **Reply trace** identifies the outcome and the comment answered. A **pending reply** lacks a matching trace and awaits verification in a later run. [Posting rules](../references/reply-posting-and-pending.md).

- **PR and CI** mean pull request and continuous integration. The CI watch can run after a successful push when requested.

- **`--auto`** lets the judge make rulings without approval and requires a clean checkout at the PR head. `--auto-solve` and `--no-ask` are retired.

- **`--in-watch`** means `watch-pr` started the run. It uses defaults, suppresses a new watch, and limits requested direct-child merges to the watched set.

- **`by` and `in`** respectively filter by owner login and file or directory. Omitting a filter leaves that dimension unrestricted.

- **Repo-green gate** checks the branch after repairs when enabled. `HALT` holds publication. `GREEN` and `GREEN-WITH-EXCEPTIONS` allow it to proceed.

- **HEAD and SHA** identify the checked-out commit and its Git object hash. Verification pins a SHA so publishing uses the checked commit.

## Flowchart

### 1. Validate the invocation and fetch the PR discussion

```mermaid
flowchart TD
  n1(["1. Run address-pr-comments"]):::start --> n2{"2. PR number present and flags valid?"}
  n2 -->|"No"| n2a(["2a. Stop with the invocation error"])
  n2 -->|"Yes"| n3["3. Create scratchpad run state"]:::state
  n3 --> n4{"4. Automatic or inside a watch?"}
  n4 -->|"Yes"| n4a["4a. Use mode defaults and suppress nested watches"]
  n4 -->|"No"| n4b["4b. Step 0 · Ask applicable preflight questions"]:::gate
  n4a --> n5["5. Save preflight choices"]:::state
  n4b --> n5
  n5 --> n6{"6. Step 1 · Checkout and requested baseline pass?"}
  n6 -->|"No"| n6a(["6a. Stop with the failed check and suggested fix"])
  n6 -->|"Yes"| n7["7. Step 2 · Resolve repository and signed-in GitHub login"]
  n7 --> n8["8. Step 3 · Fetch every comment page (general-purpose · sonnet/high · serial)"]:::dispatch
  n8 --> n9{"9. Fetch complete?"}
  n9 -->|"No"| n9a(["9a. Stop and report the failed PR fetch"])
  n9 -->|"Yes"| n10(["10. Continue to thread eligibility"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 2. Filter items and retain complete thread context

```mermaid
flowchart TD
  n11(["11. Fetched comments in chronological order"]):::start --> n12{"12. Passes guide and resolved-thread checks?"}
  n12 -->|"No"| n12a["12a. Omit item"]
  n12 -->|"Yes"| n13{"13. Already answered under the login rule?"}
  n13 -->|"Yes"| n13a["13a. Record as already answered"]
  n13 -->|"No"| n14{"14. Matches owner and path filters?"}
  n14 -->|"No"| n12a
  n14 -->|"Yes"| n14a["14a. Retain all comments on the eligible thread"]
  n12a --> n15{"15. Any items left to filter?"}
  n13a --> n15
  n14a --> n15
  n15 -->|"Yes"| n12
  n15 -->|"No"| n16(["16. Continue to manual marks or automatic rulings"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 3. Turn marks or judge rulings into eligible work

```mermaid
flowchart TD
  n17(["17. Eligible items and any pending replies"]):::start --> n18{"18. Automatic mode?"}
  n18 -->|"No, eligible items exist"| n18a["18a. Step 3 · Write or reuse the verdict with reply context"]:::state
  n18a --> n18b["18b. Wait for the developer's marks"]:::gate
  n18b --> n18c["18c. Refetch and cluster marks (general-purpose · sonnet/high · serial · background)"]:::dispatch
  n18c --> n19{"19. Any clusters or reply work?"}
  n18 -->|"No eligible items"| n19
  n18 -->|"Yes"| n18d["18d. Step 3 · Check automatic candidates, retrying the fetch once"]:::hook
  n18d -->|"Coverage fails twice"| n18d1(["18d1. Stop before editing or posting"])
  n18d -->|"Candidates present"| n18d2["18d2. Judge candidates (code-reviewer · agent-pinned · serial · foreground)"]:::dispatch
  n18d -->|"No candidates"| n18d3["18d3. Cluster edits (general-purpose · sonnet/high · serial · foreground) and retain direct replies"]:::dispatch
  n18d2 -->|"Coverage passes"| n18d3
  n18d2 -->|"Coverage fails twice"| n18d1
  n18d3 --> n19
  n19 -->|"No"| n19a(["19a. Report no work"])
  n19 -->|"Yes"| n20(["20. Continue to tasklist and plan"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 4. Plan clusters and verify every reply before publication

```mermaid
flowchart TD
  n21(["21. Clusters and due replies"]):::start --> n22["22. Step 4 · Add one task per cluster and one sub-step per marked finding"]:::state
  n22 --> n23{"23. Manual marks to settle?"}
  n23 -->|"Yes"| n23a["23a. Step 5 · Settle marked questions and challenges"]
  n23a --> n24["24. Step 6 · Save the plan and drafted replies"]:::state
  n23 -->|"No"| n24
  n24 --> n25{"25. Any apply clusters?"}
  n25 -->|"Yes"| n25a["25a. Step 7 · Capture optional baseline, edit matching sites, and commit by cluster"]
  n25a --> n26["26. Verify all due replies (general-purpose · opus · one per batch)"]:::dispatch
  n25 -->|"No"| n26
  n26 --> n27["27. Retry missing verification once and repair unsolved targets once"]
  n27 --> n28{"28. Optional repo-green gate halts?"}
  n28 -->|"Yes"| n28a(["28a. Report halt before publication"])
  n28 -->|"No or skipped"| n29["29. Pin final SHA and recheck affected targets once"]
  n29 --> n30["30. Persist verified outcomes and hold replies without current proof"]:::state
  n30 --> n31(["31. Continue to push and reply"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 5. Push the verified commit, deliver replies, and report

```mermaid
flowchart TD
  n32(["32. Pinned SHA and verified replies"]):::start --> n33{"33. Step 8 · HEAD still matches?"}
  n33 -->|"No"| n33a(["33a. Report held publication and pending replies"])
  n33 -->|"Yes"| n34{"34. Run created commits?"}
  n34 -->|"Yes"| n34a{"34a. Batch push succeeds?"}
  n34a -->|"No"| n33a
  n34a -->|"Yes"| n35["35. Step 9 · Re-read source comments and post only still-current verified replies"]
  n34 -->|"No, reply-only run"| n35
  n35 --> n36["36. Record traces, posting failures, and held replies"]:::state
  n36 --> n37["37. Run requested tails and direct-child merge"]
  n37 --> n38["38. Start opted-in CI watch after a push, except inside a watch"]:::skill
  n38 --> n39(["39. Step 10 · Print final summary and done marker"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

The automatic fetch contract excludes threads whose latest comment is from `ME`. The candidate checker also excludes threads containing a marker from `ME`. That difference can trigger the fetch retry before judging. [Fetch contract](../references/candidate-and-judge-contracts.md#fetch-pass-step-3-subagent) · [Candidate checker](../../../scripts/check-auto-solve-fetch-candidates.py).

The fetch worker runs in the foreground under `--auto` and in the background otherwise. A failed judge coverage check retries once. The automatic cluster pass also runs when there are no judge candidates, so it can pick up existing marks. [Automatic run instructions](../references/auto-solve-judge.md).

## Pseudo-code

Function names stand for orchestrator actions. Numbered comments match flowchart nodes.

```python
def address_pr_comments(pr, filters, auto, in_watch):              # 1 ·
    if not invocation_valid(pr):                                  # 2 ·
        return stop_with_invocation_error()                        # 2a ·
    state = create_scratchpad_run_state(pr)                        # 3 ·
    if auto or in_watch:                                           # 4 ·
        options = mode_defaults(auto, in_watch)                     # 4a ·
    else:
        options = ask_applicable_preflight_questions(pr)           # 4b · Step 0
    state.save(options)                                            # 5 ·
    if not check_checkout_and_optional_baseline(pr, options):      # 6 · Step 1
        return report_failed_check_and_suggest_fix()               # 6a ·
    repo, me = resolve_repository_and_signed_in_login()            # 7 · Step 2
    fetched = dispatch_fetch_agent(repo, pr, me)                     # 8 · Step 3
    if not fetched.complete:                                       # 9 ·
        return report_failed_fetch(pr)                             # 9a ·
    eligible = filter_items(fetched, filters, me)                    # 10 ·

    pending = find_pending_replies(pr, fetched)                      # 17 ·
    clusters, replies = [], []
    if auto:                                                       # 18 ·
        try:
            fetched, eligible, candidates, diff = check_candidates_or_refetch_once(
                pr, fetched, eligible, filters, me
            )                                                       # 18d · Step 3
            rulings = empty_rulings()
            if candidates:
                rulings = judge_and_check_coverage_or_retry_once(candidates, diff)  # 18d2 ·
        except CoverageFailure:
            return stop_with_coverage_error()                      # 18d1 ·
        pending = find_pending_replies(pr, fetched)
        clusters, replies = cluster_edits_and_keep_direct_replies(eligible, rulings)  # 18d3 ·
    elif eligible:
        verdict = write_or_reuse_verdict_with_reply_context(eligible)  # 18a · Step 3
        wait_for_marks(verdict)                                    # 18b ·
        fetched, eligible, pending = refetch_and_filter(pr, filters, me)
        clusters = cluster_findings_from_verdict_marks(eligible, verdict)  # 18c ·

    if not (clusters or replies or pending):                       # 19 ·
        return report_no_work()                                    # 19a ·
    prepare_delivery(pr, state, fetched, clusters, replies, pending, options, auto, in_watch)  # 20 ·


def filter_items(fetched, filters, me):
    kept = []
    chronological_items = fetched.chronological_items             # 11 ·
    for item in chronological_items:                              # 15 ·
        if item.is_review_guide or resolved_with_skill_reply(item):  # 12 ·
            continue                                               # 12a ·
        if already_answered_under_login_rule(item, me):             # 13 ·
            record_already_answered(item)                          # 13a ·
            continue
        if not matches_owner_and_path(item, filters):              # 14 ·
            continue                                               # 12a ·
        kept.append(item.with_all_replies())                        # 14a ·
    return group_by_source_kind(kept)                              # 16 ·


def already_answered_under_login_rule(item, me):
    if not item.is_inline:
        return has_later_prefixed_reply_from_login(item, me)
    if item.owner != me:
        return item.latest_comment.author == me
    return (
        me_replied_to_someone_elses_reply(item, me)
        or latest_comment_is_traced_skill_reply(item)
    )


def prepare_delivery(pr, state, fetched, clusters, replies, pending, options, auto, in_watch):
    work = clusters, replies, pending                              # 21 ·
    create_cluster_tasks_and_marked_finding_substeps(clusters)       # 22 · Step 4
    if not auto and clusters:                                      # 23 ·
        settle_marked_questions_and_challenges(clusters)            # 23a · Step 5
    plan = build_plan_and_draft_missing_replies(work)                # 24 · Step 6
    state.save(plan)
    if plan.apply_clusters:                                       # 25 ·
        capture_optional_repo_green_baseline(options)              # 25a · Step 7
        for cluster in plan.apply_clusters:
            check_edit_and_commit_matching_sites(cluster, state)

    targets = collect_every_due_reply(plan)
    checked = verify_at_committed_head(targets, fetched.pr_head)    # 26 ·
    checked = retry_missing_verification_once(checked)              # 27 ·
    repair_unsolved_targets_once(checked)
    gate = run_repo_green_gate_if_enabled_with_commits(options)
    if gate.halted:                                               # 28 ·
        return report_gate_halt()                                  # 28a ·

    verified_sha = pin_verified_head(gate, state, fetched.pr_head)  # 29 ·
    verified, held = recheck_affected_targets_once(targets, verified_sha)
    persist_verified_outcomes_and_held_targets(verified, held, verified_sha)  # 30 ·
    publish_and_report(pr, state, verified_sha, verified, options, auto, in_watch)  # 31 ·


def publish_and_report(pr, state, verified_sha, verified, options, auto, in_watch):
    publication = verified_sha, verified                           # 32 ·
    if current_head() != verified_sha:                            # 33 · Step 8
        return report_publication_held_and_pending_replies()       # 33a ·
    if state.created_commits:                                     # 34 ·
        if not push_once_with_verified_commit_refspec(verified_sha):  # 34a ·
            return report_publication_held_and_pending_replies()   # 33a ·

    for reply in publication[1]:                                  # 35 · Step 9
        if new_comment_missing_from_verification(reply):
            hold_reply_for_later(reply)                           # 36 ·
        else:
            post_and_record_reply_result(reply)                    # 36 ·

    run_requested_tails_and_merge(pr, options, state, restrict_to_watched_set=in_watch)  # 37 ·
    if options.watch_ci and state.pushed_anything and not in_watch:  # 38 ·
        watch_pr_with_same_auto_mode(pr, auto)
    print_summary_and_done_marker(state)                           # 39 · Step 10
```
