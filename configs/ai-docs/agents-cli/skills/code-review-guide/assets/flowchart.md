---
words-budget: 2048
lines-budget: 512
---

# Code review guide flow

Prepare, verify, and post a Brazilian Portuguese review guide for one pull request head. The [owning skill](../SKILL.md) defines the workflow. Numbered comments in the pseudo-code match the label IDs in the flowchart.

## Glossary

- **PR (pull request)** compares a head branch with its target base. The **snapshot** pins the diff and metadata to the head commit. **SHA** is the Git commit ID.

- **Stack** is a chain of pull requests built on one another. Parent PRs supply bases and child PRs build on the current head.

- **Reminder** is a tasklist entry that keeps a step visible through compaction, when the session condenses earlier context.

- **Writer and verifier** are separate agents. The writer drafts and revises the guide. The verifier checks its claims against the pinned commit.

- **`--metrics`** names the metrics input. By default the guide uses the newest matching verdict in the current working directory (CWD), if newer than head.

- **`--intent-dir`** reuses fetched business-goal sources. Without it, the skill builds a manifest and calls the shared fetcher.

- **Intent coverage gap** means a source could not be read or the available sources leave the business need unverified.

- **`--risk-tier-file`** supplies the risk tier and concern to validate against the guide's head. An unsuccessful re-rating falls back to **Alto** (High).

- **PT-BR** is Brazilian Portuguese. **Camada 1** is the first layer checked by the verifier.

- **`{EST1}` and `{EST2}`** are reading-time placeholders in the writer's copy. Stamping replaces them in the copy to post.

- **Stamp and check results** use exit 0 for success and exit 1 for correctable errors. Guide check exit 4 means the Mermaid command-line tool is missing.

- **Issue comment** is a top-level pull request comment. Readback compares the stored and sent body lengths to catch truncation.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  reminders["Seed reminders"]:::start
  snapshot["Resolve the pull request snapshot"]
  context["Collect stack, intent, and risk context before writing"]
  checks["Stamp and check the writer's output"]
  publish["Verify against the head commit and post the snapshot"]
  stopped(["Report the blocker"])

  reminders --> snapshot
  snapshot -->|"Snapshot ready"| context
  snapshot -->|"Snapshot unavailable"| stopped
  context -->|"Writer returns a draft"| checks
  context -->|"Local preparation fails"| stopped
  checks -->|"Checks pass"| publish
  checks -->|"First correctable failure: revise draft"| checks
  checks -->|"Checks cannot continue"| stopped
  publish -->|"Verifier requests correction once"| checks

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Seed reminders

Seed the reminders upfront so all six steps survive compaction.

~~~mermaid
flowchart TD
  n1(["1. Invoke /code-review-guide"]):::start
  subgraph n2["2. Seed reminders upfront so the steps survive compaction"]
    n2a["2a. Add [Reminder] for Step 1 · Resolve the snapshot"]:::state
    n2b["2b. Add [Reminder] for Step 2 · Walk the stack"]:::state
    n2c["2c. Add [Reminder] for Step 3 · Write the guide"]:::state
    n2d["2d. Add [Reminder] for Step 4 · Check the stamped copy"]:::state
    n2e["2e. Add [Reminder] for Step 5 · Verify in fresh context"]:::state
    n2f["2f. Add [Reminder] for Step 6 · Post the guide"]:::state
  end

  n1 --> n2a
  n2a --> n2b --> n2c --> n2d --> n2e --> n2f

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Resolve the pull request snapshot

Use the prepared tasklist before looking up the snapshot.

~~~mermaid
flowchart TD
  n3["3. Step 1 · Resolve PR and repository from input or CWD"]
  n4{"4. Repository resolved?"}
  n4a["4a. Stop and ask for a PR URL or owner/repo reference"]
  n5{"5. Matching clone available?"}
  n5a["5a. Clone the repository without blobs into the run directory"]
  n6["6. Fetch head and base, then record snapshot metadata and diff"]:::state
  n7{"7. Snapshot resolved and head found?"}
  n7a["7a. Stop with the snapshot error"]
  n8["8. Resolve metrics input"]

  n3 --> n4
  n4 -->|"No"| n4a
  n4 -->|"Yes"| n5
  n5 -->|"No"| n5a --> n6
  n5 -->|"Yes"| n6
  n6 --> n7
  n7 -->|"No"| n7a
  n7 -->|"Yes"| n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Collect stack, intent, and risk context before writing

