---
words-budget: off
lines-budget: off
---

# Consistency check flow overview

The [owning skill](../SKILL.md) takes precedence. Match the numbered nodes to the pseudo-code comments to check coverage. Green adds a step, yellow changes one and gray dashes remove a route.

## Glossary

- **ADVISORY** findings do not block the run. The report includes the five highest-ranked findings at most.

- **`--auto`** permits verified repairs after independent confirmation and edit selection.

- **BLOCKING** findings identify script-verified contradictions or broken links. They can trigger a rerun.

- **Digest** means the summary of results for one shard or pair.

- **Dispatch notation** uses agent-pinned to mean the agent runs with its configured model. `∥` means parallel execution. Start the next assignment as soon as a digest arrives.

- **Ensemble** means three independent reviews of one shard or pair, combined with duplicate findings removed.

- **`GOVERNS`** lists the activities and paths a shard covers. The second wave pairs shards with overlapping scope.

- **INCOMPLETE** means a shard or pair failed.

- **ISSUE** means a shard or pair has a high-confidence problem.

- **`[KEY]`** identifies duplicate findings. The orchestrator removes these lines before returning the report.

- **Manifest** means the list of shards and their files.

- **OK** means a shard or pair has no findings.

- **Read receipt** refers to a child's list of `[READ] <path>` lines. `check-read-receipt.py` verifies the list.

- **REVIEW** means the findings for a shard or pair need judgment.

- **Shard** means one skill directory or the dedicated `claude-md` block in the manifest. Users can select shards by skill name or path.

## Flowchart

### Overall flow

Green marks additions. Yellow marks changes. Gray dashes remove a route.

```mermaid
flowchart TD
  sample["Sample selected shards and overlapping pairs"]:::start
  merge["Merge findings and confirm complete reports in both modes"]:::changed
  done(["Return one report or saved decisions"])
  sample -->|"Two waves with three samples per group"| merge
  merge -->|"Authorized automatic batch"| focus["Check open IDs and affected scopes"]:::added
  focus -->|"Same record with fresh evidence"| merge
  merge -->|"Full comparison required and authorized"| sample
  merge -->|"Single, finished, incomplete or held"| done
  merge -.-> old["Restart audit for five rounds"]:::removed
  classDef added fill:#d5e8d4,stroke:#82b366
  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef removed fill:#eeeeee,stroke:#999999,stroke-dasharray:5 5

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Sample selected shards and overlapping pairs

The manifest lists all files. Remove `--auto` before deciding which files to check. Merge digests from both waves.

```mermaid
flowchart TD
  n1(["1. /harness-consistency-check with optional --auto and scope"]):::start
  n2["2. Step 1 · Generate and save the complete shard manifest"]:::hook
  n3{"3. Did the user specify a scope?"}
  n3a["3a. Select shards matching the named skills or paths"]
  n4["4. Check selected skills for unreachable files and reserve each shard’s report path"]:::state
  n5["5. Step 2 · Up to four authorized shard orchestrators · agent-pinned · ∥ background"]:::dispatch
  n6{"6. Child read receipt passes?"}:::gate
  n6a["6a. Retry child once with MISSING files"]:::dispatch
  n6b{"6b. Retry passes?"}:::gate
  n6b1["6b1. Keep findings, digest INCOMPLETE with MISSING"]
  n6c["6c. Report INCOMPLETE with reason and held edits"]
  n7["7. Step 3 · Collect digest and refill that slot immediately"]
  n8{"8. More shard digests pending?"}
  n9["9. Step 4 · Pair overlapping GOVERNS scopes, up to five pairs"]
  n10["10. Step 5 · Dispatch one orchestrator per pair · agent-pinned · ∥"]:::dispatch
  n11(["11. Pass shard and pair digests to the merge"])

  n1 --> n2 --> n3
  n3 -->|"Yes"| n3a --> n4
  n3 -->|"No, keep every shard"| n4
  n4 --> n5 --> n6
  n6 -->|"Yes, exit 0"| n7
  n6 -->|"No, exit 1"| n6a --> n6b
  n6b -->|"Yes"| n7
  n6b -->|"No"| n6b1 --> n7
  n6 -->|"Refused, missing or exit 2"| n6c --> n7
  n7 --> n8
  n8 -->|"Yes"| n7
  n8 -->|"No"| n9 --> n10 --> n11

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Merge findings and confirm complete reports in both modes

When reviewing a pair, remove findings that either shard already reported.

