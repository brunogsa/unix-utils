---
words-budget: 2048
---

# GitHub pull request review flow

Review an isolated pull request snapshot and prepare draft findings for the reviewer. The [owning skill](../SKILL.md) defines the workflow. Numbered comments in the pseudo-code match the label IDs in the flowchart.

## Glossary

- **Pull request (PR)** supplies the head commit to review and the base branch to compare against.

- **Re-review** uses the previous local verdict's `Reviewed commit: <sha>` stamp.
  The clone restores the prior verdict for this PR. An already reviewed head can have a new context finding.

- **`--auto --report-only`** runs the quality gate unattended and publishes a verdict for review. This PR-review run performs no fixes or planned-test writes.

- **`--base-ref`, `--intent-dir`, and `--risk-tier-file`** pass the comparison branch, fetched issue context, and risk assessment to the quality gate.

- **Intent sources** include the PR description, linked tickets, and any needed follow-up.
  Failed fetches get one retry. Quality-gate adds one Important context finding when an expected
  source is unavailable or the available sources cannot establish the need.

- **`--metrics`** attaches metrics to the review guide. PR review omits it because the guide starts with the engine.

- **Pending review** is a GitHub draft. The reviewer decides which comments to edit, remove, or submit.

- **Scout, Side, and Harness** are findings routed by where their fix belongs. Personal tooling findings go in the local run report.

- **PT-BR** is Brazilian Portuguese, the language used in the GitHub comments.

- **Snapshot and exact head**. The isolated checkout captures the pull request's precise head commit, base, and lines eligible for GitHub comments.

- **Quality gate and review guide**. The gate checks proof and reports findings. The guide posts a separate comment explaining how to review the same commit and can collect its own metrics.

- **Review verdict and posted receipts**. The verdict records findings and their publication status. A receipt identifies a GitHub comment already posted for a finding and prevents duplicate publication.

- **Commentable and off-diff lines**. GitHub accepts inline comments only where the diff allows them. An off-diff finding is attached to the first commentable line and names its actual location.

- **Per-PR lock**. Prevents two sessions from publishing the same pull request's review at once. A stale lock is recoverable after its owner is inactive.

- **Done marker**. Signals successful publication and includes the GitHub pending-review ID.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  snapshot["Prepare the pull request snapshot"]:::start
  assess["Run the quality gate and decide whether to post the guide"]
  publish["Publish the pending review and hand it to the reviewer"]
  stopped(["Report why the review stopped"])
  reviewed(["Finish without a new pending review"])

  snapshot -->|"Open pull request and usable snapshot"| assess
  snapshot -->|"Closed, merged, or required preparation fails"| stopped
  assess -->|"New verdict"| publish
  assess -->|"Same reviewed head, post missing guide if needed"| reviewed
  publish -->|"Local report or GitHub write fails"| stopped

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Prepare the pull request snapshot

The clone isolates the working tree. The cloned code stays unexecuted. Verification reads the pull request's continuous integration results.

Exact head, base, and local snapshot preparation are required. A partial set of intent sources can still inform the review. [Intent fetch and context finding](../references/intent-and-context-finding.md)

When the risk rating fails or is missing or out of range, store High and report the failure locally. [/review-risk](../../review-risk/SKILL.md)

~~~mermaid
flowchart TD
  n1(["1. Invoke /pr-review with a GitHub pull request URL"]):::start
  n2{"2. Pull request closed or merged?"}:::gate
  n2a["2a. Print the pull request state and stop"]
  n3{"3. Prior review found?"}
  n3a["3a. Announce a re-review"]
  n4["4. Clone PR head and capture metadata and commentable lines"]:::state
  n5["5. Fetch intent, retry each failed source once, and judge the need"]
  n6{"6. Required metadata or local preparation failed?"}
  n6a["6a. Report the blocking snapshot or preparation failure"]
  n7["7. Keep available intent, source failures, and broken references"]:::state
  n7a{"7a. Expected source unavailable or intent missing?"}
  n7b["7b. Pass facts for one Important context finding to quality-gate"]:::state
  n8["8. Fetch the PR base and unshallow the clone"]:::hook
  n9["9. Call /review-risk and save the result by head commit"]:::skill
  n10["10. Name the clone branch and restore the previous verdict on re-review"]:::state
  n11["11. Continue to the quality gate and review guide"]

  n1 --> n2
  n2 -->|"Yes"| n2a
  n2 -->|"No"| n3
  n3 -->|"Yes"| n3a --> n4
  n3 -->|"No"| n4
  n4 --> n5 --> n8 --> n6
  n6 -->|"Yes"| n6a
  n6 -->|"No"| n7 --> n7a
  n7a -->|"Yes"| n7b --> n9
  n7a -->|"No"| n9
  n9 --> n10 --> n11

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Run the quality gate and decide whether to post the guide

On a re-review, check the prior verdict stamp before starting the guide. Reuse an existing guide for the same head and let a new verdict proceed to posting. If the gate says the head is already reviewed, stop inline publishing after its message.

Called skills · [/quality-gate](../../quality-gate/assets/flowchart.md), [/code-review-guide](../../code-review-guide/assets/flowchart.md).

