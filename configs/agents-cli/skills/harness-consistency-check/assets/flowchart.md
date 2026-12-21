---
words-budget: off
lines-budget: off
---

# Consistency check flow overview

Audit AGENTS.md and skills for contradictions and gaps in shared instructions. The [owning skill](../SKILL.md) defines the procedure.

Numbered comments link the pseudo-code steps to their diagram nodes.

## Glossary

- **ADVISORY** findings do not block the run. The report includes the five highest-ranked findings at most.

- **`--auto`** asks one fresh-context reviewer to judge each finding. Main applies every verified edit marked APPLY.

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

The manifest lists all files. Remove `--auto` before deciding which files to check. Merge digests from both waves.

```mermaid
flowchart TD
  n1(["1. /harness-consistency-check with optional --auto and scope"]):::start
  n2["2. Step 1 · Generate and save the complete shard manifest"]:::hook
  n3{"3. Did the user specify a scope?"}
  n3a["3a. Select shards matching the named skills or paths"]
  n4["4. Check selected skills for unreachable files and reserve each shard’s report path"]:::state
  n5["5. Step 2 · Dispatch shard orchestrators · agent-pinned · ∥ up to four"]:::dispatch
  n6{"6. Child read receipt passes?"}:::gate
  n6a["6a. Retry child once with MISSING files"]:::dispatch
  n6b{"6b. Retry passes?"}:::gate
  n6b1["6b1. Keep findings, digest INCOMPLETE with MISSING"]
  n6c["6c. Digest INCOMPLETE with stderr"]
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
  n6 -->|"Wiring bug, exit 2"| n6c --> n7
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

### Merge verified findings and report

When reviewing a pair, remove findings that either shard already reported.

```mermaid
flowchart TD
  n12(["12. Shard and pair digests"]):::start
  n13["13. Step 6 · Sum BLOCKING counts from OK digests and emit the trailer"]
  n14{"14. Did a shard or pair fail the digest, read receipt or citation checks?"}
  n14a["14a. Step 8 · Report INCOMPLETE with each failed shard's MISSING lines"]
  n15["15. Step 7 · Keep five ADVISORY findings by confidence and heuristic priority"]
  n16["16. Prepare the merged report without KEY lines"]
  n16a{"16a. Is --auto set with a complete round and findings?"}
  n16b["16b. Dispatch one fresh-context reviewer · agent-pinned"]:::dispatch
  n16c{"16c. Did the judge mark the finding APPLY?"}
  n16d["16d. Skip the finding"]
  n16e["16e. Main checks and applies the APPLY edits"]
  n16f["16f. Keep each round's applied and skipped decisions"]
  n17{"17. Blocking fix applied and fewer than five rounds?"}
  n17a(["17a. Rerun at the original scope"])
  n18(["18. Hand back the latest report and prior auto decisions"])

  n12 --> n13 --> n14
  n14 -->|"Yes"| n14a --> n15
  n14 -->|"No"| n15
  n15 --> n16 --> n16a
  n16a -->|"No, default run"| n17
  n16a -->|"No, auto run without reviewable findings"| n18
  n16a -->|"Yes"| n16b --> n16c
  n16c -->|"No"| n16d --> n16f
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
    auto_decisions = []
    for round_number in range(1, 6):
        manifest = generate_and_save_shard_manifest()              # 2 · Step 1
        shards = manifest                                          # 3 ·
        if scope:
            shards = match_shard_slugs(manifest, scope)              # 3a ·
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

        blocking = count_unique_blockers_and_emit_trailer(digests, resources)  # 13 · Step 6
        failures = find_failed_digests(digests) + resources.errors                     # 14 ·
        advisory = rank_advisory(digests, limit=5)                   # 15 · Step 7
        report = merge_report_without_key_lines(blocking, advisory, resources.findings) # 16 ·
        if failures:
            report.mark_incomplete_with_missing_lines(failures)     # 14a · Step 8
        applied_blocking = False
        if auto and not failures and report.has_findings:           # 16a ·
            verdict = request_one_fresh_reviewer_verdict(report)    # 16b ·
            edits = edits_marked_apply(report, verdict)             # 16c ·
            decisions = verify_and_apply_edits(edits)               # 16e ·
            for finding in report.findings:
                if finding in edits:
                    decision = decisions[finding]
                else:
                    decision = skip_with_judge_reason(verdict, finding) # 16d ·
                auto_decisions.append((round_number, finding, decision)) # 16f ·
                applied_blocking |= finding.is_blocking and decision.applied
        elif not auto and blocking:
            applied_blocking = user_has_applied_blocking_fixes()

        if applied_blocking and round_number < 5:                   # 17 ·
            continue                                                # 17a ·
        return report.with_auto_decisions(auto_decisions)           # 18 ·


def check_child_receipts(children):                                 # 6 ·
    for child in children:
        receipt = check_read_receipt(child)
        if receipt.exit_code == 1:
            receipt = check_read_receipt(retry(child, receipt)) # 6a · 6b ·
            if receipt.exit_code == 1:
                mark_incomplete(receipt.missing_lines)              # 6b1 ·
        elif receipt.exit_code == 2:
            mark_incomplete(receipt.stderr)                         # 6c ·
