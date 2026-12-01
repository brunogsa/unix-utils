---
words-budget: 8192
lines-budget: 1024
---

# How address-pr-comments handles PR review threads

Your latest hand-typed reply can stop a thread from reaching the automatic judge.
If someone replies after you and the thread passes the other filters, your reply
travels with the rest of the conversation. The
[skill instructions](../SKILL.md) govern the workflow.

## Glossary

- **Review thread** is an inline GitHub conversation attached to a diff.
  The fetch also collects top-level PR comments and review summary bodies.

- **`ME`** is the signed-in GitHub login. A hand-typed reply and an AI reply posted
  from that account share the same login. The skill recognizes its own plain or
  automatic signature and its reply trace. The verdict writer recognizes a
  separate `pr-review` footer when naming who raised a finding.
  [Eligibility rules](../references/self-ai-gate.md) ·
  [Verdict writer](../references/fetch-cluster-propose.md#3h-write-the-verdict-file)

- **Thread owner** is the login that opened the thread. The `by` filter matches the
  owner and retains the whole conversation for a matching thread.
  [Ownership rules](../references/by-filter-ownership.md)

- **Verdict finding** is the local entry recording the concern, its source, and
  the latest comment it captured. In an eligible thread opened by someone else,
  the verdict writer quotes the developer’s replies in thread order.

- **Developer mark** is a designation in the local verdict file. `AI!` requests a
  change, `AI` adds a note to weigh, and `AI?` requests an answer. The manual
  marks pass reads marks from that file.
  [Mark grammar](../../address-verdicts/references/mark-grammar.md)

- **Judge ruling** is an automatic decision on an eligible inline thread. `AI!`
  proposes an edit, `none` drafts a reply with evidence, and `AI?` drafts a
  question for the PR author. The judge gets the thread’s comment authors,
  timestamps, and bodies. Its brief gives no separate weight to hand-typed
  replies. [Judge inputs](../references/candidate-and-judge-contracts.md#judge-brief)

- **Cluster** groups findings about the same change. An apply cluster records the
  general rule and the matching sites on lines the PR adds or changes.

- **Reply trace** is a line recording the outcome kind and the URL of the comment
  answered. A **pending reply** is an outcome awaiting a matching trace and still
  eligible for delivery. A later run verifies it before posting.
  [Reply traces and pending replies](../references/reply-posting-and-pending.md)

## Pseudocode

```python
def address_pr_comments(pr, filters, auto, in_watch):
    reject_retired_flags()
    state = create_run_state(pr)
    if auto:
        options = automatic_defaults_requiring_clean_pr_head()
    elif in_watch:
        options = preflight_defaults_without_questions()
    else:
        options = ask_applicable_preflight_questions(pr)
    if in_watch:
        options.watch_ci = False
    state.save(options)
    validate_checkout_and_optional_green_baseline(pr, options)

    me = current_github_login()
    if auto:
        fetched, eligible, candidates, diff = fetch_checked_judge_inputs(pr, filters, me)
        pending_replies = find_pending_replies(pr, fetched)
        rulings = empty_rulings()
        if candidates:
            rulings = judge_and_check_coverage_or_retry_once(candidates, diff)
        clusters = cluster_edits_and_marked_findings(eligible, rulings.edits)
        direct_replies = rulings.evidence_replies + rulings.author_questions
    else:
        fetched = fetch_every_page_or_abort(pr)
        eligible = filter_items(fetched, filters, me)
        pending_replies = find_pending_replies(pr, fetched)
        if eligible.is_empty() and not pending_replies:
            return report_no_work()
        if not eligible.is_empty():
            verdict = write_or_reuse_verdict_with_reply_context(eligible)
            wait_for_developer_marks(verdict)
            fetched = fetch_every_page_or_abort(pr)
            eligible = filter_items(fetched, filters, me)
            pending_replies = find_pending_replies(pr, fetched)
            clusters = cluster_findings_from_verdict_marks(eligible, verdict)
        else:
            clusters = []
        direct_replies = []

    if not (clusters or direct_replies or pending_replies):
        return report_no_work()

    create_cluster_tasks_and_marked_finding_substeps(clusters)
    if not auto:
        settle_marked_questions_and_challenges(clusters)

    plan = build_plan(clusters, direct_replies, pending_replies)
    state.save(plan)
    if plan.apply_clusters:
        capture_optional_repo_green_baseline(options)
        for cluster in plan.apply_clusters:
            check_edit_and_commit_matching_sites(cluster, state)

    targets = collect_every_due_reply(plan)
    first_review = verify_at_committed_head(targets, retry_missing_once=True)
    repair_unsolved_targets_once(first_review)
    gate = run_repo_green_gate_if_enabled_and_commits_exist(options)
    if gate.halted:
        return report_gate_halt()

    verified_sha = pin_verified_head(gate, state, fetched.pr_head)
    verified, held = recheck_affected_targets_once(targets, verified_sha)
    persist_verified_outcomes_and_held_targets(verified, held, verified_sha)

    if current_head() != verified_sha:
        return report_publication_held()
    if state.created_commits and not push_once(verified_sha):
        return report_pending_replies_after_push_failure()

    for reply in verified:
        if new_comment_missing_from_verification(reply):
            hold_reply_for_later(reply)
        else:
            post_and_record_reply_result(reply)

    run_requested_review_tails(options, state)
    merge_into_direct_child_if_requested(pr, state, restrict_to_watched_set=in_watch)
    if options.watch_ci and state.pushed_anything:
        watch_pr_with_same_auto_mode(pr, auto)
    print_summary_and_done_marker(state)


def fetch_checked_judge_inputs(pr, filters, me):
    for _ in range(2):
        fetched = fetch_every_page_or_abort(pr)
        eligible = filter_items(fetched, filters, me)
        candidates = [
            thread for thread in eligible.inline_threads
            if thread.latest_comment.author != me
        ]
        if candidate_id_check_passes(fetched, candidates, filters, me):
            return fetched, eligible, candidates, read_pr_diff(pr)
    abort_before_judging_with_candidate_check_error()


def filter_items(fetched, filters, me):
    kept = []
    for item in fetched.items:
        if item.is_review_guide:
            continue
        if item.is_inline:
            if item.is_resolved and has_skill_signature_or_trace(item):
                continue
            if inline_thread_is_answered(item, me):
                record_already_answered(item)
                continue
        elif has_later_prefixed_reply_from_login(item, me):
            record_already_answered(item)
            continue
        if matches_owner_and_path(item, filters):
            kept.append(item)
    return group_by_source_kind(kept)


def inline_thread_is_answered(thread, me):
    if thread.owner != me:
        return thread.latest_comment.author == me
    return (
        me_replied_to_someone_elses_reply(thread, me)
        or latest_comment_is_traced_skill_reply(thread)
    )
```

The automatic fetch contract excludes threads whose latest comment is from `ME`.
The candidate checker also excludes threads containing a marker from `ME`.
This difference can trigger the fetch retry before the judge runs.
[Fetch contract](../references/candidate-and-judge-contracts.md#fetch-pass-step-3-subagent) ·
[Candidate checker](../../../scripts/check-auto-solve-fetch-candidates.py)

## Flowcharts

### 1. Preflight and fetch every comment page

```mermaid
flowchart TD
  start(["Run address-pr-comments"]):::start
  mode{"Automatic or inside a watch?"}
  defaults["Use mode defaults"]
  interview["Ask applicable preflight questions"]
  checks{"Checkout and requested baseline pass?"}
  fetch["Fetch every page of threads, comments, and reviews"]
  complete{"Fetch complete?"}
  stop(["Stop and report the failed check or PR fetch"])
  eligibility(["Continue to thread eligibility"])

  start --> mode
  mode -->|"Yes"| defaults --> checks
  mode -->|"No"| interview --> checks
  checks -->|"Yes"| fetch --> complete
  checks -->|"No"| stop
  complete -->|"Yes"| eligibility
  complete -->|"No"| stop

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 2. Filter threads and retain reply context

```mermaid
flowchart TD
  start(["Fetched comments in chronological order"]):::start
  gate{"Passes guide and resolved-thread checks?"}
  answered{"Already answered under the login rule?"}
  filters{"Matches owner and path filters?"}
  context["Keep all comments on an eligible thread"]
  dropped["Report as already answered"]
  omitted["Omit item"]
  decision(["Continue to manual marks or automatic rulings"])

  start --> gate
  gate -->|"Yes"| answered
  gate -->|"No"| omitted
  answered -->|"Yes, including a latest reply from ME on a reviewer-owned thread"| dropped
  answered -->|"No"| filters
  filters -->|"Yes"| context --> decision
  filters -->|"No"| omitted

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 3. Turn developer marks or judge rulings into planned work

```mermaid
flowchart TD
  start(["Eligible items and any pending replies"]):::start
  mode{"Automatic mode?"}
  verdict["Write or reuse verdict with developer reply context"]
  marks["Wait for marks, then refetch and cluster"]
  candidates["Build and check inline candidates with comment history"]
  judge["Judge nonempty candidates and check ruling coverage"]
  rulings["Cluster edits and keep evidence replies and author questions"]
  work{"Any clusters or reply work?"}
  stop(["Report no work"])
  plan["Record tasks, settle manual questions, and save plan"]
  apply(["Continue to apply and verify"])

  start --> mode
  mode -->|"No, with eligible items"| verdict --> marks --> work
  mode -->|"No eligible items"| work
  mode -->|"Yes"| candidates --> judge --> rulings --> work
  work -->|"No"| stop
  work -->|"Yes"| plan --> apply

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 4. Verify fixes and replies before pinning the publish commit

```mermaid
flowchart TD
  start(["Saved plan and due replies"]):::start
  apply{"Any apply clusters?"}
  commits["Capture optional baseline, edit matching sites, and commit by cluster"]
  verify["Verify all due replies at committed HEAD, including pending replies"]
  repair["Repair unsolved targets once"]
  gate{"Optional repo-green gate halts?"}
  stop(["Report halt before publication"])
  pin["Pin final SHA and recheck affected targets once"]
  proof["Persist verified outcomes and hold replies without current proof"]
  publish(["Continue to push and reply"])

  start --> apply
  apply -->|"Yes"| commits --> verify
  apply -->|"No, reply-only run"| verify
  verify --> repair --> gate
  gate -->|"Yes"| stop
  gate -->|"No or skipped"| pin --> proof --> publish

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```

### 5. Publish verified work, then report remaining replies

```mermaid
flowchart TD
  start(["Pinned SHA and verified replies"]):::start
  head{"HEAD still matches?"}
  commits{"Run created commits?"}
  push{"Batch push succeeds?"}
  held(["Report publication held and pending replies"])
  replies["Re-read threads, post current verified replies, and record failures"]
  followup["Run requested tails and direct-child merge"]
  watch["Start opted-in CI watch after a push, except inside a watch"]
  report(["Print final summary and done marker"])

  start --> head
  head -->|"No"| held
  head -->|"Yes"| commits
  commits -->|"Yes"| push
  commits -->|"No, reply-only run"| replies
  push -->|"Yes"| replies
  push -->|"No"| held
  replies --> followup --> watch --> report

  classDef start fill:#fef3c7,stroke:#d97706,color:#111827
```
