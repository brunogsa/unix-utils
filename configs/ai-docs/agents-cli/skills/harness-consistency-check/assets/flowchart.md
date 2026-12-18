# Consistency check flow overview

Audit AGENTS.md and skills for contradictions and gaps in shared instructions. The [owning skill](../SKILL.md) defines the procedure.

Numbered comments link the pseudo-code steps to their diagram nodes.

## Glossary

- **BLOCKING and ADVISORY** - Script-verified contradictions or broken links can trigger a rerun. Advisory findings are ranked and capped at five.

- **`--auto` and the judge** - One fresh-context reviewer judges each finding after a complete audit with findings. Main applies every edit it marks APPLY, after checking the edits still fit.

- **Dispatch notation** - Agent-pinned uses the agent's configured model. `∥` means parallel. Wave 1 refills each of its four slots when a digest arrives.

- **Ensemble** - Three independent reads of one shard or pair. Any read's finding is kept, deduplicated across reads. Main receives a digest from the shard orchestrator.

- **`GOVERNS`** - The activities and paths a shard covers. The second wave pairs shards with overlapping scope.

- **`[KEY]`** - The internal citation line used for deduplication. It is stripped from the report. The citation check confirms a blocking finding names the script and result that verified it.

- **Manifest and digest** - The manifest lists shards and their files. A digest is one shard or pair's compact result, including its status, findings and scope.

- **OK, REVIEW, ISSUE and INCOMPLETE** - No findings, judgment needed, high-confidence problem, or a failed shard or pair, respectively.

- **Shard** - One skill directory or the dedicated `claude-md` block in the manifest. A scoped invocation selects shards by skill name or path.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  sample["Sample selected shards and overlapping pairs"]:::start
  merge["Merge verified findings and review fixes with --auto"]
  done(["Hand back the report"])

  sample -->|"Shard digests, then overlap-pair digests"| merge
  merge -->|"Blocking fixes applied and fewer than five rounds"| sample
  merge -->|"Otherwise"| done

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Sample selected shards and overlapping pairs

The manifest lists the whole corpus. Remove `--auto` before choosing scope and carry both waves’ digests into the merge.

```mermaid
flowchart TD
  n1(["1. /harness-consistency-check with optional --auto and scope"]):::start
  n2["2. Step 1 · Generate the complete shard manifest"]:::hook
  n3{"3. Did the user specify a scope?"}
  n3a["3a. Select shards matching the named skills or paths"]
  n4["4. Mint a scratchpad report path for each selected shard"]:::state
  n5["5. Step 2 · Dispatch consistency-shard-orchestrator · agent-pinned · background · ∥ up to four"]:::dispatch
  n6["6. Step 3 · Collect digest and refill that slot immediately"]
  n7{"7. More shard digests pending?"}
  n8["8. Step 4 · Pair overlapping GOVERNS scopes, up to five pairs"]
  n9["9. Step 5 · Dispatch consistency-shard-orchestrator per union · agent-pinned · background · ∥"]:::dispatch
  n10(["10. Pass shard and pair digests to the merge"])

  n1 --> n2 --> n3
  n3 -->|"Yes"| n3a --> n4
  n3 -->|"No, keep every shard"| n4
  n4 --> n5 --> n6 --> n7
  n7 -->|"Yes"| n6
  n7 -->|"No"| n8 --> n9 --> n10

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Merge verified findings and report

Each orchestrator keeps the deduplicated union of three independent reads. The pair runs deduplicate against the two constituent shard results.

```mermaid
flowchart TD
  n11(["11. Shard and pair digests"]):::start
  n12["12. Step 6 · Sum BLOCKING counts from OK digests and emit the trailer"]
  n13{"13. Did a shard or pair fail the digest or citation checks?"}
  n13a["13a. Step 8 · Report INCOMPLETE and name each failed shard or pair"]
  n14["14. Step 7 · Keep five ADVISORY findings by confidence and heuristic priority"]
  n15["15. Prepare the merged report without KEY lines"]
  n15a{"15a. Is --auto set with a complete round and findings?"}
  n15b["15b. Dispatch one fresh-context reviewer · agent-pinned"]:::dispatch
  n15c{"15c. Did the judge mark the finding APPLY?"}
  n15d["15d. Skip the finding"]
  n15e["15e. Main checks APPLY edits together and applies them without a human prompt"]
  n15f["15f. Keep each round's applied and skipped decisions"]
  n16{"16. Blocking fix applied and fewer than five rounds?"}
  n16a(["16a. Rerun at the original scope"])
  n17(["17. Hand back the latest report and prior auto decisions"])

  n11 --> n12 --> n13
  n13 -->|"Yes"| n13a --> n14
  n13 -->|"No"| n14
  n14 --> n15 --> n15a
  n15a -->|"No, default run"| n16
  n15a -->|"No, auto run without reviewable findings"| n17
  n15a -->|"Yes"| n15b --> n15c
  n15c -->|"No"| n15d --> n15f
  n15c -->|"Yes"| n15e --> n15f
  n15f --> n16
  n16 -->|"Yes"| n16a
  n16 -->|"No"| n17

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
    auto_decisions = []
    for round_number in range(1, 6):
        manifest = generate_complete_shard_manifest()              # 2 · Step 1
        shards = manifest                                          # 3 ·
        if scope:
            shards = match_shard_slugs(manifest, scope)              # 3a ·
        report_paths = mint_scratchpad_report_paths(shards)          # 4 ·
        in_flight = start_shard_orchestrators(                       # 5 · Step 2
            shards, report_paths, forward_file_lists_verbatim=True, max_in_flight=4,
        )
        shard_digests = []
        while in_flight.pending:                                    # 7 ·
            shard_digests.append(collect_digest_and_refill(in_flight)) # 6 · Step 3

        pairs = pair_overlapping_governs(shard_digests, limit=5)      # 8 · Step 4
        # Same three-child union merge per pair, with separate report paths and
        # deduplication against both source shards.
        pair_digests = run_pair_orchestrators(pairs, max_in_flight=4) # 9 · Step 5
        digests = shard_digests + pair_digests                       # 10 ·
        # 11 · Merge both waves.

        blocking = sum_ok_blocking_counts_and_emit_trailer(digests)  # 12 · Step 6
        failures = find_digests_with_all_children_dead_or_invalid(digests) # 13 ·
        advisory = rank_advisory(digests, limit=5)                   # 14 · Step 7
        report = merge_report_without_key_lines(blocking, advisory) # 15 ·
        if failures:
            report.mark_incomplete(failures)                        # 13a · Step 8
        applied_blocking = False
        if auto and not failures and report.has_findings:           # 15a ·
            verdict = request_one_fresh_reviewer_verdict(report)    # 15b ·
            edits = edits_marked_apply(report, verdict)             # 15c ·
            decisions = verify_and_apply_edits(edits)               # 15e ·
            for finding in report.findings:
                if finding in edits:
                    decision = decisions[finding]
                else:
                    decision = skip_with_judge_reason(verdict, finding) # 15d ·
                auto_decisions.append((round_number, finding, decision)) # 15f ·
                applied_blocking |= finding.is_blocking and decision.applied
        elif not auto and blocking:
            applied_blocking = user_has_applied_blocking_fixes()

        if applied_blocking and round_number < 5:                   # 16 ·
            continue                                                # 16a ·
        return report.with_auto_decisions(auto_decisions)           # 17 ·
```
