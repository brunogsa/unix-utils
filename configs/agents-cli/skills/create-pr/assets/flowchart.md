---
words-budget: off
lines-budget: off
---

# Create or update a draft pull request

These diagrams cover standalone requests. The [owning skill](../SKILL.md) takes precedence. For [implement](../../implement/SKILL.md), return the checked files before the push phase. Only its coordinator can submit a reserved draft or a separately approved update.

## Glossary

- The **changes digest** summarizes how the branch differs from the chosen base. The full log and diff stay in the scratchpad.

- The **changes gatherer** summarizes the branch diff while you collect the remaining information.

- **Ideal and final bodies** use different formats. The ideal body follows the skill's format. The final body follows the repository template when one exists.

- **`<parent>`** selects an existing PR number or branch. Its head becomes the base of the new stacked PR.

- **PR number in the plan (`PR-N`)** selects one delivery batch when the plan defines multiple pull requests.

- **Pull request (PR)** proposes changes on a head branch against a base branch. A draft is visible for review while work continues.

- The **review guide** lists files to read based on risk. It appears in the evidence section. The **issue tracker** holds the linked work item to update when scope or decisions change.

- The **reviewed commit** identifies the Git revision the reviewer checked. A hidden marker in the description stores its SHA once the review finishes.

- **`--risk-tier-file <path>`** selects the risk assessment used in the description.

- **Upstream** is the remote branch tracked by the checked-out branch. Pushing uploads commits and starts continuous integration (CI), whose badges show automated check results.

- The **writer** drafts the ideal body. The **finalizer** applies the repository template and returns the checked title and body.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  inputs["Gather context and resolve publication inputs"]:::start
  compose["Compose the ideal and repository descriptions"]
  publish["Push and publish the draft pull request"]
  refresh["Refresh the published description when triggered"]
  done(["Return the pull request URL"])

  inputs -->|"Change digest and resolved inputs"| compose
  compose -->|"Title and nonempty body"| publish
  compose -->|"Missing body: retry finalization"| compose
  publish -->|"Draft created or existing pull request found"| done
  done -->|"Existing pull request or follow-up change"| refresh
  refresh -->|"Later follow-up change"| refresh

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Gather context and resolve publication inputs

~~~mermaid
flowchart TD
  n1(["1. Invoke create-pr"]):::start --> n2["2. Seed tasklist reminders before gathering context"]:::state
  subgraph reminders["One reminder per step so it survives compaction"]
    n2a["2a. Add tasklist reminder for Step 1 · Gather context"]:::state
    n2b["2b. Add tasklist reminder for Step 2 · Compose the ideal description"]:::state
    n2c["2c. Add tasklist reminder for Step 3 · Compose the repository description"]:::state
    n2d["2d. Add tasklist reminder for Step 4 · Create the draft PR"]:::state
  end
  n2 --> n2a --> n2b --> n2c --> n2d
  n2d --> n3["3. Step 1 · Load proof-standards and filter private interviews from context before use"]:::skill
  n3 --> n4["4. Resolve the Git base ref and literal origin branch when available"]
  n4 -->|"Git ref and optional origin branch"| n5["5. Dispatch changes-gatherer · agent-pinned · background · ∥ with input resolution"]:::dispatch
  n5 --> n6{"6. Spec, plan batch, evidence, ticket, or report choice unresolved?"}
  n6 -->|"Yes"| n6a["6a. Ask each unresolved question in one interview"]:::gate --> n7
  n6 -->|"No"| n7["7. Create ideal file with resolved answers in its hidden comment"]:::state
  n7 --> n8["8. Derive appendix sections and resolve the risk tier"]
  n8 --> n9(["9. Collect digest before composition"])
  n5 -.->|"Digest"| n9

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Compose the ideal and repository descriptions