Use the snapshot and metrics from the previous phase. Both stack walks cap at 10 levels.
When the saved tier cannot be reused, [review-risk](../../review-risk/SKILL.md) rates the current head.

~~~mermaid
flowchart TD
  n9(["9. Take the resolved snapshot and metrics"]):::start
  n10["10. Step 2 · Walk child pull requests"]
  n11{"11. Base differs from the default branch?"}
  n11a["11a. Walk parent pull requests, preferring open then most recent"]
  n12{"12. Stack has a parent or a child?"}
  n12a["12a. Write the ordered stack with this pull request marked"]:::state
  n13["13. Collect business-goal sources through the supplied directory or shared fetcher"]:::state
  n14{"14. Intent directory unreadable or local preparation failed?"}
  n14a["14a. Stop with the local error and relevant path"]
  n14b["14b. Use available intent and record any coverage gaps"]:::state
  n15["15. Reuse a valid risk receipt or call /review-risk for this head"]:::skill
  n16["16. Read the reviewed commit stamp and list unreviewed commits"]
  n17{"17. Commit history read failed?"}
  n17a["17a. Report the harness failure and stop"]
  n18[["18. Step 3 · Dispatch general-purpose writer (opus high · serial · foreground)"]]:::dispatch

  n9 --> n10 --> n11
  n11 -->|"Yes"| n11a --> n12
  n11 -->|"No"| n12
  n12 -->|"Yes"| n12a --> n13
  n12 -->|"No"| n13
  n13 --> n14
  n14 -->|"Yes"| n14a
  n14 -->|"No"| n14b --> n15 --> n16 --> n17
  n17 -->|"Yes"| n17a
  n17 -->|"No"| n18

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Stamp and check the writer's output

Stamp before routing on check results. The same counter covers all check rounds, including the round after verification.

~~~mermaid
flowchart TD
  n19(["19. Take guide.md from the writer or its last correction"]):::start
  n20["20. Step 4 · Stamp a copy, check it, and report both exits"]:::hook
  n21{"21. Stamp exit?"}
  n21a{"21a. Second failed round?"}
  n21a1["21a1. Stop without posting and show the last errors and draft path"]
  n21a2["21a2. Send stamp stderr to the writer"]
  n21b["21b. Stop and show stamp.txt"]
  n22{"22. Guide check exit?"}
  n22a{"22a. Second failed round?"}
  n22a1[["22a1. Dispatch mermaid-fixer for diagram violations (agent-pinned · serial · foreground)"]]:::dispatch
  n22a2["22a2. Send the remaining violation lines verbatim to the writer"]
  n22b["22b. Stop with the Mermaid CLI installation command"]
  n22c["22c. Stop and show check.txt"]
  n23["23. Continue with the stamped guide"]

  n19 --> n20 --> n21
  n21 -->|"0"| n22
  n21 -->|"1"| n21a
  n21 -->|"Other"| n21b
  n21a -->|"Yes"| n21a1
  n21a -->|"No"| n21a2 --> n20
  n22 -->|"0"| n23
  n22 -->|"1"| n22a
  n22a -->|"Yes"| n21a1
  n22a -->|"No"| n22a1 --> n22a2 --> n20
  n22 -->|"4"| n22b
  n22 -->|"Other"| n22c

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Verify against the head commit and post the snapshot

The verifier runs once. A correction returns to the stamping phase before posting.

~~~mermaid
flowchart TD
  n24(["24. Take the stamped guide after a clean check"]):::start
  n25{"25. Verifier already ran?"}
  n26[["26. Step 5 · Dispatch general-purpose verifier (opus high · serial · foreground)"]]:::dispatch
  n27{"27. Verifier found mismatches?"}
  n27a["27a. Send evidence to the writer and return to stamping"]
  n28["28. Step 6 · Post the wrapped snapshot as a new issue comment"]:::state
  n29{"29. Re-fetched body length matches the sent body length?"}
  n29a["29a. Report both lengths and the URL without reposting"]
  n29b["29b. Print the comment URL"]
  n30["30. Report goal source, metrics used, check rounds, and mismatch count"]

  n24 --> n25
  n25 -->|"No"| n26 --> n27
  n25 -->|"Yes"| n28
  n27 -->|"Yes"| n27a
  n27 -->|"No"| n28
  n28 --> n29
  n29 -->|"No"| n29a --> n30
  n29 -->|"Yes"| n29b --> n30

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments refer to diagram nodes.

