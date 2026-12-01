# Reply to PR comments addressed to Claude

Review each matching GitHub comment with the user and publish only the replies they approve. The [owning skill](../SKILL.md) defines the procedure.

Numbered comments link the pseudo-code steps to their diagram nodes.

## Glossary

- **PR** - Pull request. A URL gives the owner and repository. With a bare PR number, use the current Git remote.

- **`Claude:`** - Required reply prefix on its own line, followed by a blank line. It identifies the assistant as the speaker.

- **POST and PATCH** - GitHub application programming interface (API) methods. POST adds a reply to the thread. PATCH updates an existing reply.

- **`in_reply_to`** - GitHub field that attaches the new reply to the original review comment.

- **Session scratchpad** - Local folder for working files, including the fetched review comments.

## Flowchart

### Filter comments and publish approved replies

```mermaid
flowchart TD
  n1(["1. User invokes /gh-answer-claude-mentions with a PR URL or number"]):::start
  n2["2. Step 1 · Resolve the PR and save all review comments to the session scratchpad"]:::state
  n3["3. Step 2 · Filter for comments addressed to Claude"]
  n4{"4. Any matching comments?"}
  n4a(["4a. Tell the user there are no matches"])
  n5{"5. Any comments left to discuss?"}
  n5a["5a. Show author, file and line, full comment, and existing replies"]
  n5b["5b. Step 3 · Discuss wording, trade-offs, alternatives, and relevant code"]:::gate
  n5c{"5c. Did the user explicitly approve a conclusion?"}:::gate
  n5c1["5c1. Leave the comment unanswered if skipped or handled by the user"]
  n5d{"5d. Is there already a Claude reply?"}
  n5d1{"5d1. Show it and ask whether to update it or add another"}:::gate
  n5d1a["5d1a. Step 4 · PATCH the approved update"]:::hook
  n5e["5e. Step 4 · POST the signed reply with in_reply_to"]:::hook
  n6(["6. Step 5 · Report comments answered and link the PR"])

  n1 --> n2 --> n3 --> n4
  n4 -->|"No"| n4a
  n4 -->|"Yes"| n5
  n5 -->|"Yes"| n5a --> n5b --> n5c
  n5 -->|"No"| n6
  n5c -->|"Revise wording"| n5b
  n5c -->|"Skip or user handles it"| n5c1 --> n5
  n5c -->|"Approved"| n5d
  n5d -->|"Yes"| n5d1
  n5d -->|"No"| n5e
  n5d1 -->|"Update existing"| n5d1a --> n5
  n5d1 -->|"Add new"| n5e
  n5e --> n5

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names represent workflow actions. They are illustrative and cannot run.

```python
def answer_claude_mentions(pr_reference):                             # 1 ·
    pr = resolve_pr_from_url_or_current_git_remote(pr_reference)
    raw_path = fetch_full_review_comments_to_scratchpad(pr)            # 2 · Step 1
    comments = filter_for_claude_mentions_or_questions(raw_path)      # 3 · Step 2
    if not comments:                                                  # 4 ·
        return tell_user_no_comments_match()                          # 4a ·

    answered = []
    for comment in comments:                                          # 5 ·
        show_author_location_full_comment_and_replies(comment)       # 5a ·
        while True:
            outcome = discuss_conclusion_and_tradeoffs(comment)       # 5b · Step 3
            if outcome.explicitly_approved:                           # 5c ·
                break
            if outcome.kind in {"skip", "user_handles"}:
                break
        if not outcome.explicitly_approved:
            continue                                                  # 5c1 ·

        body = "Claude:\n\n" + outcome.conclusion
        existing = find_existing_claude_reply(comment)                # 5d ·
        if existing:
            choice = show_reply_and_ask_update_or_add(existing)       # 5d1 ·
            if choice == "update":
                answered.append(patch_existing_reply(pr, existing, body)) # 5d1a · Step 4
                continue
        answered.append(post_thread_reply(pr, in_reply_to=comment.id, body=body)) # 5e · Step 4

    return report_answered_comments_and_pr_url(pr, answered)           # 6 · Step 5
```
