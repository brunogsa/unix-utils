---
words-budget: off
lines-budget: off
---

# GitHub pull request review

[PR Review](../SKILL.md) gathers the details from GitHub and stages the findings from quality-gate in a pending review.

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

~~~mermaid
flowchart TD
  start(["1. Review a GitHub pull request"]):::start
  pin["2. Read metadata and pin the clone and full patch"]
  pinned{"3. PR open and snapshot pinned?"}:::gate
  restore["4. Restore review history and collect shared intent and remote CI"]
  risk[["5. Call /rate-change-risk with the full patch"]]:::skill
  guide[["6. Call /code-review-guide with the prepared inputs"]]:::skill
  verified{"7. Guide verified for this snapshot?"}:::gate
  qg[["8. Call /quality-gate report-only with CI-first proof"]]:::skill
  route["9. Route verdict findings and save local items"]
  write{"10. GitHub findings to stage?"}:::gate
  current{"11. Live snapshot still matches under lock?"}:::gate
  publish[["12. Call /pending-pr-review to stage and verify findings"]]:::skill
  passed{"13. Pending readback verified?"}:::gate
  done(["14. Print results and the available review ID"])
  stopped(["15. Report the blocker and retain local artifacts"])

  start --> pin --> pinned
  pinned -->|"No"| stopped
  pinned -->|"Yes"| restore --> risk --> guide --> verified
  verified -->|"No"| stopped
  verified -->|"Yes"| qg --> route --> write
  write -->|"No"| done
  write -->|"Yes"| current
  current -->|"No"| stopped
  current -->|"Yes"| publish --> passed
  passed -->|"No"| stopped
  passed -->|"Yes"| done

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

## Pseudo-code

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
        snapshot, history, intent, ci, risk, guide, report_only=True
    )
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