~~~python
def code_review_guide(args):                                          # 1 ·
    # 2 · Seed one reminder for each step so compaction keeps all six.
    add_reminder("Resolve the snapshot")                             # 2a · Step 1
    add_reminder("Walk the stack")                                   # 2b · Step 2
    add_reminder("Write the guide")                                  # 2c · Step 3
    add_reminder("Check the stamped copy")                           # 2d · Step 4
    add_reminder("Verify in fresh context")                           # 2e · Step 5
    add_reminder("Post the guide")                                   # 2f · Step 6
    pr, repo = resolve_pr_and_repo(args.pr)                           # 3 · Step 1
    if not repo:                                                     # 4 ·
        return stop_with_missing_repository()                        # 4a ·
    clone = matching_clone(repo)                                     # 5 ·
    if not clone:
        clone = clone_without_blobs(repo)                             # 5a ·
    snapshot = prepare_snapshot(pr, repo, clone)                      # 6 ·
    if snapshot.failed or not snapshot.head_found:                   # 7 ·
        return stop(snapshot.error)                                  # 7a ·
    metrics = resolve_metrics(args.metrics, snapshot)                # 8 ·
    writer = write_review_guide(snapshot, args, metrics)
    if writer:
        verify_and_post(snapshot, writer)


def write_review_guide(snapshot, args, metrics):                      # 9 ·
    children = walk_children(snapshot, max_levels=10)                 # 10 · Step 2
    parents = []
    if snapshot.base != snapshot.default_branch:                      # 11 ·
        parents = walk_parents(snapshot, max_levels=10)                # 11a ·
    stack = None
    if children or parents:                                          # 12 ·
        stack = write_ordered_stack(snapshot, parents, children)      # 12a ·
    intent = collect_intent_sources(args.intent_dir, parents)         # 13 ·
    if intent.fatal:                                                 # 14 ·
        return stop_with_intent_path(intent)                         # 14a ·
    record_coverage_gaps_and_keep_available_intent(intent)            # 14b ·
    risk = validate_or_rerate_risk(args.risk_tier_file, snapshot)      # 15 ·
    head_coverage = reviewed_commit_and_unreviewed_log(snapshot)      # 16 ·
    if head_coverage.read_failed:                                     # 17 ·
        return stop_with_harness_failure(head_coverage)               # 17a ·
    return dispatch_writer_and_wait(                                  # 18 · Step 3
        snapshot, stack, intent, risk, metrics, head_coverage
    )


def stamp_and_check(writer, rounds):                                  # 19 ·
    while True:
        stamp, check = stamp_check_and_print_exit_codes(writer)      # 20 · Step 4
        match stamp.code:                                             # 21 ·
            case 1:
                if rounds.second_failure():                          # 21a ·
                    return stop_with_errors_and_draft(stamp)         # 21a1 ·
                send_writer_stamp_errors(writer, stamp)              # 21a2 ·
                continue
            case 0:
                pass
            case _:
                return stop_with_stamp_log(stamp)                    # 21b ·

        match check.code:                                             # 22 ·
            case 0:
                return check.stamped_guide                           # 23 ·
            case 1:
                if rounds.second_failure():                          # 22a ·
                    return stop_with_errors_and_draft(check)         # 21a1 ·
                dispatch_mermaid_fixer_and_wait(check)               # 22a1 ·
                send_writer_other_violations(writer, check)          # 22a2 ·
            case 4:
                return stop_with_mermaid_cli_install_command()      # 22b ·
            case _:
                return stop_with_check_log(check)                    # 22c ·


def verify_and_post(snapshot, writer):                                 # 24 ·
    rounds = shared_failure_counter()
    verified = False
    mismatches = []
    while stamped := stamp_and_check(writer, rounds):
        if verified:                                                  # 25 ·
            break
        mismatches = dispatch_verifier_and_wait(snapshot, stamped)   # 26 · Step 5
        verified = True
        if not mismatches:                                           # 27 ·
            break
        send_writer_mismatches(writer, mismatches)                    # 27a ·
    if not stamped:
        return
    comment = post_new_wrapped_issue_comment(stamped)                # 28 · Step 6
    if stored_length(comment) != sent_length(comment):               # 29 ·
        report_both_lengths_and_url(comment)                         # 29a ·
    else:
        print_comment_url(comment)                                   # 29b ·
    report_goal_source_metrics_rounds_and_mismatches(                 # 30 ·
        writer, rounds, mismatches
    )
~~~
