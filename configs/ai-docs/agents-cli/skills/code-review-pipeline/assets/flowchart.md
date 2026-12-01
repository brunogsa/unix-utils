---
words-budget: 2048
lines-budget: 512
---

# Code review pipeline flow

Review a prepared diff through eight lenses, validate the findings, and write a local verdict or GitHub draft. The [owning skill](../SKILL.md) defines the workflow. Numbered comments in the pseudo-code match the label IDs in the flowchart.

## Glossary

- **PR (pull request)** selects the GitHub review target. In **local** mode a Git base ref selects the comparison range.

- **GitHub guards** stop early when the pull request is closed or merged, or a prior review makes this run redundant.

- **Wave** is a numbered stage of the pipeline. The **reviewer orchestrator** coordinates those stages and returns a summary to its caller.

- **Focus** is the optional concern that steers all eight review lenses. The summary says whether a changed file matched it.

- **Check run dir** carries existing check receipts for local review. **Prepared local context** supplies the caller's diff and metrics.

- **`tiny_pr`** means fewer than 100 added lines. It skips the Wave 3 validator.

- **`large_pr`** means a diff larger than 60,000 bytes. It selects parallel review in Wave 2.

- **Lens** is one review rubric and its list of findings. Inline review runs one lens at a time. Fan-out runs one agent per unfinished lens in parallel.

- **Dispatch notation** - Agent-pinned uses the agent's configured model. Serial runs one at a time and `∥` means parallel. Background leaves the caller free to continue.

- **Verdict** is the local Markdown report. **Findings arrays** are the lists of findings each lens saves as JSON (JavaScript Object Notation).

- **Commentable lines** are diff lines allowed as review anchors. Wave 4 requires every line in a finding's range to be commentable.

- **PENDING** is a GitHub draft review. The reviewer decides whether to submit it.

- **422** is GitHub's validation response on posting. The pipeline drops unresolvable anchors and retries once. **Readback** checks the stored draft against the sent payload.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  inputs["Resolve the input and prepare review context"]:::start
  lenses["Review remaining lenses inline or in parallel"]
  findings["Validate findings and filter off-diff anchors"]
  output["Write the local verdict or publish a GitHub draft"]
  summary["Summarize findings and return control"]
  stopped(["Report the blocker"])

  inputs -->|"Persisted review context"| lenses
  inputs -->|"GitHub guard or clone failure"| stopped
  lenses -->|"All eight lens results"| findings
  lenses -->|"Retry leaves incomplete findings"| stopped
  findings -->|"Filtered findings"| output
  output -->|"Verdict, verified draft, or empty GitHub result"| summary
  output -->|"Publication or readback fails"| stopped

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Resolve the input and prepare review context

The caller waits for the reviewer orchestrator. GitHub and local modes build separate context for the same lens review.

~~~mermaid
flowchart TD
  n1(["1. /auto-review supplies the local input header"]):::start
  n2[["2. Dispatch reviewer orchestrator (agent-pinned · serial · background)"]]:::dispatch
  n3["3. Parse target, mode, language, focus, and supplied receipts"]
  n4["4. Read review principles and checklists"]:::skill
  n5{"5. Wave 0 · GitHub guards find a closed or merged pull request or prior review?"}:::gate
  n5a["5a. Abort and report the guard result"]
  n6{"6. Wave 1 · Which mode prepares context?"}
  n6a["6a. GitHub · Capture diff and metadata, then clone head"]:::hook
  n6a1["6a1. Abort with the clone error and work directory"]
  n6b["6b. GitHub · Extract commentable and skipped lines, then fetch intent"]:::hook
  n6c["6c. Local · Prepare or reuse diff context and check receipts"]:::hook
  n7["7. Persist the tiny and large diff flags"]:::state
  n8["8. Continue to lens review"]

  n1 --> n2 --> n3 --> n4 --> n5
  n5 -->|"Yes"| n5a
  n5 -->|"No or local"| n6
  n6 -->|"GitHub"| n6a
  n6a -->|"Clone failed"| n6a1
  n6a -->|"Cloned"| n6b --> n7
  n6 -->|"Local"| n6c --> n7
  n7 --> n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Review remaining lenses inline or in parallel

Review context is read from disk. Wave 2 runs without external calls.