~~~mermaid
flowchart TD
  n10["10. Step 2 · Dispatch pr-writer with context and proof · agent-pinned · background · serial"]:::dispatch
  n10 --> n11["11. Collect the gated ideal description in the skill format"]
  n11 --> n12["12. Step 3 · Resolve the repository template if available"]
  n12 --> n13["13. Dispatch pr-finalizer · agent-pinned · background · serial"]:::dispatch
  n13 --> n14["14. Collect gated final body and ticket-prefixed title when a ticket resolved"]
  n14 --> n15{"15. Step 4 · Final body exists and is nonempty?"}
  n15 -->|"No"| n15a["15a. Dispatch pr-finalizer again · agent-pinned · background · serial"]:::dispatch --> n14
  n15 -->|"Yes"| n15b{"15b. Final body keeps every repository template heading, or no template?"}:::gate
  n15b -->|"No: missing headings"| n15a
  n15b -->|"Yes"| n16(["16. Proceed to draft publication"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Push and publish the draft pull request

~~~mermaid
flowchart TD
  n17["17. Step 4 · Push the branch with upstream, unless the caller already pushed it"]:::state
  n17 --> n18["18. Create draft PR with title, body file, and literal base branch when resolved"]:::hook
  n18 --> n19{"19. Branch already has an open PR?"}
  n19 -->|"Yes"| n19a["19a. Use existing PR number and schedule a body update"] --> n21
  n19 -->|"No"| n21
  n21(["21. Return the PR URL and check whether the body needs updating"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Refresh the published description when triggered

~~~mermaid
flowchart TD
  n22{"22. Step 5 · Existing PR, requested edit, or changed scope or decision?"}
  n22 -->|"No"| n22a(["22a. Finish"])
  n22 -->|"Yes"| n23["23. Load doc-standards before editing"]:::skill
  n23 --> n24a["24a. Pull current GitHub body to preserve remote edits"]:::state
  n24a --> n24{"24. Did draft creation find the existing PR?"}
  n24 -->|"Yes"| n24b["24b. Save the live body apart from the composed draft"]:::state --> n25
  n24 -->|"No"| n25["25. Edit final body, refresh unreviewed commits, and check finished CI badges"]:::state
  n25 --> n26{"26. Scope or decision changed with a linked Linear issue?"}
  n26 -->|"Yes"| n26a["26a. Prepare the corresponding issue edit"] --> n27
  n26 -->|"No"| n27{"27. Confirm remote changes with the user, unless the caller passed its approval"}:::gate
  n27 -->|"Approved"| n28["28. Update and read back GitHub body, then apply any approved Linear edit"]:::state
  n27 -->|"Declined"| n22a
  n28 --> n22

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names describe what the coordinator does. Numbered comments match nodes in the flowchart.

~~~python
def create_pr(parent=None, risk_tier_file=None):                 # 1 ·
    # 2 · Seed the four reminders before step 1. Step 5 is conditional.
    remind("Gather context")                                   # 2a · Step 1
    remind("Compose the ideal description")                    # 2b · Step 2
    remind("Compose the repository description")               # 2c · Step 3
    remind("Create the draft PR")                              # 2d · Step 4

    # 3 · Step 1 · Discover spec and plan, evidence, and delivery report independently.
    context = load_and_discover_sources()
    base_ref, origin_branch = resolve_parent_or_default_base(parent)  # 4 ·
    gatherer = dispatch_changes_gatherer(base_ref, origin_branch)     # 5 ·
    selection = resolve_paths_batch_and_ticket(context)        # 6 ·
    if selection.has_questions:
        selection = interview_once(selection)                  # 6a ·
    selection = use_public_document_copies(selection)
    ideal_path = record_resolved_answers(selection, base_ref, origin_branch)  # 7 ·
    appendix, tier = derive_appendix_and_risk(selection, risk_tier_file)  # 8 ·
    digest = collect_digest(gatherer)                          # 9 ·

    # 10 · Step 2 · The writer owns its gates and preserves the hidden answers.
    writer = dispatch_pr_writer(digest, selection, appendix, tier, ideal_path, parent)
    ideal_body = collect_ideal_body(writer)                     # 11 ·
    template = find_repository_template()                     # 12 · Step 3
    finalizer = dispatch_pr_finalizer(ideal_body, template, selection.ticket)  # 13 ·
    final_body, title = collect_final_body_and_title(finalizer)  # 14 ·
    # 15 · Step 4 · 15b · Check template headings on the exact body GitHub receives.
    while not exists_and_nonempty(final_body) or missing_template_headings(final_body, template):
        finalizer = redispatch_pr_finalizer(finalizer)          # 15a ·
        final_body, title = collect_final_body_and_title(finalizer)
    pull_request, existed = publish_draft(origin_branch, final_body, title)  # 16 ·
    refresh_if_triggered(pull_request, final_body, existed)


def publish_draft(origin_branch, final_body, title):
    if not caller_already_pushed():
        push_branch_setting_upstream_when_needed()             # 17 · Step 4
    draft = create_draft_pr(origin_branch, final_body, title)   # 18 ·
    existed = already_open(draft)                              # 19 ·
    if existed:
        draft = resolve_existing_pr(draft)                     # 19a ·
    print_url(draft)                                           # 21 ·
    return draft, existed


def refresh_if_triggered(draft, final_body, existed):
    while trigger := next_body_update_trigger(existed):        # 22 · Step 5
        load_doc_standards()                                   # 23 ·
        live_body = pull_current_github_body(draft)            # 24a ·
        if existed:                                            # 24 ·
            save_live_body_apart_from_draft(live_body)         # 24b ·
        else:
            final_body = live_body
        # 25 · Keep the review stamp fixed. Check finished CI badges against pasted evidence.
        changes = edit_final_body_and_refresh_review_and_evidence(final_body)
        if trigger.changes_scope_or_decision and draft.linear_issue:  # 26 ·
            changes.add(prepare_linear_edit(draft, trigger))   # 26a ·
        if not (caller_approved_updates() or confirm_remote_updates(changes)):  # 27 ·
            break
        update_github_body_and_read_back_then_update_issue(changes)  # 28 ·
        existed = False
    return                                                     # 22a ·
~~~