```mermaid
flowchart TD
  n12(["12. Shard and pair digests"]):::start
  n13["13. Step 6 · Sum verified BLOCKING counts for complete reports"]
  n14{"14. Did a shard or pair fail the digest, read receipt or citation checks?"}
  n14a["14a. Step 8 · Report INCOMPLETE with each failed shard's MISSING lines"]
  n15["15. Step 7 · Keep five ADVISORY findings by confidence and heuristic priority"]
  n16["16. Prepare the merged report without KEY lines"]
  n16a{"16a. Complete audit?"}:::gate
  n16b["16b. Step 9 · /dispatch-and-verify-agents · confirm IDs this round after releasing workers"]:::skill
  n16c{"16c. Authorized --auto and saved decision allows repair?"}:::gate
  n16d["16d. Report open IDs and hold unresolved work"]
  n16e["16e. Fresh reviewer selects authorized edits · agent-pinned · serial foreground"]:::dispatch
  n16f["16f. Main verifies compatibility and records outcomes"]
  n17{"17. Compatible blocking edits with review allowance?"}
  n17a(["17a. Apply one batch and check repairs under the same assignment"])
  n18(["18. Hand back the report with outstanding work and history"])

  n12 --> n13 --> n14
  n14 -->|"Yes"| n14a --> n15
  n14 -->|"No"| n15
  n15 --> n16 --> n16a
  n16a -->|"No · keep pending"| n18
  n16a -->|"Yes"| n16b --> n16c
  n16c -->|"No"| n16d --> n18
  n16c -->|"Yes"| n16e --> n16f
  n16f --> n17
  n17 -->|"Yes"| n17a
  n17 -->|"No"| n18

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
def audit_consistency(arguments):                                  # 1 ·
    auto, scope = separate_auto_flag(arguments)
    # Removed the fixed five-round loop.
    review = resume_or_pin_assignment(auto, scope)
    while review.may_assess_or_resume():
        manifest = generate_and_save_shard_manifest()               # 2 · Step 1
        shards = manifest                                          # 3 ·
        if scope:
            shards = match_shard_slugs(manifest, scope)              # 3a ·
        shards = focus_if_authorized(shards, review.open_ids, review.delta)
        resources = check_selected_skill_links(shards)             # 4 ·
        report_paths = mint_scratchpad_report_paths(shards)          # 4 ·
        in_flight = start_shard_orchestrators(                       # 5 · Step 2
            shards, report_paths, manifest.path,
            forward_file_lists_verbatim=True, max_in_flight=4,
        )
        shard_digests = []
        while in_flight.pending:                                    # 8 ·
            shard_digests.append(collect_digest_and_refill(in_flight)) # 7 · Step 3

        pairs = pair_overlapping_governs(shard_digests, limit=5)      # 9 · Step 4
        pair_digests = run_pair_orchestrators(pairs, max_in_flight=4) # 10 · Step 5
        digests = shard_digests + pair_digests                       # 11 ·
        # 12 · Merge both waves.

        blocking = count_verified_blockers(digests, resources)       # 13 · Step 6
        failures = validate_all_samples_receipts_and_citations(digests) + resources.errors  # 14 ·
        advisory = rank_advisory(digests, limit=5)                   # 15 · Step 7
        report = merge_report_without_key_lines(blocking, advisory, resources.findings) # 16 ·
        if failures:
            report.mark_incomplete_with_missing_lines(failures)     # 14a · Step 8
        else:
            report.emit_trailer(blocking)
        if failures:                                               # 16a ·
            save_pending_round(review, report)
            return report.with_history(review)                      # 18 ·
        decision = confirm_and_save_shared_results(review, report)  # 16b · Step 9
        if not auto or not decision.permits_repairs:               # 16c ·
            return report.with_holds_and_history(review)            # 16d · 18 ·
        edits = fresh_reviewer_selects_authorized_repairs(decision) # 16e ·
        batch = verify_edits_and_save_outcomes(edits, review)       # 16f ·
        if not batch or not decision.can_review:                    # 17 ·
            return report.with_history(review)                      # 18 ·
        apply_and_advance_to_focused_checks(batch, review)           # 17a ·
    # Removed five-round restart.
    return report_with_prior_decisions_and_open_ids(review)         # 18 ·


def check_child_receipts(children):                                 # 6 ·
    for child in children:
        if child.refused_or_missing:
            mark_incomplete(child.reason)                         # 6c ·
            continue
        receipt = check_read_receipt(child)
        if receipt.exit_code == 1:
            receipt = check_read_receipt(retry(child, receipt)) # 6a · 6b ·
            if receipt.exit_code == 1:
                mark_incomplete(receipt.missing_lines)              # 6b1 ·
        if receipt.exit_code == 2:
            mark_incomplete(receipt.stderr)                         # 6c ·
```