~~~mermaid
flowchart TD
  n9(["9. Wave 2 · Read persisted flags and completed lens files, then bump attempts"]):::start
  n10{"10. Any of the eight lenses remaining?"}
  n11{"11. Large diff or repeat attempt with unfinished lenses?"}
  n11a["11a. Load the common preamble, code standards, and applicable instruction files"]:::skill
  n11b["11b. Review one lens at a time and save each findings array before proceeding"]:::state
  n11c[["11c. Dispatch reviewer per missing lens (agent-pinned · ∥ · background)"]]:::dispatch
  n11d["11d. Wait and verify each expected JSON array"]
  n11e{"11e. Missing or malformed lens output?"}
  n11e1[["11e1. Wait for live agents, then retry missing lenses once (agent-pinned · ∥ · background)"]]:::dispatch
  n11e2{"11e2. Any lens still missing or malformed?"}
  n11e2a["11e2a. Abort Wave 2 and name the failed lenses"]
  n12{"12. Exactly eight lens files?"}
  n12a["12a. Abort instead of merging incomplete findings"]
  n13["13. Merge all arrays to the Wave 2 findings file"]:::state

  n9 --> n10
  n10 -->|"Yes"| n11
  n10 -->|"No"| n12
  n11 -->|"Inline"| n11a --> n11b --> n12
  n11 -->|"Fan out"| n11c --> n11d --> n11e
  n11e -->|"No"| n12
  n11e -->|"Yes"| n11e1 --> n11e2
  n11e2 -->|"Yes"| n11e2a
  n11e2 -->|"No"| n12
  n12 -->|"No"| n12a
  n12 -->|"Yes"| n13

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Validate findings and filter off-diff anchors

The validator keeps uncertain findings and labels claims it cannot prove. On the fan-out path, it reads the anchored ranges only.

~~~mermaid
flowchart TD
  n14(["14. Wave 3 · Take merged lens findings"]):::start
  n15{"15. Wave 3 output already exists?"}
  n16{"16. Tiny diff?"}
  n16a["16a. Copy findings verbatim and write an empty drop log"]:::state
  n16b["16b. Deduplicate cross-lens findings"]
  n16c["16c. Check findings and ranges, then persist findings and drop log"]:::state
  n17{"17. Wave 4 · Filtered outputs already exist?"}
  n17a["17a. Drop findings with any off-diff line and persist the results"]:::hook
  n18["18. Continue to output with the Wave 4 findings"]

  n14 --> n15
  n15 -->|"Yes"| n17
  n15 -->|"No"| n16
  n16 -->|"Yes"| n16a --> n17
  n16 -->|"No"| n16b --> n16c --> n17
  n17 -->|"No"| n17a --> n18
  n17 -->|"Yes"| n18

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Write the local verdict or publish a GitHub draft

The same batch endpoint handles the initial post and its one retry. A readback mismatch stops before the summary.

~~~mermaid
flowchart TD
  n19(["19. Wave 5 · Take filtered findings and mode"]):::start
  n20{"20. Any findings left?"}
  n20a{"20a. Which mode has an empty result?"}
  n20a1["20a1. GitHub · Skip the pending review"]
  n20a2["20a2. Local · Write a no-findings verdict"]:::state
  n21{"21. Which mode has findings?"}
  n21a["21a. Local · Write the review verdict"]:::state
  n22["22. GitHub · Check bodies and rewrite flagged bodies up to twice"]:::hook
  n23["23. Post the findings as one pending review"]:::state
  n24{"24. Post returned 422?"}
  n24a["24a. Drop unresolvable anchors and retry once"]
  n24b{"24b. Retry failed?"}
  n24b1["24b1. Stop and report the API error"]
  n25{"25. Readback is PENDING and comments match the payload?"}
  n25a["25a. Stop and report the actual state and comments"]
  n26["26. Continue to the review summary"]

  n19 --> n20
  n20 -->|"No"| n20a
  n20a -->|"GitHub"| n20a1 --> n26
  n20a -->|"Local"| n20a2 --> n26
  n20 -->|"Yes"| n21
  n21 -->|"Local"| n21a --> n26
  n21 -->|"GitHub"| n22 --> n23 --> n24
  n24 -->|"Yes"| n24a --> n24b
  n24b -->|"Yes"| n24b1
  n24b -->|"No"| n25
  n24 -->|"No"| n25
  n25 -->|"No"| n25a
  n25 -->|"Yes"| n26

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Summarize findings and return control

The caller receives the review URL or verdict path, severity counts, and skipped-file information.

~~~mermaid
flowchart TD
  n27(["27. Wave 6 · Take review output and drop logs"]):::start
  n28["28. Collect documentation flags from the summary check"]:::hook
  n29["29. Report review counts, skipped files, focus match, and available local check receipts"]
  n30{"30. Does the pipeline own this run?"}
  n30a["30a. Print the done marker last"]
  n31["31. Return the summary to the caller to print"]
  n32{"32. User reads the verdict or edits and submits the GitHub draft"}:::gate

  n27 --> n28 --> n29 --> n30
  n30 -->|"Yes"| n30a --> n32
  n30 -->|"No"| n31 --> n32

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments refer to diagram nodes.

