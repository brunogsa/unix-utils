---
words-budget: off
lines-budget: off
---

# Tech Debt Prioritizer flowchart

The [skill instructions](../SKILL.md) define the workflow. Numbered pseudo-code comments match diagram nodes.

## Glossary

- **Adjacent priorities** are the closest levels a reviewer might suggest. Explain which criteria rule them out.

- **Batch mode** covers several issues. The user approves proposals before the skill writes to any issue.

- **Platform evidence** means a Jira or Linear link, the user's explicit choice, or a team prefix already resolved in the session.

- **Priority rubric** ranks evidence from Highest through Lowest. The skill maps these levels to the values available on Jira or Linear.

- **PT-BR** means Brazilian Portuguese, the language of the rationale comment.

- **Single-issue mode** applies the priority and rationale to the requested issue directly. Batch mode requires approval for each proposed change.

- The **Triaged marker** is the platform label, where available. Add it after setting the priority and posting the rationale.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  classify["Choose a platform and classify issues"]:::start
  apply["Approve and apply changes"]
  report(["Report final priority and triage status"])

  classify -->|"All requested issues classified"| apply
  apply -->|"Verify each approved or single-issue write"| report

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Choose a platform and classify issues

Continue to **Approve and apply changes** after every issue is classified.

```mermaid
flowchart TD

  n1(["1. Request to prioritize, triage, or classify Jira or Linear issues"]):::start --> n2{"2. Platform known from evidence?"}
  n2 -->|"No"| n2a["2a. Ask the user to choose Jira or Linear"]:::gate
  n2 -->|"Yes"| n3["3. Read the matching platform reference"]
  n2a --> n3
  n3 --> n4["4. Collect requested issues or list open project issues"]
  n4 --> n5{"5. More issues to classify?"}
  n5 -->|"Yes"| n5a["5a. Step 1 · Read issue and comments"]
  n5a --> n5b["5b. Step 2 · Classify against objective criteria and rule out adjacent priorities"]
  n5b --> n5c["5c. Step 3 · Confirm platform priority values"]
  n5c --> n5d["5d. Record key, current and proposed priorities, and one-line reason"]
  n5d --> n5
  n5 -->|"No"| n6["6. Continue to approval and application"]

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Approve and apply changes

In batch mode, show proposed changes first and summarize issues whose priorities would stay the same.

```mermaid
flowchart TD

  n7{"7. Is this a batch?"}
  n7 -->|"Yes"| n7a["7a. Present proposals and ask which issues to approve"]:::gate
  n7 -->|"No"| n8{"8. Any approved or single-issue writes remaining?"}
  n7a --> n8
  n8 -->|"Yes"| n8a["8a. Step 4 · Set priority"]:::state
  n8a --> n8b["8b. Step 5 · Post the PT-BR rationale"]:::state
  n8b --> n8c["8c. Step 6 · Mark the issue triaged"]:::state
  n8c --> n8
  n8 -->|"No"| n9["9. Step 7 · Verify priority and marker, then report each final state"]

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

## Pseudo-code

Function names describe workflow steps. The pseudo-code cannot run.

```python
# 1 · A human asks to prioritize, triage, or classify issues.
def prioritize(request):
    platform = detect_platform_from_evidence(request)  # 2 ·
    if platform is None:
        platform = ask_user("Jira or Linear?")  # 2a ·
    reference = read_platform_reference(platform)  # 3 ·
    issues = collect_issues(request, reference)  # 4 ·

    proposals = []
    for issue in issues:  # 5 ·
        read_issue_and_comments(issue, reference)  # 5a · Step 1
        priority = classify_against_rubric_and_adjacent_levels(issue)  # 5b · Step 2
        confirm_priority_value(priority, reference)  # 5c · Step 3
        proposals.append(describe_proposal(issue, priority))  # 5d ·
    # 6 · Continue to approval and application.
    if len(issues) > 1:  # 7 ·
        proposals = present_and_get_approval(proposals)  # 7a ·
    for issue, priority in proposals:  # 8 ·
        set_priority(issue, priority, reference)  # 8a · Step 4
        post_portuguese_rationale(issue, priority, reference)  # 8b · Step 5
        mark_triaged(issue, reference)  # 8c · Step 6
    verify_priority_and_marker_and_report(issues)  # 9 · Step 7
```