~~~mermaid
flowchart TD
  n12(["12. Start review of the prepared snapshot"]):::start
  n13{"13. Same reviewed head with no new intent or pending work?"}
  n13a["13a. /quality-gate with the existing guide for this head"]:::skill
  n13b{"13b. Guide for this head already posted?"}
  n13b1["13b1. Print already reviewed and stop"]
  n13b2["13b2. /code-review-guide for the missing snapshot"]:::skill
  n13c{"13c. Guide for this head already posted?"}
  n14["14. /quality-gate · this session · ∥"]:::skill
  n14g["14g. /code-review-guide · this session · ∥"]:::skill
  n15{"15. Gate says this head was already reviewed?"}
  n15a["15a. Stop inline publishing after the reviewed-head message"]
  n16["16. Print the new verdict path and continue to inline publishing"]:::state

  n12 --> n13
  n13 -->|"Yes"| n13b
  n13b -->|"Yes"| n13b1
  n13b -->|"No"| n13b2
  n13 -->|"No"| n13c
  n13c -->|"Yes"| n13a --> n15
  n13c -->|"No"| n14 --> n15
  n13c -->|"No"| n14g
  n15 -->|"Yes"| n15a
  n15 -->|"No"| n16

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Publish the pending review and hand it to the reviewer

The guide posts its own collapsed comment. Inline publishing follows the [GitHub emitter](../../code-review-pipeline/references/wave5-emit-github.md).

Tag issues already on the default branch as `[Pre-Existing]`. Anchor off-diff findings at the first commentable line and name their actual location.

Raise one finding for missing verification evidence at every risk tier on a code review. Post the Important context finding from quality-gate at the first commentable line, and keep existing duplicate suppression for an open context thread. Include context and broken-reference findings in the top-level review body if no lines accept comments.

~~~mermaid
flowchart TD
  n17(["17. Take the new verdict and the intent findings"]):::start
  n18["18. Record local-only findings and keep actionable PR findings"]:::state
  n19{"19. Local report written successfully?"}
  n19a["19a. Print the local findings and exit nonzero"]
  n20{"20. Acquire the per-PR lock and recover stale locks"}:::gate
  n21["21. Reconcile existing comments and posted receipts from the previous verdict"]:::state
  n22["22. Post checked PT-BR findings in a new or existing pending review"]
  n23["23. Record posted status for each finding in the verdict"]:::state
  n24{"24. Any GitHub write failed?"}
  n24a["24a. Record each failed write, release the lock, and exit nonzero"]:::state
  n25["25. Release the lock and print review results and guide URL"]
  n26["26. Print the done marker with the review ID"]
  n27{"27. Reviewer edits or submits the pending review on GitHub"}:::gate

  n17 --> n18 --> n19
  n19 -->|"No"| n19a
  n19 -->|"Yes"| n20 --> n21 --> n22 --> n23 --> n24
  n24 -->|"Yes"| n24a
  n24 -->|"No"| n25 --> n26 --> n27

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
def pr_review(pr_url):                                                # 1 ·
    if closed_or_merged(pr_url):                                      # 2 ·
        return print_abort_state()                                   # 2a ·
    is_rereview = prior_review_found(pr_url)                          # 3 ·
    if is_rereview:
        announce_rereview()                                          # 3a ·
    snapshot = clone_pr_head_with_commentable_lines(pr_url)           # 4 ·
    intent = fetch_intent_retrying_each_failed_source_once(snapshot)  # 5 ·
    base = fetch_and_unshallow_base(snapshot)                         # 8 ·
    if required_metadata_or_preparation_failed(snapshot, base, intent): # 6 ·
        return report_required_preparation_failure()                 # 6a ·
    intent_context = collect_usable_intent_and_diagnostics(intent)    # 7 ·
    if intent.expected_source_unavailable or not intent.established:  # 7a ·
        include_important_context_finding_inputs(intent_context)      # 7b ·
    risk_file = rate_and_record_risk(snapshot)                         # 9 ·
    name_branch_and_restore_prior_verdict(snapshot, is_rereview)      # 10 ·
    verdict, guide = run_review(snapshot, intent_context, risk_file)  # 11 ·
    if verdict:
        publish_pending(snapshot, verdict, intent.broken_references, guide)


def run_review(snapshot, intent, risk_file):                          # 12 ·
    if reviewed_head_has_no_new_intent_or_pending_work(snapshot, intent): # 13 ·
        if guide_already_posted_for_head(snapshot):                   # 13b ·
            return print_already_reviewed(snapshot)                  # 13b1 ·
        return None, run_review_guide(snapshot, intent, risk_file)    # 13b2 ·
    if guide_already_posted_for_head(snapshot):                       # 13c ·
        gate = run_quality_gate(snapshot, intent, risk_file)          # 13a ·
        guide = reuse_review_guide(snapshot)
    else:
        gate = start_quality_gate(snapshot, intent, risk_file)       # 14 ·
        guide = start_review_guide(snapshot, intent, risk_file)       # 14g ·
    if gate.head_already_reviewed():                                 # 15 ·
        return None, guide                                           # 15a ·
    return print_verdict_path(gate.wait()), guide                     # 16 ·


def publish_pending(snapshot, verdict, broken_references, guide):    # 17 ·
    local, inline = route_by_fix_location(verdict, broken_references)  # 18 ·
    if verdict.reviewed_code:
        add_missing_evidence_finding_if_needed(inline)
    if not write_local_run_report(local):                            # 19 ·
        return print_local_findings_and_exit(local)                  # 19a ·
    with per_pull_request_lock(snapshot, stale_minutes=30):           # 20 ·
        batch = skip_existing_and_previously_posted(inline)          # 21 ·
        outcome = emit_github_pending_pt_br(snapshot, batch)         # 22 ·
        # Body check, one batch and one 422 retry. Name the reviewed
        # head before the footer and use the top-level body for empty diffs.
        write_posted_statuses(verdict, outcome)                      # 23 ·
        if outcome.write_failures:                                  # 24 ·
            return record_failures_and_exit(verdict, outcome)       # 24a ·
    print_review_summary_and_guide_url(outcome, guide.wait())        # 25 ·
    print_done_marker(snapshot, outcome.review_id)                   # 26 ·
    # 27 · The human reviews, edits, and submits on GitHub.
~~~