~~~python
def auto_review_caller(header):                                      # 1 ·
    report = dispatch_orchestrator_and_wait(header)                  # 2 ·
    print(report)                                                    # 31 ·


def code_review_pipeline(header):
    args = parse_input_header(header)                                # 3 ·
    read_principles_and_checklists()                                 # 4 ·
    if args.github and github_guards_stop(args):                      # 5 · Wave 0
        return report_guard_stop()                                   # 5a ·
    work_dir = prepare_work_directory(args)
    match args.mode:                                                  # 6 · Wave 1
        case "github":
            if not collect_github_diff_and_clone(args, work_dir):     # 6a ·
                return report_clone_error(work_dir)                  # 6a1 ·
            extract_commentable_lines_skips_and_intent(work_dir)     # 6b ·
        case "local":
            prepare_or_reuse_local_context_and_receipts(args)        # 6c ·
    persist_diff_flags(work_dir)                                     # 7 ·
    merged = review_lenses(work_dir)                                  # 8 ·
    if merged is None:
        return
    findings = validate_and_filter(work_dir, merged)
    result = emit(args.mode, findings)
    if result is not None:
        return summarize(args, result)


def review_lenses(work_dir):                                          # 9 · Wave 2
    tiny, large = read_diff_flags(work_dir, default=False)
    attempts = bump_attempts(work_dir)
    remaining = lenses_without_saved_files(work_dir)
    if remaining:                                                    # 10 ·
        if large or attempts >= 2:                                    # 11 ·
            dispatch_missing_lenses_skipping_live_agents(remaining)  # 11c ·
            bad_arrays = wait_and_check_json_arrays(remaining)       # 11d ·
            if bad_arrays:                                           # 11e ·
                wait_for_live_agents_and_retry_once(bad_arrays)       # 11e1 ·
                if still_missing_or_malformed(bad_arrays):          # 11e2 ·
                    return abort_with_failed_lens_names(bad_arrays) # 11e2a ·
        else:
            load_preamble_code_standards_and_instructions()         # 11a ·
            for lens in remaining:
                review_and_persist_lens_with_scope_tag(lens)         # 11b ·
    if count_lens_files(work_dir) != 8:                               # 12 ·
        return abort_incomplete_lens_review()                       # 12a ·
    return merge_lens_arrays_and_write_output(work_dir)               # 13 ·


def validate_and_filter(work_dir, merged):                            # 14 · Wave 3
    validated = read_existing_validation(work_dir)                    # 15 ·
    if validated is None:
        if tiny_diff_flag(work_dir):                                  # 16 ·
            validated = copy_without_validation(work_dir, merged)    # 16a ·
        else:
            issues = deduplicate_cross_lens_findings(merged)         # 16b ·
            validated = validate_anchors_and_persist(issues)         # 16c ·
    filtered = read_existing_filter_output(work_dir)                  # 17 · Wave 4
    if filtered is None:
        filtered = filter_off_diff_and_persist(validated)            # 17a ·
    return filtered                                                   # 18 ·


def emit(mode, findings):                                             # 19 · Wave 5
    if not findings:                                                 # 20 ·
        match mode:                                                  # 20a ·
            case "github":
                return skip_pending_review()                        # 20a1 ·
            case "local":
                return write_empty_verdict()                        # 20a2 ·

    if mode == "local":                                               # 21 ·
        return write_local_verdict(findings)                         # 21a ·
    payload = check_bodies_and_build_payload(findings)                # 22 ·
    response = post_pending_review(payload)                           # 23 ·
    if response.status == 422:                                       # 24 ·
        response, payload = retry_without_unresolvable_anchors()     # 24a ·
        if response.failed:                                          # 24b ·
            return report_api_error_and_stop(response)              # 24b1 ·
    if not check_pending_review_readback(response, payload):          # 25 ·
        return report_readback_mismatch_and_stop(response)           # 25a ·
    return response                                                   # 26 ·


def summarize(args, result):                                          # 27 · Wave 6
    flags = collect_doc_standards_flags()                            # 28 ·
    report = build_summary_from_logs_and_receipts(result, flags)      # 29 ·
    if args.pipeline_owns_run:                                       # 30 ·
        print_summary_and_done_marker(report)                       # 30a ·
    else:
        return report                                                # 31 ·
    # 32 · The reviewer owns any edit or submission on GitHub.
~~~
