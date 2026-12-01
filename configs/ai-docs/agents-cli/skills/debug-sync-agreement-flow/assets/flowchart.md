# Sales agreement sync investigation flow

Trace a contract from its incoming webhook through the outbound ERP call and callback, then verify the notes against the logs. The [owning skill](../SKILL.md) defines the procedure.

Numbered comments link the pseudo-code steps to their diagram nodes.

## Glossary

- **AWS profile** - Amazon Web Services credentials for the selected environment. A caller identity check confirms the active account. CloudWatch stores the service logs.

- **Contract ID** - Any contract identifier present in logs. The substring filter can match unrelated records.

- **CSV** - Comma-separated values file. Keep middleware and core logs in separate temporary CSVs outside the repository.

- **`--dry-run`** - Validates Jira conversion to Atlassian Document Format (ADF) without sending the comment.

- **Jira ticket** - The issue where explicitly approved notes are posted. The HTTP status and response body help diagnose a failed post.

- **JSON** - JavaScript Object Notation. Keep each payload body intact in a fenced JSON block.

- **Middleware and core** - Middleware receives the incoming PIC webhook. Core maps the contract, calls the ERP, and sends the callback to PIC.

- **PIC and ERP** - PIC sends the source contract webhook. The enterprise resource planning (ERP) system receives the mapped agreement.

- **Transaction ID** - Identifies one webhook execution. A create and a later update have separate IDs.

- **`--trim-field`** - Replaces a known irrelevant array with its count. The default preserves every field.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  trace["Trace payloads and verify the notes"]:::start
  post["Convert and post to an approved Jira ticket"]
  notes(["Return the notes file"])
  result(["Report the Jira comment or posting error"])

  trace -->|"Verified notes and explicit ticket approval"| post
  trace -->|"No posting approval"| notes
  post --> result

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Trace payloads and verify the notes

Run from the integrator repository root. On first use, install the log fetcher dependencies with `yarn install` in `scripts/rotation-support/aws/logs`.

```mermaid
flowchart TD
  n1(["1. /debug-sync-agreement-flow with a contract ID"]):::start
  n2["2. Step 1 · Ask for the AWS profile and any missing contract ID"]:::gate
  n3{"3. Does caller identity confirm the profile’s environment?"}
  n3a["3a. Run AWS single sign-on login if the identity check fails"]
  n4["4. Set the time window and announce the seven-day default when used"]
  n5["5. Step 2 · Fetch core and middleware CSVs using the contract ID"]:::hook
  n6["6. Step 3 · Discover and cross-check relevant transaction IDs"]:::hook
  n7["7. Step 4 · Extract each transaction’s payloads as JSON"]:::hook
  n8["8. Step 5 · Read the ERP mapper, use case, error classes, and relevant Git history"]
  n9["9. Step 6 · Write the contract or ticket notes in the repository root"]:::state
  n10["10. Step 7 · Verify every conclusion-bearing field against raw CSV and report its result"]
  n11(["11. Hand over verified notes"])

  n1 --> n2 --> n3
  n3 -->|"Identity check failed"| n3a --> n4
  n3 -->|"Yes"| n4
  n4 --> n5 --> n6 --> n7 --> n8 --> n9 --> n10 --> n11

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Convert and post to an approved Jira ticket

The notes file completes the investigation. Posting requires explicit approval for one ticket.

```mermaid
flowchart TD
  n12(["12. Verified notes"]):::start
  n13{"13. Step 8 · Ask once whether to post and to which Jira ticket"}:::gate
  n13a(["13a. Close with the notes file"])
  n14["14. Confirm the Jira environment variables are exported"]
  n15["15. Run post-jira-comment.sh with --dry-run"]:::hook
  n16{"16. Does the dry run warn of formatting loss?"}
  n16a["16a. Revise notes to use supported formatting"]
  n17["17. Step 9 · Post the approved comment"]:::hook
  n18{"18. Did Jira accept the comment?"}
  n18a(["18a. Report the HTTP status and body verbatim"])
  n19(["19. Report the comment ID and URL"])

  n12 --> n13
  n13 -->|"No explicit approval"| n13a
  n13 -->|"Approved for this ticket"| n14 --> n15 --> n16
  n16 -->|"Yes"| n16a --> n15
  n16 -->|"No"| n17 --> n18
  n18 -->|"No"| n18a
  n18 -->|"Yes"| n19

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
def debug_agreement_sync(contract_id=None, time_window=None):         # 1 ·
    profile, contract_id = ask_for_profile_and_contract(contract_id)   # 2 · Step 1
    if not confirm_caller_identity(profile):                           # 3 ·
        log_in_with_aws_single_sign_on(profile)                        # 3a ·
    window = resolve_and_announce_window(time_window, default_days=7)  # 4 ·

    core, middleware = fetch_contract_csvs_outside_repo(               # 5 · Step 2
        contract_id, profile, window,
    )
    transactions = discover_and_cross_check_transactions(core, contract_id) # 6 · Step 3
    # The inbound webhook is in middleware. The ERP exchanges and PIC callback are in core.
    # Preserve payloads by default. Missing-section warnings are evidence.
    payloads = extract_each_transactions_payloads(core, middleware, transactions) # 7 · Step 4

    root_cause = inspect_erp_code_and_relevant_history(payloads)        # 8 · Step 5
    notes = write_notes_to_repo_root(contract_id, payloads, root_cause) # 9 · Step 6
    report_verification_for_each_field(notes, core, middleware)        # 10 · Step 7
    hand_over_notes(notes)                                             # 11 ·

    offer_jira_post(notes)                                             # 12 ·
    ticket = ask_once_for_explicit_post_approval_and_ticket()          # 13 · Step 8
    if not ticket:
        return notes                                                   # 13a ·

    confirm_jira_env_vars("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")    # 14 ·
    while True:
        dry_run = dry_run_jira_comment(notes, ticket)                  # 15 ·
        if not dry_run.warns_of_formatting_loss:                        # 16 ·
            break
        revise_notes_to_supported_formatting(notes)                    # 16a ·

    reply = post_jira_comment(notes, ticket)                           # 17 · Step 9
    if not reply.succeeded:                                            # 18 ·
        return report_http_failure_verbatim(reply)                    # 18a ·
    return report_comment_id_and_url(reply)                            # 19 ·
```
