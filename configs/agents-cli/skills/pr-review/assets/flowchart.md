---
words-budget: off
lines-budget: off
---

# GitHub pull request review

[PR Review](../SKILL.md) takes precedence. Match numbered steps to pseudo-code comments to check coverage. Green adds a step, yellow changes one and gray dashes remove a step or route.

## Glossary

- **Anchor** is the changed line GitHub uses to position a comment.

- **CI evidence** records published checks, statuses and available coverage reports tied to one commit.

- **Merge base** is the common ancestor used for the full pull request patch.

- **Pending review** is a GitHub review draft the human can filter and submit.

- A **pinned snapshot** records the PR head, the base GitHub reported, the target branch’s current commit and the verified patch.

- A **posting receipt** records whether reading the review back from GitHub confirmed that a finding was posted.

- **Report-only** lets quality-gate review the commit without applying changes.

- **Review guide** is the verified Brazilian Portuguese comment that explains the change and its evidence.

## Flowchart

### Pin and review

~~~mermaid
flowchart TD
  start(["1. Review a GitHub pull request"]):::start
  pin["2. Read metadata and pin the clone and full patch"]
  pinned{"3. PR open and snapshot pinned?"}:::gate
  restore["4. Restore review history and collect shared intent and remote CI"]
  risk[["5. Call /rate-change-risk with the full patch"]]:::skill
  guide[["6. Call /code-review-guide with the prepared inputs"]]:::skill
  verified{"7. Guide verified for this snapshot?"}:::gate
  qg[["8. /quality-gate · resume one pinned report with CI first and zero repairs"]]:::changed
  ready{"8a. Complete evidence and rulings?"}:::added
  old["8b. Route results directly after the gate"]:::removed
  route["9. Route verdict findings and save local items"]
  stopped(["15. Report the blocker and retain local artifacts"])

  start --> pin --> pinned
  pinned -->|"No"| stopped
  pinned -->|"Yes"| restore --> risk --> guide --> verified
  verified -->|"No"| stopped
  verified -->|"Yes"| qg --> ready
  ready -->|"No"| stopped
  ready -->|"Yes"| route
  qg -.-> old
  classDef added fill:#d5e8d4,stroke:#82b366
  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef removed fill:#eeeeee,stroke:#999999,stroke-dasharray:5 5
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

### Stage findings

~~~mermaid
flowchart TD
  route(["9. Routed findings"]):::start --> write{"10. GitHub findings to stage?"}:::gate
  write -->|"No"| done(["14. Print results and available review ID"])
  write -->|"Yes"| current{"11. Live snapshot still matches under lock?"}:::gate
  current -->|"No"| stopped(["15. Report blocker and retain local artifacts"])
  current -->|"Yes"| publish[["12. /pending-pr-review stages and verifies findings"]]:::skill
  publish --> passed{"13. Pending readback verified?"}:::gate
  passed -->|"No"| stopped
  passed -->|"Yes"| done

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

## Pseudo-code

Function names describe the coordinator's actions.

~~~python
def pr_review(url):                                                     # 1
    snapshot = prepare_pinned_pr(url)                                    # 2
    if not snapshot.is_open_and_pinned:                                  # 3
        return report_blocker(snapshot)                                  # 15

    history, intent, ci = restore_and_collect_once(snapshot)             # 4
    risk = call_review_risk(snapshot.diff, snapshot.head_sha)            # 5
    guide = call_code_review_guide(snapshot, history, intent, ci, risk)  # 6
    if not guide.verified:                                               # 7
        return report_blocker(guide)                                     # 15

    verdict = call_quality_gate(                                         # 8
        snapshot, history, intent, ci, risk, guide, report_only=True,
        review=resume_or_create_single_review(snapshot), allow_repairs=False,
    )
    # 8b · Removed direct routing of incomplete reports.
    if verdict.incomplete:                                              # 8a
        return report_blocker(verdict)                                  # 15
    findings = route_findings_and_save_local_items(verdict)              # 9
    if not findings.need_github_write:                                   # 10
        return print_results(findings, history.review_id)                # 14

    with lock(snapshot.repository, snapshot.number):
        if not live_snapshot_matches(snapshot):                         # 11
            return report_blocker(verdict)                               # 15
        review = stage_pending_comments_and_read_back(findings)          # 12
        if not review.verified_pending:                                 # 13
            return report_blocker(verdict, review)                       # 15
        save_posting_receipts(verdict, review)

    return print_results(findings, review.id)                             # 14
~~~
