---
# performance-check budget override, not part of the diagram itself.
# This file renders one flow twice - once as pseudo-code, once as a diagram - so
# its size is fixed by the skill's step count, and trimming to the bundled default
# would drop steps from the flow audit or drop a whole rendering.
# Parked in assets/ and never loaded by the model, so its words cost no context.
words-budget: 2048
---

# code-review-guide - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
# 1 · Entry: /code-review-guide [<pr>] [--metrics <path>]
def code_review_guide(pr=None, metrics=None):
    # 2 · Seed one TaskList [Reminder] per step; scaffolding, never a go-ahead.
    TaskCreate("[Reminder] Step 1: resolve the snapshot")                 # 2a
    TaskCreate("[Reminder] Step 2: stack context")                        # 2b
    TaskCreate("[Reminder] Step 3: write the guide")                      # 2c
    TaskCreate("[Reminder] Step 4: deterministic checks")                 # 2d
    TaskCreate("[Reminder] Step 5: fresh-context verification")           # 2e
    TaskCreate("[Reminder] Step 6: post")                                 # 2f

    # 3 · Step 1 - the PR's repo: from a PR URL or owner/repo#N, else from
    #     the repo CWD is a clone of.
    pr_repo = repo_named_by(pr) or cwd_repo()
    # 4 · Is a repo known?
    if pr_repo is None:
        return stop("bare PR number outside a clone: pass a URL")         # 4a
    # 5 · Is CWD a clone of that repo?
    if cwd_repo() == pr_repo:
        clone = cwd_toplevel()
    else:
        # 5a · gh repo clone into work_dir/clone, blobless (--filter=blob:none).
        clone = gh_repo_clone(pr_repo, filter="blob:none")

    # 6 · gh pr view + gh repo view with --repo, then git -C <clone> fetch
    #     pull/N/head and the base, merge-base, diff.patch. Code is read only
    #     at the head SHA. Prints work_dir, clone, skill_dir, repo, number,
    #     sha, merge_base, base, head: later steps write them as literals.
    snap = resolve_snapshot(pr, pr_repo, clone)

    # 7 · Is the snapshot trustworthy?
    if snap.failed or not snap.head_found:
        return stop(snap.error)                                           # 7a

    # 8 · --metrics, else the newest verdict_metrics_* / verdict_quality-gate_*
    #     naming the head branch and newer than the head commit, else none.
    metrics = metrics or newest_fresh_verdict(snap) or None

    # 9 · Find the ticket: URL in the body, else a key in the title,
    #     else a key in the body, else a key in the branch name.
    ticket = find_ticket(snap)
    # 9a · Read it: Linear MCP get_issue, or the jira-cli skill. Reads only.
    ticket_text = read_ticket(ticket) if ticket else None
    #      Also its Linear project (name, URL, summary, description),
    #      or its Jira epic or parent, the same way.
    project_text = read_project(ticket) if ticket else None
    # 9b · Ticket, its project, then the PR part built from pr.json with jq,
    #      in priority order. A .txt file: verbatim source text, not a doc.
    write("goal-sources.txt", ticket_text, project_text, jq_pr_part(snap))

    # 10 · Step 2 - always walk down (gh --repo): child PRs whose base is this head branch.
    children = walk_down(snap, max_levels=10)
    # 11 · Is the base branch the default branch?
    parents = []
    if snap.base != snap.default_branch:
        # 11a · Walk up: open PR, else most recent, 10 levels max.
        parents = walk_up(snap, max_levels=10)

    # 12 · Any parent or child found?
    if parents or children:
        # 12a · Append each parent's ticket, project, body and title to
        #       goal-sources.txt, then write stack.md.
        stack = build_stack(snap, parents, children)
        write("stack.md", stack)
    else:
        stack = None                                                      # 12b

    # 13 · Step 3 - general-purpose, serial, wait for completion, opus high.
    #      Reads rules, template and example; given the clone, merge base,
    #      diff.patch and a scratch dir; writes guide.md with {EST1}/{EST2};
    #      returns the business-goal source it used, or "none", plus "uncertain"
    #      when the source only hints at the goal; never an invented goal.
    writer, goal_source = dispatch("general-purpose", model="opus", effort="high", inputs=(snap, stack, metrics))

    verified = False
    failed_rounds = 0  # one counter for the whole run, stamp and check alike
    while True:
        # 14 · Step 4 - stamp a copy, so guide.md keeps its placeholders.
        copy("guide.md", "guide.stamped.md")
        # 15 · Route on the stamp exit code; report it with the check's.
        stamp_rc = stamp_reading_time("guide.stamped.md").rc
        if stamp_rc == 1:
            failed_rounds += 1
            # 15b · 2 failed rounds reached? The run gets 1 retry.
            if failed_rounds >= 2:
                return stop("2 failed rounds", stamp_stderr)              # 17b1
            send(writer, stamp_stderr)                                    # 15a
            continue
        if stamp_rc != 0:
            return stop(read("stamp.txt"))                                # 15c
        # 16 · check-guide.py on the stamped copy.
        rc, lines = check_guide("guide.stamped.md")
        # 17 · Route on the check exit code.
        if rc == 1:
            failed_rounds += 1
            # 17b · 2 failed rounds reached? The run gets 1 retry.
            if failed_rounds >= 2:
                return stop("2 failed rounds", lines)                     # 17b1
            # 17b2 · mermaid-fixer first, agent-pinned, serial, wait for completion.
            dispatch("mermaid-fixer", "guide.md", mermaid_lines(lines))
            # 17b3 · then the writer, so one agent at a time edits guide.md.
            send(writer, other_lines(lines))
            continue
        if rc == 4:
            return stop("install mmdc: npm i -g @mermaid-js/mermaid-cli") # 17c
        if rc != 0:
            return stop(read("check.txt"))                                # 17d
        # 18 · Clean. Has the verifier already run?
        if verified:
            break
        # 19 · Step 5 - a separate general-purpose, serial, wait for completion, opus high.
        #      Given the clone, merge base, diff.patch and a scratch dir.
        #      Checks Camada 1, glossary, flags, edges, business goal at the SHA.
        mismatches = dispatch("general-purpose", model="opus", effort="high", guide="guide.stamped.md")
        verified = True
        # 20 · Any mismatch?
        if not mismatches:
            break
        send(writer, mismatches)                                          # 20a

    # 21 · Step 6 - jq -f payload.jq wraps in <details>, POST a new issue comment.
    response = gh_api_post_comment(wrap("guide.stamped.md"))
    # 22 · Re-fetch by id: does the stored body length match what was sent?
    if stored_length(response.id) != sent_length():
        report_both_lengths_never_repost(response.html_url)               # 22a
    else:
        print(response.html_url)                                          # 22b
    # 23 · Run report: URL, business-goal source or none, metrics or none,
    #      check rounds, verifier mismatch count.
    report()
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. /code-review-guide [pr] [--metrics path]"]):::start

  subgraph n2["2. Seed one TaskList Reminder per step - scaffolding, never a go-ahead"]
    n2a["2a. [Reminder] Step 1: resolve the snapshot"]:::state
    n2b["2b. [Reminder] Step 2: stack context"]:::state
    n2c["2c. [Reminder] Step 3: write the guide"]:::state
    n2d["2d. [Reminder] Step 4: deterministic checks"]:::state
    n2e["2e. [Reminder] Step 5: fresh-context verification"]:::state
    n2f["2f. [Reminder] Step 6: post"]:::state
  end

  n3["3. Step 1 · Find the PR's repo: from a PR URL or owner/repo#N,<br/>else from the repo the current directory is a clone of"]
  n4{"4. Repo known?"}
  n4a(["4a. Stop: bare PR number outside a clone - pass a PR URL or owner/repo#N"]):::gate
  n5{"5. Current directory is a clone of that repo?"}
  n5a["5a. gh repo clone into work_dir/clone, blobless (--filter=blob:none).<br/>Lives in /tmp under work_dir, no extra cleanup"]
  n6["6. gh pr view + gh repo view with --repo, then git -C clone: fetch pull/N/head and the base,<br/>merge-base, diff.patch. Code is read only at the head SHA.<br/>Print work_dir, clone, skill_dir, repo, number, sha, merge_base - later steps use them as literals"]
  n7{"7. Snapshot resolved, head commit found?"}
  n7a(["7a. Stop with the error - the guide would<br/>describe code other than the PR's"]):::gate
  n8["8. Metrics: --metrics, else the newest verdict naming the head branch<br/>and newer than the head commit, else none"]
  n9["9. Find the ticket: URL in the body, else a key in the title,<br/>else a key in the body, else a key in the branch name"]
  n9a["9a. Read it and its project (with summary), epic or parent:<br/>Linear MCP, or the jira-cli skill. Reads only"]:::skill
  n9b["9b. goal-sources.txt: ticket, its project, then the PR part from pr.json with jq, in priority order"]:::state

  n10["10. Step 2 · Walk down: child PRs whose base is this head branch, 10 levels max"]
  n11{"11. Base branch is the default branch?"}
  n11a["11a. Walk up: open PR, else most recent, 10 levels max"]
  n12{"12. Any parent or child PR found?"}
  n12a["12a. Append each parent's sources to goal-sources.txt.<br/>stack.md: ordered PR list, this PR marked"]:::state
  n12b["12b. Not stacked - no stack block"]

  n13[["13. Step 3 · Dispatch: Write review guide<br/>general-purpose · serial · wait for completion · opus high<br/>given the clone, merge base, diff.patch and a scratch dir<br/>reads rules, template, example - writes guide.md with EST1/EST2<br/>returns the business-goal source used, or none, and whether uncertain"]]:::dispatch

  n14["14. Step 4 · cp guide.md to guide.stamped.md, then stamp-reading-time.py.<br/>Report the stamp and check exit codes"]
  n15{"15. Stamp exit code?"}
  n15a["15a. SendMessage: stamp stderr to the writer"]
  n15b{"15b. Stamp exit 1 counts as a failed round.<br/>2 failed rounds reached? 1 retry"}
  n15c(["15c. Stop: show stamp.txt"]):::gate
  n16["16. check-guide.py on guide.stamped.md"]
  n17{"17. check-guide exit code?"}
  n17b{"17b. Exit 1 counts as a failed round.<br/>2 failed rounds reached? One counter for the whole run"}
  n17b1(["17b1. Stop, never post: report the last errors and guide.md"]):::gate
  n17b2[["17b2. Dispatch first: Fix guide mermaid<br/>mermaid-fixer · agent-pinned · serial · wait for completion<br/>the mermaid violation lines"]]:::dispatch
  n17b3["17b3. Then SendMessage: every other violation line, verbatim, to the writer"]
  n17c(["17c. Stop: mmdc missing - npm i -g @mermaid-js/mermaid-cli"]):::gate
  n17d(["17d. Stop: show check.txt"]):::gate

  n18{"18. Verifier already ran?"}
  n19[["19. Step 5 · Dispatch: Verify review guide<br/>general-purpose · serial · wait for completion · opus high<br/>given the clone, merge base, diff.patch and a scratch dir<br/>Camada 1, glossary, flags, edges, business goal at the head SHA"]]:::dispatch
  n20{"20. Any mismatch?"}
  n20a["20a. SendMessage: mismatches with path:line evidence to the writer"]

  n21["21. Step 6 · jq -f payload.jq wraps in details, gerado por IA footer, POST a new issue comment"]
  n22{"22. Re-fetched body length equals the sent length?"}
  n22a(["22a. Report both lengths and the URL - never re-post"]):::gate
  n22b["22b. Print the comment URL"]
  n23(["23. Run report: URL, business-goal source (ticket, project, PR) or none,<br/>whether uncertain, metrics or none, check rounds, mismatch count"]):::state

  n1 --> n2 --> n3 --> n4
  n4 -->|"no"| n4a
  n4 -->|"yes"| n5
  n5 -->|"yes"| n6
  n5 -->|"no"| n5a --> n6
  n6 --> n7
  n7 -->|"no"| n7a
  n7 -->|"yes"| n8 --> n9 --> n9a --> n9b --> n10 --> n11
  n11 -->|"no"| n11a --> n12
  n11 -->|"yes"| n12
  n12 -->|"yes"| n12a --> n13
  n12 -->|"no"| n12b --> n13
  n13 --> n14 --> n15
  n15 -->|"0"| n16
  n15 -->|"1"| n15b
  n15b -->|"yes"| n17b1
  n15b -->|"no"| n15a --> n14
  n15 -->|"other"| n15c
  n16 --> n17
  n17 -->|"0"| n18
  n17 -->|"1"| n17b
  n17b -->|"yes"| n17b1
  n17b -->|"no"| n17b2 --> n17b3 --> n14
  n17 -->|"4"| n17c
  n17 -->|"other"| n17d
  n18 -->|"no"| n19 --> n20
  n18 -->|"yes"| n21
  n20 -->|"yes"| n20a --> n14
  n20 -->|"no"| n21
  n21 --> n22
  n22 -->|"no"| n22a --> n23
  n22 -->|"yes"| n22b --> n23

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
