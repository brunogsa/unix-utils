# pr-review - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

The review engine's own legs are collapsed into the quality-gate node; they live in `../../quality-gate/assets/flowchart.md`.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
def pr_review(pr_url):                                         # 1
    # 2 · wave0-github-guards.md, before anything starts
    if pr_state(pr_url) in ("CLOSED", "MERGED"):
        return "abort: PR <state>"                             # 2a
    re_review = has_prior_review(pr_url)
    if re_review:
        print("prior review detected, running a re-review")    # 2b · no longer a stop

    # 3 · wave1-context-prep.md github mode: work dir, pr.json,
    #     commentable-lines.txt and a clone of the PR head in /tmp;
    #     the developer's own working tree is never touched
    clone = prepare_clone(pr_url)

    # 3a · references/intent-and-context-finding.md, before any leg starts:
    #      fetch every linked ticket into <work dir>/intent and judge the business need
    intent = fetch_intent(pr_url, clone)
    if intent.fetch_failed:                                    # 3b · a failed fetch, or a failed gh read of the PR or a stack parent
        return "stop: nothing posted, failure named"           #      no leg, no guide, no GitHub write
    # when no source states the business need, one context finding joins the findings to post

    # 3c · rate the tier first and store it in the risk-tier file in the clone;
    #      a missing, failed or out-of-range rating is stored as High
    tier_file = rate_and_store_risk(clone, default="High")     # 3c

    # 4 · when the stamp shows the head already reviewed, neither starts;
    #     otherwise both start in the same turn and run in parallel
    gate = start("/quality-gate --report-only",                # 4a
                 cwd=clone, base_ref=clone.base_ref_name,
                 intent_dir=clone.work_dir + "/intent",    # verdict lands in the clone; its path is printed
                 risk_tier_file=tier_file)
    guide = start("/code-review-guide", pr_url,                # 4b · no --metrics; posts its own PT-BR comment
                  intent_dir=clone.work_dir + "/intent",       #      reads the fetched intent, calls no tracker
                  risk_tier_file=tier_file)
    # 4a · on a re-review, quality-gate reviews only the diff since the previous
    #      stamp (quality-gate/references/re-review.md); the PR description is
    #      never written by this skill

    verdict = gate.wait()                                      # 5
    if verdict.head_already_reviewed:                          # 5a · quality-gate printed that the head is reviewed
        return "no comment, no second guide"                   #      (the guide is skipped too)

    with per_pr_lock(pr_url):                                  # 6 · mkdir lock, stale after 30 minutes
        # 7 · wave5-emit-github.md in full: finding-body check, PT-BR bodies,
        #     signature footer, empty top-level body, one batch POST,
        #     one 422 retry, never submitted; each comment carries
        #     "Reviewed commit: <sha>" (the new head) right before the footer; a still-PENDING earlier
        #     review gets the comments added, never deleted; a finding the
        #     previous verdict records as posted is never posted again
        #     7a · each Scout, Side and Harness finding is routed by where its fix lands:
        #          the PR's own repo posts in the review; a Harness for personal tooling
        #          goes to the local run report
        findings = route_scout_side_harness(verdict.findings)  # 7a
        post_pending_review(findings, skip_already_posted=True)

    print(review_url, per_severity_counts, skipped_files, guide.comment_url)   # 8

    # 9 · submitting is the human's decision alone -- the review stays
    #     PENDING until they act on <pr-url>/files
    return "PENDING review posted; human filters, edits, deletes or submits"
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. Invoke /pr-review &lt;pr-url&gt;"]):::start
  n2{"2. Guards (wave0-github-guards.md):<br/>PR closed or merged, or already carries<br/>a prior review?"}:::gate
  n2a(["2a. PR closed or merged: print abort: PR state, and stop.<br/>Neither quality-gate nor the guide starts"]):::gate
  n2b["2b. Prior review: print prior review detected,<br/>running a re-review, and go on"]:::state
  n3["3. Prepare the clone (wave1-context-prep.md github mode):<br/>/tmp work dir, pr.json, commentable-lines.txt,<br/>clone of the PR head. The developer's tree is never touched"]:::state
  n3a["3a. Fetch the intent (intent-and-context-finding.md): every linked ticket<br/>into &lt;work dir&gt;/intent, then judge the business need.<br/>No stated need adds one context finding to post"]:::skill
  n3b(["3b. Fetch failed, or a gh read of the PR or a stack parent failed:<br/>post nothing, name the failure, and stop before any leg"]):::gate
  n4a["4a. /quality-gate --report-only, CWD the clone,<br/>--base-ref origin/ plus the PR's baseRefName (fetched unshallow first), --intent-dir &lt;work dir&gt;/intent, --risk-tier-file &lt;the file from 3c&gt;.<br/>The verdict lands in the clone; print its path.<br/>On a re-review it reviews only the diff since the previous stamp<br/>(quality-gate re-review.md); the PR description is never written"]:::skill
  n4b["4b. /code-review-guide &lt;pr-url&gt; --intent-dir &lt;work dir&gt;/intent --risk-tier-file &lt;the file from 3c&gt; (no --metrics):<br/>posts its own collapsed PT-BR guide comment"]:::skill
  n5["5. Wait for the quality-gate verdict"]
  n5a(["5a. quality-gate printed that the head is already reviewed:<br/>post no comment and no second guide, and stop"]):::gate
  n6["6. Take the per-PR lock: mkdir /tmp/pr-review-lock-...d<br/>(a lock over 30 minutes old is stale)"]:::gate
  n7a["7a. Route each Scout, Side and Harness finding by where its fix lands:<br/>the PR's own repo posts in the review, a Harness for personal tooling<br/>goes to the local run report"]
  n3c["3c. Rate the PR's risk with review-risk and store it with write<br/>in the risk-tier file in the clone; a missing, failed or<br/>out-of-range rating is stored as High"]:::skill
  n7["7. Post the verdict's findings as inline comments in one PENDING review,<br/>following wave5-emit-github.md in full: skip comments already there,<br/>body check, PT-BR bodies, footer, empty top-level body,<br/>one batch POST, one 422 retry, never submitted.<br/>Each comment carries Reviewed commit: the new head right before the footer; a still-PENDING<br/>earlier review gets the comments added, never deleted;<br/>a finding the previous verdict records as posted is never posted again.<br/>A failed write still writes the verdict plus an Important finding"]
  n8["8. Remove the lock; print the review URL, per-severity counts,<br/>skipped files and the guide comment's URL"]
  n9(["9. Human opens &lt;pr-url&gt;/files to filter,<br/>edit, delete or submit --<br/>the review stays PENDING until then"]):::gate

  n1 --> n2
  n2 -->|"closed or merged"| n2a
  n2 -->|"prior review"| n2b --> n3
  n2 -->|"neither"| n3
  n3 --> n3a
  n3a -->|"fetch failed"| n3b
  n3a -->|"fetched"| n3c
  n3c --> n4a
  n3c --> n4b
  n4a --> n5
  n5 -->|"head already reviewed"| n5a
  n5 -->|"new verdict"| n6
  n6 --> n7a --> n7
  n7 --> n8
  n4b --> n8
  n8 --> n9

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
