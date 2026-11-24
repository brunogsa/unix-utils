# pr-review - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

The review engine's own legs are collapsed into the quality-gate node; they live in `../../quality-gate/assets/flowchart.md`.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
def pr_review(pr_url, issue_ref=None):                        # 1
    # 2 · wave0-github-guards.md, before anything starts
    if pr_state(pr_url) in ("CLOSED", "MERGED"):
        return "abort: PR <state>"                             # 2a
    if has_prior_review(pr_url):
        return "abort: prior review detected"                  # 2b

    # 3 · wave1-context-prep.md github mode: work dir, pr.json,
    #     commentable-lines.txt and a clone of the PR head in /tmp;
    #     the developer's own working tree is never touched
    clone = prepare_clone(pr_url)

    # 4 · both start in the same turn and run in parallel
    gate = start("/quality-gate --report-only",                # 4a
                 cwd=clone, base_ref=clone.base_ref_name,
                 issue=issue_ref)    # verdict lands in the clone; its path is printed
    guide = start("/code-review-guide", pr_url)                # 4b · no --metrics; posts its own PT-BR comment

    verdict = gate.wait()                                      # 5

    with per_pr_lock(pr_url):                                  # 6 · mkdir lock, stale after 30 minutes
        # 7 · wave5-emit-github.md in full: finding-body check, PT-BR bodies,
        #     signature footer, empty top-level body, one batch POST,
        #     one 422 retry, never submitted
        post_pending_review(verdict.findings, skip_already_posted=True)

    print(review_url, per_severity_counts, skipped_files, guide.comment_url)   # 8

    # 9 · submitting is the human's decision alone -- the review stays
    #     PENDING until they act on <pr-url>/files
    return "PENDING review posted; human filters, edits, deletes or submits"
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. Invoke /pr-review &lt;pr-url&gt; [--issue &lt;url-or-key&gt;]"]):::start
  n2{"2. Guards (wave0-github-guards.md):<br/>PR closed or merged, or already carries<br/>a prior review?"}:::gate
  n2a(["2a. Print abort: PR state, or<br/>abort: prior review detected, and stop.<br/>Neither quality-gate nor the guide starts"]):::gate
  n3["3. Prepare the clone (wave1-context-prep.md github mode):<br/>/tmp work dir, pr.json, commentable-lines.txt,<br/>clone of the PR head. The developer's tree is never touched"]:::state
  n4a["4a. /quality-gate --report-only, CWD the clone,<br/>--base-ref the PR's baseRefName, --issue when given.<br/>The verdict lands in the clone; print its path"]:::skill
  n4b["4b. /code-review-guide &lt;pr-url&gt; (no --metrics):<br/>posts its own collapsed PT-BR guide comment"]:::skill
  n5["5. Wait for the quality-gate verdict"]
  n6["6. Take the per-PR lock: mkdir /tmp/pr-review-lock-...d<br/>(a lock over 30 minutes old is stale)"]:::gate
  n7["7. Post the verdict's findings as inline comments in one PENDING review,<br/>following wave5-emit-github.md in full: skip comments already there,<br/>body check, PT-BR bodies, footer, empty top-level body,<br/>one batch POST, one 422 retry, never submitted.<br/>A failed write still writes the verdict plus an Important finding"]
  n8["8. Remove the lock; print the review URL, per-severity counts,<br/>skipped files and the guide comment's URL"]
  n9(["9. Human opens &lt;pr-url&gt;/files to filter,<br/>edit, delete or submit --<br/>the review stays PENDING until then"]):::gate

  n1 --> n2
  n2 -->|"yes"| n2a
  n2 -->|"no"| n3
  n3 --> n4a
  n3 --> n4b
  n4a --> n5
  n5 --> n6
  n6 --> n7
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
