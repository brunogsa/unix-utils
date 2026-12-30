---
words-budget: off
lines-budget: off
---

# How address-verdicts applies review findings

The [address-verdicts skill](../SKILL.md) governs this workflow. Pseudo-code comments match the diagram node IDs.

## Glossary

- **`--auto`** skips prompts. A judge resolves selection ambiguities. Every optional review defaults to No.

- **Judge** means a fresh read-only LLM reviewer who checks each selected finding, answer and fix against evidence. The retired `--no-verify-fixes` flag cannot disable it.

- **Lens** identifies the kind of review that raised a finding.

- **Marks** follow the [AI marker format](../../../formats/ai-marker.md).

- **Never-stage list** records existing tracked edits to exclude from commits and reviews.

- **Optional reviews** check for regressions, missing tests or opportunities to simplify code. Save the selected reviews in `selected_reviews`.

- **Scouts** are findings outside the original review scope. They can target PR metadata, local text or a branch.

- **Selection** covers the current branch for explicit findings or a pinned verdict. With no selection or with `marked`, check the whole pull request tree.

## Flowchart

### From run-mode selection to final validation

```mermaid
flowchart TD
  mode["1. Select a run mode"]:::start
  selectFindings["2. Select current-branch findings"]
  prepare["3. Prepare a marked run"]
  walk["4. Walk the pull request tree"]
  pushBranch["5. Validate, push, and watch each branch"]
  scouts["6. Process scouts and restore the checkout"]
  applyFindings["7. Apply findings in serial batches"]
  outcomes["8. Record finding outcomes"]
  verifyFixes["9. Judge findings and fixes"]
  finish["10. Close with validation and a report"]
  stopped(["Report why the run stopped"])

  mode -->|"Explicit selection or pinned verdict"| selectFindings
  mode -->|"Default or marked selection"| prepare
  mode -->|"Retired flag"| stopped
  selectFindings -->|"Findings selected"| applyFindings
  prepare -->|"PR tree ready"| walk
  prepare -->|"Scouts only"| scouts
  walk -->|"Branch has marked findings"| applyFindings
  walk -->|"Branch ready without an apply batch"| pushBranch
  walk -->|"Branch walk complete"| scouts
  pushBranch -->|"Advance to the next branch"| walk
  scouts -->|"Scouts branch has code findings"| applyFindings
  scouts -->|"Scouts processing complete"| finish
  applyFindings -->|"Batch completed"| outcomes
  outcomes -->|"More batches"| applyFindings
  outcomes -->|"Last batch in this checkout"| verifyFixes
  verifyFixes -->|"Current-branch run"| finish
  verifyFixes -->|"PR tree branch"| pushBranch
  verifyFixes -->|"Scouts branch checks, push, and remaining findings"| scouts

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### 1. Select a run mode

[Select current-branch findings](#2-select-current-branch-findings) or [prepare a marked run](#3-prepare-a-marked-run).

```mermaid
flowchart TD
  n1(["1. Run address-verdicts"]):::start --> n2{"2. Which flag or handoff applies?"}
  n2 -->|"--no-ask or --auto-solve"| n2a(["2a. Stop and name --auto as the replacement"])
  n2 -->|"--no-verify-fixes"| n2b["2b. Explain retirement and ignore the flag"]
  n2b --> n2
  n2 -->|"PR handoff"| n2c(["2c. Return evidence to /address-pr-comments for judgment and selected reviews"]):::skill
  n2 -->|"Standalone"| n3{"3. Step 1 · Empty or marked selection without --marked-in?"}
  n3 -->|"Yes"| n3a(["3a. Prepare a marked run"])
  n3 -->|"No"| n4(["4. Select current-branch findings"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 2. Select current-branch findings

Use `--test-cmd <cmd>` to set the command for test-driven development (TDD) and final validation. If you cannot identify a test command, stop work that requires TDD.

After creating the tasks, [apply findings in serial batches](#7-apply-findings-in-serial-batches). This path does not push.

```mermaid
flowchart TD
  n5(["5. Step 1 · Open the exact marked file or locate verdicts"]):::start --> n6{"6. Any valid verdict file?"}
  n6 -->|"No"| n6a(["6a. Report an invalid pin or suggest generating a verdict"])
  n6 -->|"Yes"| n7{"7. Explicitly named lens missing a source?"}
  n7 -->|"Yes"| n7a(["7a. Stop and name the missing lens"])
  n7 -->|"No"| n8["8. Pin the supplied file or choose the newest source per lens"]
  n8 --> n9["9. Step 2 · Select marked headings or match the positional selection"]
  n9 -->|"No eligible marks in pinned file"| n9a(["9a. Report no eligible marks and stop"])
  n9 --> n10["10. Resolve the test command from --test-cmd or the repository runner"]
  n10 --> n11{"11. Announce mandatory judgment. Is this an automatic run?"}
  n11 -->|"Yes"| n11a["11a. Skip optional reviews. Dispatch reviewer for ambiguities · agent-pinned · serial · foreground"]:::dispatch
  n11 -->|"No"| n11b["11b. Clarify selection. Offer correctness, testing and refactor separately, default No"]:::gate
  n11a & n11b --> n11c["11c. Save selected_reviews and any required starting commit before edits"]:::state
  n11c --> n12["12. Step 3 · Seed one task per contributing lens in dispatch order"]:::state
  n12 --> n13["13. Add a final-report reminder so it survives compaction"]:::state

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 3. Prepare a marked run

Use every merged quality-gate verdict and scouts verdict in the current working directory. Follow the [selection and reopening rules](../SKILL.md#verdict-selection-and-reopening).
For a valid tree, continue to [walk the pull request tree](#4-walk-the-pull-request-tree).
When only scouts are marked, complete shared preflight before you [process scouts](#6-process-scouts-and-restore-the-checkout).

```mermaid
flowchart TD
  n14(["14. Step 1 · Read marked quality-gate and scouts verdicts, ignoring quoted headings"]):::start
  n14 --> n15{"15. Any eligible marked finding?"}
  n15 -->|"No"| n15a(["15a. Stop and tell the developer how to mark a finding"])
  n15 -->|"Yes"| n16{"16. Any marked quality-gate finding?"}
  n16 -->|"Yes"| n17["17. Fetch origin once and resolve the tree from verdict headers and open PRs"]
  n17 --> n18{"18. Valid single-trunk tree with a complete PR list?"}
  n18 -->|"No"| n18a(["18a. Stop the run and report the preflight failure"])
  n18 -->|"Yes"| n19["19. Record the starting branch"]:::state
  n16 -->|"No"| n19
  n19 --> n20{"20. Any tree branch checked out elsewhere?"}
  n20 -->|"Yes"| n18a
  n20 -->|"No tree or no conflict"| n21["21. Step 2 · Announce mandatory judgment. Save separate choices once. With --auto, select none"]:::gate
  n21 --> n22["22. Save the never-stage list and pass it to each worker"]:::state
  n22 --> n23{"23. Any never-stage file differs between tree branches?"}
  n23 -->|"Yes"| n18a
  n23 -->|"No tree or no difference"| n24["24. Run documented pre-test setup once"]
  n24 --> n25{"25. Pull request tree to walk?"}
  n25 -->|"No"| n25a(["25a. Continue to scouts with answers and protected paths"])
  n25 -->|"Yes"| n25b["25b. Step 3 · Resolve trunk CI and seed branch tasks plus the final-report reminder"]:::state

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 4. Walk the pull request tree

Visit parents before children and siblings in pull request number order.
[Apply marked findings](#7-apply-findings-in-serial-batches), then [validate, push, and watch](#5-validate-push-and-watch-each-branch).
After the final branch, [process scouts](#6-process-scouts-and-restore-the-checkout).

```mermaid
flowchart TD
  n26(["26. Begin the branch walk"]):::start --> n27{"27. More branches in walk order?"}
  n27 -->|"No"| n28(["28. Continue to scouts and restore"])
  n27 -->|"Yes"| n27a{"27a. Parent stopped or skipped?"}
  n27a -->|"Yes"| n27b["27b. Skip branch with its parent"] --> n27
  n27a -->|"No"| n27c["27c. Check out branch and fast-forward to origin"]
  n27c --> n27d{"27d. Fast-forward succeeds?"}
  n27d -->|"No"| n27e["27e. Record cause and stop this subtree"]:::state
  n27e --> n27
  n27d -->|"Yes"| n27f["27f. Run documented build steps"]
  n27f --> n27g{"27g. Direct child added by a merge-forward request?"}
  n27g -->|"Yes"| n27h["27h. Save pre-merge SHA and merge the parent's new head"]
  n27h -->|"Fails"| n27i["27i. Capture conflicting files and abort any active merge"] --> n27e
  n27h -->|"Succeeds"| n27j["27j. Rebuild touched outputs and validate a changed merge with receipts"]
  n27j -->|"Failed or unavailable"| n27e
  n27j -->|"Green or unchanged"| n27k{"27k. Branch has marked findings?"}
  n27g -->|"No"| n27k
  n27k -->|"Yes"| n27l["27l. Save the base before edits. Apply findings, judge results and run selected reviews"]
  n27l --> n27m(["27m. Continue to branch validation and push"])
  n27k -->|"No"| n27m

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 5. Validate, push, and watch each branch

Return to the [branch walk](#4-walk-the-pull-request-tree) after each branch, even if you stopped its subtree. In that case, keep earlier pushes intact and skip the branch's descendants.

```mermaid
flowchart TD
  n29(["29. Branch after merge or apply"]):::start --> n30{"30. Fix review clear and applicable branch checks green?"}
  n30 -->|"Failed or unavailable"| n30a["30a. Record cause and stop this subtree"]:::state
  n30a --> n36(["36. Advance the branch walk"])
  n30 -->|"Green or skipped"| n31{"31. No batch changes or HEAD equals origin branch?"}
  n31 -->|"Yes"| n36
  n31 -->|"No"| n32{"32. Clean apart from never-stage files?"}
  n32 -->|"No"| n30a
  n32 -->|"Yes"| n33{"33. Explicit fast-forward push accepted?"}
  n33 -->|"No"| n30a
  n33 -->|"Yes"| n34{"34. Gate workflow exists and this PR targets its trunk?"}
  n34 -->|"No"| n36
  n34 -->|"Yes"| n35{"35. Run for pushed SHA appears within ten minutes and passes?"}
  n35 -->|"No"| n30a
  n35 -->|"Yes"| n36

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 6. Process scouts and restore the checkout

For a code finding on a scouts branch, use the [serial batch loop](#7-apply-findings-in-serial-batches). On a clean finish, proceed to [final validation and reporting](#10-close-with-validation-and-a-report).

```mermaid
flowchart TD
  n37(["37. Scouts-only run or finished branch walk"]):::start --> n38{"38. Any marked scouts findings left?"}
  n38 -->|"No"| n39["39. Restore the starting branch if no subtree stopped"]
  n38 -->|"Yes"| n38a["38a. Read the branch from the enclosing verdict heading"]
  n38a --> n38b{"38b. What does the finding target?"}
  n38b -->|"No edit"| n38b0["38b0. Judge and annotate without publication. Keep prior rulings on questions."] --> n38
  n38b -->|"Authorized PR title or body edit"| n38b1["38b1. Judge proposed PR metadata before patching and annotating"] --> n38
  n38b -->|"Local section without a branch"| n38b2["38b2. Save base, apply locally, judge and run selected reviews without committing"] --> n38
  n38b -->|"Branch"| n38b3["38b3. Check out the scouts branch, save its base and run serial batches"]
  n38b3 --> n38c{"38c. Fix review clear and lint and related tests pass?"}
  n38c -->|"No"| n38d(["38d. Stop the run, clear any active merge, and report the failure"])
  n38c -->|"Yes, no batch change"| n38
  n38c -->|"Yes, batch changed branch"| n38e{"38e. Explicit fast-forward push accepted?"}
  n38e -->|"No"| n38d
  n38e -->|"Yes"| n38f{"38f. Direct-child merge forward requested?"}
  n38f -->|"No"| n38
  n38f -->|"Yes"| n38g["38g. Merge into open direct children and push each child"]
  n38g -->|"Fails"| n38d
  n38g -->|"Succeeds"| n38

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 7. Apply findings in serial batches

Sort by prerequisites, then lens order. Resolve required Sites files before grouping. After each dispatch, [record finding outcomes](#8-record-finding-outcomes) before continuing.

Use one [TDD team](../../test-driven-development/SKILL.md) per task. Keep the label and separate logs for the failing and passing runs.

```mermaid
flowchart TD
  n40(["40. Selected findings for the current branch"]):::start
  n40 --> n41["41. Step 4 · Apply developer instructions and classify by the edit's target"]
  n41 --> n42{"42. Required Sites file available?"}
  n42 -->|"No"| n42a["42a. Keep finding open and report the missing Sites file"]
  n42 -->|"Yes"| n43{"43. Edit route?"}
  n43 -->|"Planned test covers prose"| n43a["43a. Propose skipping the planned prose test"]
  n43 -->|"No edit"| n43a1["43a1. Prepare an answer, skip or invalid ruling with evidence"] --> n45
  n43 -->|"Other non-code change"| n43b["43b. Dispatch direct-coder (agent-pinned · serial · background)"]:::dispatch
  n43 -->|"Structural change"| n43c["43c. Dispatch refactor (agent-pinned · serial · background)"]:::dispatch
  n43 -->|"Behavior or test"| n43d["43d. Preserve planned titles and batch compatible TDD units across lenses"]
  n43d --> n43e["43e. Run writer, fresh RED verifier and GREEN coder<br/>agent-pinned · serial · background"]:::dispatch
  n43b --> n44["44. Confirm commits and verify each finding against diff and proof"]
  n43c --> n44
  n43e --> n44
  n42a --> n45(["45. Record finding outcomes"])
  n43a --> n45
  n44 --> n45

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 8. Record finding outcomes

Repeat the [batch loop](#7-apply-findings-in-serial-batches) while work remains. Then [judge findings and fixes](#9-judge-findings-and-fixes).

```mermaid
flowchart TD
  n46(["46. Findings from a completed batch"]):::start --> n47{"47. Verified outcome per finding?"}
  n47 -->|"Landed with proof"| n47a["47a. Save pending evidence for independent verification"]:::state
  n47 -->|"Answer, skip or invalid"| n47b["47b. Hold the decision and evidence for judgment"]:::state
  n47 -->|"Failed"| n47c["47c. Keep the mark for retry and record the apply failure"]:::state
  n47a & n47b --> n48["48. Preserve the mark and defer final records until judgment"]:::state
  n48 --> n49{"49. More findings in the batch?"}
  n47c --> n49
  n49 -->|"Yes"| n47
  n49 -->|"No"| n50{"50. More batches remain?"}
  n50 -->|"Yes"| n50a(["50a. Return to serial batches"])
  n50 -->|"No"| n51(["51. Judge findings and fixes"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 9. Judge findings and fixes

Follow the [review choices](../../../internal-skills/review-fix-diff/SKILL.md) after the required judge checks.

After the initial batches in each checkout, have a fresh judge check the committed diff, proof and any decisions without edits. Follow the recorded decision, independently confirm gaps and recheck every authorized correction. Stack mode and quality-gate block publication if any fix remains unresolved.

[Fix verification](../references/fix-verification.md#resume-pending-fixes) preserves rulings, attempts and evidence on resume.

```mermaid
flowchart TD
  n52(["52. Step 4.1 · Read apply proof and saved rulings"]):::start --> n53{"53. Does any finding, answer or fix need a ruling?"}
  n53 -->|"Yes"| n53a["53a. Dispatch fresh reviewer (agent-pinned · serial · foreground)"]:::dispatch
  n53a --> n53b["53b. Release discovery, confirm disputed or new gaps independently and save the decision"]:::state
  n53b --> n54{"54. Does the saved decision permit an authorized repair?"}
  n53 -->|"No"| n54
  n54 -->|"Yes"| n54a["54a. Record IDs, repair together and refresh focused proof"]
  n54a --> n53
  n54 -->|"No"| n55["55. Add new scouts to TaskList"]:::state
  n55 --> n56{"56. Any unresolved finding or fix?"}
  n56 -->|"Yes"| n56a["56a. Keep its mark and record pending evidence"]:::state
  n56a --> n57["57. Step 5 · Finalize verified outcomes and append eligible records"]:::state
  n56 -->|"No"| n57
  n57 -->|"Append failed"| n57a["57a. Save finding and append error for the report"]
  n57a --> n58{"58. Local fixes and selected reviews?"}
  n57 -->|"Recorded or no record due"| n58
  n58 -->|"Yes"| n58a["58a. Follow the linked review steps with selected_reviews and the saved base"]:::skill
  n58a --> n58b(["58b. Return to branch validation or close the run"])
  n58 -->|"No"| n58b

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### 10. Close with validation and a report

Use [proof-review](../../proof-review/SKILL.md) with `check-once` for clean commits, including merge and apply checks and refactor baselines.
Run checks covering intentional tracked edits directly and save their logs without receipts. Unexpected changes make commit verification unavailable.

Marked runs use their per-branch checks and CI watch.
A qualifying quality-gate invocation receives the finding outcomes, test command and manifest of checks still due on the final commit.

```mermaid
flowchart TD
  n59(["59. Applied findings and validation receipts"]):::start
  n59 --> n60{"60. Step 6 · Does this run own final validation?"}
  n60 -->|"Yes, clean commit"| n60a[["60a. Call /proof-review check-once with the final check inputs"]]:::skill
  n60 -->|"No"| n60b["60b. Hand off receipts to the caller or stack workflow"]
  n60 -->|"Yes, checking intentional edits"| n60c["60c. Save the direct check's exit code and log without a receipt"]:::state
  n60 -->|"Yes, unexpected changes or missing command"| n60d["60d. Report validation unavailable"]
  n60a & n60b & n60c & n60d --> n61["61. Record developer skips where outcome rules allow them"]:::state
  n61 --> n62["62. Report findings, fix verification, warnings, validation counts, and timing"]
  n62 --> n63{"63. Invoked by another skill?"}
  n63 -->|"Yes"| n63a(["63a. Return ledger and validation evidence to caller"])
  n63 -->|"No"| n64["64. Print the final report"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names describe what the main session does. Numbered comments match flowchart nodes.

```python
def address_verdicts(arguments):                                     # 1 ·
    if arguments.has_retired_auto_alias():                            # 2 ·
        return stop_with_flag_replacement("--auto")                   # 2a ·
    if arguments.has_retired_judge_opt_out():
        announce_mandatory_judgment_and_ignore_flag()                  # 2b ·
    if arguments.pinned_pr_handoff:
        return follow_pr_handoff_with_caller_judgment(arguments)       # 2c ·

    if not arguments.marked_in and arguments.selection in ("", "marked"):  # 3 · Step 1
        results = run_marked_flow(arguments)                           # 3a ·
    else:
        results = select_and_apply_on_current_branch(arguments)         # 4 ·
    if results.ended_early:
        return results
    return close_run(arguments, results)


def select_and_apply_on_current_branch(arguments):
    files = open_exact_marked_file_or_locate_verdicts(arguments)        # 5 · Step 1
    if not files.valid:                                                 # 6 ·
        return report_invalid_pin_or_suggest_generating_verdict(files)  # 6a ·
    if missing_explicitly_requested_lens(files, arguments):             # 7 ·
        return stop_and_name_missing_lens()                            # 7a ·

    # 8 · Choose the newer standalone or merged verdict by modification time.
    #     An explicit path selects that version. Report missing unrequested lenses.
    sources = select_sources(files, arguments.pinned_paths)
    findings = select_unsettled_findings(sources, arguments)             # 9 · Step 2
    if arguments.marked_in and not findings:
        return report_no_eligible_marks()                             # 9a ·
    test_command = arguments.test_cmd or infer_declared_test_runner()    # 10 ·
    announce_mandatory_judge()
    issues = collect_selection_ambiguities_and_missing_test_command(findings)  # 11 ·
    if arguments.auto:
        # 11a · An explicit list from a caller sends only ambiguities to the judge.
        #       A missing test command skips only work that needs that command.
        rule_automatically(findings, issues, arguments.selection)
        selected_reviews = []
    else:
        selected_reviews = ask_setup_and_separate_review_questions(issues)  # 11b ·
    state = save_choices_and_base_if_selected(selected_reviews)         # 11c ·

    # 12 · Step 3 · Use the source lens in merged verdict headings. The order
    #      breaks dispatch ties after prerequisites, and empty lenses get no task.
    tasklist.seed_one_task_per_lens(
        findings, order=["test-sdd", "auto-review", "refactor", "metrics", "scout"]
    )
    tasklist.add_reminder("Close with the final report")                # 13 ·
    return apply_serial_batches(findings, test_command, state)


def run_marked_flow(arguments):
    # 14 · Step 1 · Read all quality-gate and scouts files. Ignore standalone
    #      marks here and name them in the report. Skip quoted headings.
    selected = collect_marked_findings_fence_aware()
    if not selected.eligible:                                          # 15 ·
        return stop_and_show_how_to_mark_findings()                     # 15a ·
    tree = None
    if selected.quality_gate:                                         # 16 ·
        # 17 · Resolve branches from verdict headers and verify their origin refs.
        #      Get all open PRs in a single call with a limit of 1000.
        fetch_origin()
        tree = build_tree_from_headers_and_open_prs(
            selected, include_direct_children=arguments.merge_forward_requested
        )
        if not tree.valid_single_trunk or tree.pr_limit_hit:            # 18 ·
            return halt_run(tree.problem)                              # 18a ·
    starting_branch = current_branch()                               # 19 ·
    if tree and tree.has_branch_checked_out_elsewhere:                 # 20 ·
        return halt_run("tree branch checked out elsewhere")           # 18a ·

    # 21 · Step 2 · Resolve questions for all marked branches before switching.
    #      Automatic mode uses the judge for setup that would prompt.
    answers = resolve_marked_questions_upfront(selected, arguments.auto)
    answers.selected_reviews = save_separate_review_choices_or_auto_defaults(answers)
    never_stage = tracked_modifications()                              # 22 ·
    if tree and differs_between_tree_branches(tree, never_stage):       # 23 ·
        return halt_run("modified files differ between tree branches")  # 18a ·
    run_documented_pre_test_setup()                                    # 24 ·
    if not tree:                                                       # 25 ·
        return finish_marked_flow(selected, starting_branch, empty_branch_results(),
                                  answers, never_stage)               # 25a ·

    # 25b · Step 3 · In walk order, add requested merge-forward work, one task
    #       per contributing lens, and validation/push/watch work per branch.
    #       Store each SHA and CI run ID and result as the branch advances.
    gate = find_workflow_listing_trunk_as_pr_base(tree.trunk)
    tasklist.seed_tree_entries_and_final_report_reminder(tree, selected)
    result = walk_tree(tree, selected, answers, never_stage, gate)
    return finish_marked_flow(selected, starting_branch, result, answers, never_stage)


def walk_tree(tree, selected, answers, never_stage, gate):
    result = new_branch_ledger(tree)                                   # 26 ·
    for branch in tree.parents_before_children_then_pr_number():       # 27 ·
        if tree.parent_of(branch) in result.stopped_or_skipped:         # 27a ·
            result.skip_descendant(branch)                             # 27b ·
            continue
        checkout(branch)                                               # 27c ·
        if not fast_forward_to_origin(branch):                         # 27d ·
            result.stop_subtree(branch, "diverged from origin")        # 27e ·
            continue
        run_documented_build_steps()                                   # 27f ·

        if tree.added_by_merge_forward_request(branch):                # 27g ·
            pre_merge_sha = head()                                     # 27h ·
            if not merge_parent_new_head(tree, branch):
                conflicting_files = collect_conflicting_files()         # 27i ·
                abort_merge_if_active()
                result.stop_subtree(branch, "merge failed", conflicting_files)  # 27e ·
                continue
            rebuild_outputs_if_touched(pre_merge_sha)                  # 27j ·
            if changed_since(pre_merge_sha):
                if not validate_with_matching_receipt(pre_merge_sha).passed:
                    result.stop_subtree(branch, "merge validation failed")  # 27e ·
                    continue

        start_sha = head()
        marked = selected.for_branch(branch)
        if marked:                                                     # 27k ·
            # 27l · Steps 3 to 5 · Rebuild affected outputs before the next dispatch.
            answers.save_base_if_selected(start_sha)
            result.findings += apply_marked_batches(marked, answers, never_stage)
        advance_after_branch_validation(branch, start_sha, marked, never_stage, gate, result)  # 27m ·
    return result                                                       # 28 ·


def advance_after_branch_validation(branch, start_sha, marked, never_stage, gate, result):
    result.save_branch_validation_range(branch, start_sha, head())     # 29 ·
    if result.has_unresolved_judgment_or_fix(branch):                      # 30 ·
        return result.stop_subtree(branch, "fix verification failed")  # 30a ·
    if marked and not validate_with_matching_receipt(start_sha).passed: # 30 ·
        return result.stop_subtree(branch, "apply validation failed")  # 30a ·
    if not result.changed_branch(branch) or head() == origin_head(branch):                                 # 31 ·
        return result.advance()                                        # 36 ·
    if not clean_apart_from(never_stage):                              # 32 ·
        return result.stop_subtree(branch, "leftover changes")          # 30a ·
    if not push_explicit_fast_forward_refspec(branch):                  # 33 ·
        return result.stop_subtree(branch, "push rejected")             # 30a ·
    if gate and pr_base_matches_gate_trunk(branch, gate):              # 34 ·
        # 35 · Look up the run for the exact pushed SHA, with a 10-minute limit.
        #      Watch its result in the background and wait before advancing.
        if not look_up_and_watch_ci(gate, pushed_sha=head()).passed:
            return result.stop_subtree(branch, "CI failed or timed out")  # 30a ·
    return result.advance()                                             # 36 ·


def finish_marked_flow(selected, starting_branch, result, answers, never_stage):
    scouts = selected.scouts                                           # 37 ·
    for finding in scouts:                                             # 38 ·
        branch = branch_from_enclosing_heading(finding)                 # 38a ·
        target = classify_scout_target(finding)                         # 38b ·
        if not finding.authorizes_edit:
            judge_and_annotate_without_publication(finding)            # 38b0 ·
            continue
        if target.is_pr_title_or_body:
            judge_then_patch_live_pr_and_annotate(finding)                         # 38b1 ·
            continue
        if branch is None:
            judge_local_change_and_run_selected_reviews(finding, answers)          # 38b2 ·
            continue

        checkout(branch)                                               # 38b3 ·
        answers.save_base_if_selected(head())
        result.findings += apply_scout_batches(finding, answers, never_stage)
        if result.has_unresolved_judgment_or_fix(branch) or not lint_and_related_tests_pass(branch): # 38c ·
            return halt_run("scouts branch fix verification or validation failed") # 38d ·
        if not result.changed_branch(branch):
            continue
        if not push_explicit_fast_forward_refspec(branch):              # 38e ·
            return halt_run("scouts branch push rejected")              # 38d ·
        if merge_forward_explicitly_requested():                        # 38f ·
            if not merge_into_open_direct_children_and_push(branch):   # 38g ·
                abort_merge_if_active()
                return halt_run("scouts child merge or push failed")   # 38d ·

    if not result.stopped_subtrees:                                    # 39 ·
        checkout(starting_branch)
    return result


def apply_serial_batches(findings, test_command, state):
    selected = findings                                                # 40 ·
    # 41 · Step 4 · Keep the developer's AI! instruction verbatim. It overrides
    #      the proposed patch and determines which worker to use.
    classified = classify_by_target_after_developer_override(selected)
    eligible, missing_sites = resolve_required_sites(classified)        # 42 ·
    outcomes = keep_open_and_report_missing_sites(missing_sites)         # 42a ·

    for batch in ordered_ready_batches(eligible):                       # 43 ·
        match batch.route:
            case "prose test":
                results = skip_planned_tests_that_cover_prose(batch)    # 43a ·
            case "no edit":
                results = prepare_answers_and_decisions(batch)         # 43a1 ·
            case "non-code":
                results = dispatch_direct_coder(batch)                  # 43b ·
            case "structure only":
                results = dispatch_refactor(batch)                      # 43c ·
            case "behavior or test":
                # 43d · Preserve planned test titles. Omit the unplanned-tests
                #       report item. Share proof only for equivalent patches.
                units = form_tdd_units_and_group_by_focused_runner(batch)
                results = run_task_cycle(units, test_command, task_label, logs)  # 43e ·

        if batch.dispatched:
            results = verify_per_finding_with_commit_diff_and_proof(results)  # 44 ·
        outcomes += record_batch_outcomes_and_hold_fixes(results)      # 45 ·

        if not any_batches_remain():                                   # 50 ·
            break
        advance_to_next_ready_batch()                                  # 50a ·
    return judge_findings_and_fixes(outcomes, state)               # 51 ·


def record_batch_outcomes_and_hold_fixes(results):
    findings = results.findings                                        # 46 ·
    outcomes = []
    for finding in findings:                                            # 49 ·
        match finding.verified_outcome:                                 # 47 ·
            case "LANDED_WITH_PROOF":
                outcomes.append(finding.save_pending_evidence())       # 47a ·
                continue
            case "ANSWER" | "SKIPPED" | "INVALID":
                outcomes.append(finding.save_proposed_decision())      # 47b ·
            case "failed":
                outcomes.append(finding.keep_mark_for_retry())          # 47c ·
                continue
        defer_final_record_and_keep_mark(finding)                      # 48 ·
    return outcomes


def judge_findings_and_fixes(outcomes, state):
    work = collect_answers_proof_and_saved_rulings(outcomes)            # 52 · Step 4.1
    while True:
        pending = work.findings_answers_and_fixes_needing_a_ruling()
        if pending:                                                     # 53 ·
            findings = dispatch_fresh_read_only_reviewer(pending, head())  # 53a ·
            confirm_new_or_disputed_ids_once_and_save_decision(work, findings, head())  # 53b ·
        if not work.permits_selected_repairs():                          # 54 ·
            break
        work = save_attempt_repair_and_queue_fresh_assessment(work)       # 54a ·
    tasklist.add_scouts_from_workers_and_judges()                       # 55 ·
    if work.has_unresolved_judgments_or_fixes():                              # 56 ·
        keep_marks_and_record_pending_evidence(work)                   # 56a ·
    failures = finalize_verified_results_and_append_eligible_records(work)  # 57 · Step 5
    if failures:
        record_append_problems_for_report(failures)                    # 57a ·
    if work.has_local_fixes and state.selected_reviews:                 # 58 ·
        work.reports = review_fix_diff(state.base, state.selected_reviews)  # 58a ·
    return results_for_caller(outcomes, work)                           # 58b ·


def close_run(arguments, results):
    findings_and_receipts = collect_range_receipts(results)            # 59 ·
    # 60 · Step 6 · For standalone runs, validate or reuse evidence for the
    #      final range. Report failures without fixing them. Report a missing command
    #      as a failure to run. Marked branches use their own checks. Send the command
    #      and deferred integration manifest to a qualified quality-gate caller.
    if not owns_final_validation(arguments):                          # 60 ·
        validation = hand_off_receipts(arguments, findings_and_receipts) # 60b ·
    elif missing_command_or_unexpected_changes():
        validation = report_unavailable()                              # 60d ·
    elif check_covers_intentional_edits():
        validation = run_directly_and_save_log_and_exit_code()         # 60c ·
    else:
        validation = proof_review_check_once(final_check_inputs())     # 60a ·
    record_eligible_unselected_findings_as_developer_skips(results)      # 61 ·
    report = compose_ledger_with_counts_timing_and_warnings(results, validation)  # 62 ·
    if arguments.invoked_by_skill:                                      # 63 ·
        return hand_back_ledger_and_evidence(report, validation)         # 63a ·
    print_final_report(report)                                         # 64 ·
```
