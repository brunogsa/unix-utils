---
# performance-check budget override, not part of the diagram itself.
# This file renders one flow twice - once as pseudo-code, once as a diagram - so
# its size is fixed by the skill's step count, and trimming to the bundled default
# would drop steps from the flow audit or drop a whole rendering.
# Parked in assets/ and never loaded by the model, so its words cost no context.
words-budget: 8192
lines-budget: 512
---

# quality-gate - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
# 1 · Entry (the §3 legs target 30 minutes or less; the clock script records each phase's start and end):
#     /quality-gate <spec> <plan> --tasks <ids> --base-ref <ref> --intent-dir <dir> --runs <n>
#     --auto | --report-only, or a batch-end dispatch.
def quality_gate(arg):
    if arg.retired_auto_solve:                              # 1a · the old flag name passed?
        halt("--auto-solve is retired; use --auto")         # 1b · STOP before any work: no file, no dispatch, no queue record
        return
    if arg.auto and arg.report_only:                        # 2 · both flags passed?
        halt("--auto and --report-only are a contradiction")  # 2a · STOP - not a precedence puzzle
        return
    # A flag means another skill dispatched this run: nobody answers a prompt (5a, 8a).
    flag_passed = arg.auto or arg.report_only

    if flag_passed:                                          # 3 · either flag passed?
        mode = "auto-solve" if arg.auto else "report-only"
    else:
        # 3a · Step 1 - ONE question first. Covers the refactor, auto-review,
        #      metrics and scout lenses ONLY - test-sdd applies on every run (§5.1).
        mode = ask("report only, or auto-solve (default)?")
    # 4 · Step 2 - arg paths by their spec_/plan_ prefix, else glob the CWD.
    specs, plans = resolve_spec_and_plan(arg)
    if len(specs) > 1 or len(plans) > 1:                     # 5 · multi-match?
        if flag_passed:                                      # 5a · nobody standing by?
            # 5b · a prompt would stall a batch-end caller: drop the multi-matched kind and say so
            specs, plans = drop_multi_matched_kind(specs, plans)
        else:
            specs, plans = ask_numbered_list(specs, plans)   # 5c · §1 already asked, so a human stands by
    in_git = inside_git_repo()                               # 6 · a git repo encloses CWD?
    if not in_git:
        # 6a · skip base-ref resolution, NEVER stop; only the metrics leg runs
        BASE_REF = None
    else:
        # 7 · Step 2 - from --base-ref when passed, else resolve-base-ref.sh:
        #     origin/HEAD, then local main, then local master.
        BASE_REF = arg.base_ref or sh("~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.sh")
        if base_ref_detection_failed(BASE_REF):              # 8 · detection failed?
            if flag_passed:                                  # 8a · nobody standing by?
                halt("base ref detection failed")            # 8b · no safe default the way a missing spec has
                return
            BASE_REF = ask("which branch to diff against?")  # 8c · ask which branch
    # ---- Step 3 - mint the run directory FIRST, export the pending scouts,
    #      then dispatch every leg in the SAME turn. ----    run_dir = sh("mktemp -d <scratchpad>/quality-gate.XXXXXX")       # 9 · minted before any dispatch; step 4.1 reuses it

    # 9a · with git, record the reviewed commit before any leg or fix moves HEAD;
    #      with no git there is no stamp and no §6.2
    reviewed = sh("git rev-parse HEAD") if in_git else None  # full SHA
    review_input = "all"                                     # the code the legs review
    if reviewed:
        stamp = find_stamp()                                 # 9b · description's Unreviewed commits, else newest complete verdict
        if stamp is None:
            pass                                             # 9b · first review, nothing said about a stamp
        elif is_usable(stamp, reviewed):                     # 9b · commit exists and is an ancestor of reviewed
            if reviewed == stamp and nothing_pending() and intent_unchanged():   # 9c
                print(f"head {short(reviewed)} already reviewed")                # 9e · no leg, no second guide
                return
            if reviewed == stamp and nothing_pending():
                pass                                         # 9d · the run's goal changed: full review, same commit
            else:
                # 9f · re-review: only the new diff, base-merge commits dropped
                review_input = sh(f"git log -p --cc --reverse {stamp}..{reviewed} --not {base_ref}")   # rereview.diff
                # a diff with no "diff --" line runs no leg; the verdict says so and the stamp still moves
        else:
            pass          # 9d · commit missing, left the history, or verdict missing:
                          #      full review; the verdict names the cause; posted findings are never raised again
    # 9g · read every intent source the PR has (references/intent-sources.md):
    #      spec, plan entry, PR title, description Context, ticket, stack position.
    intent = read_intent_sources()
    if intent.ticket_fetch == "not found":
        pass          # 9h · counts as no ticket; broken-reference finding, run continues
    elif intent.ticket_fetch == "failed":                    # 9i · 401, 403, 5xx twice, other
        halt("ticket fetch failed")                          # exit non-zero; no leg, no leg-failure finding, nothing posted
        return
    # 10 · export-open-scouts.py prints the count of pending [Scout] tasks.
    rc, out, err = sh_rc(f"~/unix-utils/configs/ai-docs/agents-cli/scripts/export-open-scouts.py {session_id} {run_dir}/open-scouts.md")
    open_scouts = None
    if rc != 0:                                              # 10a · export failed?
        # 10b · the scout leg is not dispatched; a failing outcome, never a clean one
        scout_report = f"scout leg: FAIL (export exited {rc}: {err})"
    else:
        open_scouts = int(out)
        if open_scouts == 0:                                 # 11 · no pending scout?
            # 11a · the scout leg is not dispatched; a missing task directory is reported apart
            scout_report = ("scout leg: not run (no pending scout)" if exists(f"~/.claude/tasks/{session_id}/")
                            else f"scout leg: not run (no task directory for session {session_id})")
    # 11b · before each leg, retry or checker run: check-machine-headroom.py must
    #       exit 0 (GO); --wait blocks with backoff, re-run it up to 3 calls (30 minutes),
    #       then count one failed run.
    wait_until(lambda: sh_rc("~/unix-utils/configs/ai-docs/agents-cli/scripts/check-machine-headroom.py --wait")[0] == 0,
               calls=3)
    # 11c · check the --risk-tier-file file; use its tier on a match, otherwise re-rate
    #       with review-risk and store it with write; a failed re-rating counts as High.
    #       N, the run count of the legs that repeat - 12a, 12b, 12k - is 1 at every tier unless the developer passes --runs (cost cap); the tier sets leg 12k's evidence depth.
    tier = tier_from_file(risk_tier_file, reviewed_sha, concern) or rate_and_store(branch_diff, default="High")
    # Independent report-only passes, no ordering between them. Each leg IS
    # the fresh-context reviewer, so none of them spawns a nested one.
    legs = dispatch_parallel(background=True, legs=[
        ("code-reviewer", "refactor",    "refactor/SKILL.md",    f"verdict_refactor_{branch}_{ts}.md"),      # 12a · leg dispatch, N runs after the 11c rating
        ("code-reviewer", "auto-review", "auto-review/SKILL.md", f"verdict_auto-review_{branch}_{ts}.md"),   # 12b · leg dispatch
        # 12c · scoped by --tasks (derived by get-plan-tasks-for-branch.py when omitted), passed --out-dir run_dir, dispatched ONLY when a plan resolved.
        ("test-reviewer", "test-sdd",    "test-sdd/SKILL.md",    f"{run_dir}/verdict_test-sdd_{branch}_{ts}.md"),
        # 12d · scout-leg.md: classifies each pending scout in-goal or off-goal;
        #       dispatched ONLY when open_scouts > 0; report-only, never edits the tasklist.
        ("code-reviewer", "scout",       "references/scout-leg.md", f"{run_dir}/scout-leg_{ts}.md + scout-classification.md"),
        # 12e · the metrics-review skill, run by MAIN, dispatches the lens agent
        #       (metrics-lens.md) with run_dir, BASE_REF and HEAD; runs plan-less too;
        #       a metrics-tool-inspector runs only when the tool map has no entry for
        #       this repo. Main then runs check-metrics-judge-coverage.py; non-zero
        #       after one re-dispatch fails the leg.
        ("code-reviewer", "metrics",     "metrics-review",       f"{run_dir}/verdict_metrics_{ts}.md + metrics-judge_{ts}.md"),
        # 12i · change-coupling: MAIN runs find-change-coupling.py, no agent; report-only.
        ("main",          "change-coupling", "code-review-pipeline/scripts/find-change-coupling.py", "stdout"),
        # 12j · applied like the other legs, except [Pre-Existing] findings.
        ("code-reviewer", "agents-md-compliance", "code-review-pipeline/references/agents-md-compliance-leg.md", f"{run_dir}/agents-md-compliance_{ts}.md"),
        # 12k · report-only; N runs after the 11c rating; judges every agreed proof item on every tier, a NOT PROVEN line is an Important finding that fails its item and blocks nothing; each writes an evidence section, main copies them into the CWD once after all return.
        ("code-reviewer", "verification-evidence", "code-review-pipeline/references/verification-evidence-leg.md", f"{run_dir}/verification-evidence_{ts}.md + evidence-section_{ts}.md"),
    ] if in_git else [metrics_leg_only])
    # 12f · hook: check-reviewer-writes. Each leg is told /tmp is writable.
    # 12g · a leg's tooling ask is handled by MAIN, never the subagent:
    #      12h · main fixes the tool without asking, in every mode, and resumes
    #            the leg only after the fixed tool runs.
    for leg in legs:                                         # 13 · Step 4
        for run in leg.runs:
            # 13a · a failed run or a missing or empty file: re-dispatch THAT
            #       run once, alone, after a headroom GO.
            if run.failed or not present_and_non_empty(run.verdict_path):
                redispatch_once(run)
                if run.failed or still_missing(run):
                    # 13b · the other runs still merge; found-by counts only finished runs
                    append(f"{run_dir}/leg-failures.md", f"{leg} run {run.n}: {run.reason}")
        if not any_finished_run(leg):
            # 13c · an Important finding names the leg and says its checks were not reviewed
            flag_important(leg)
        # 13a · never report from a capped return message - always from the file
    # ---- 14 · Step 4.1 - merge the legs' files into ONE verdict, on every run. ----
    rendered = first(run_dir, "verdict_metrics_*.md", "verdict_quality-gate_no-git_*.md")        # full render: the metrics judge's input, stays in run_dir
    tooling = first(run_dir, "tooling_metrics_*.md")         # copied verbatim and FIRST: only non-zero tooling subsections, entries 1..k, no severity tag
    sources = [l.verdict_path for l in (refactor_leg, auto_review_leg, test_sdd_leg, scout_leg, judge_file)
               if present_and_non_empty(l.verdict_path)]     # + run_dir/detector-edits.md when main committed one
    merged = None
    if not sources and not rendered:
        pass                                                 # 14a · no leg produced a file - skip the step
    else:
        merged_path = sh('date "+verdict_quality-gate_<branch>_%Y-%m-%d_%H:%M.md"')   # or ..._no-git_<ts>.md
        # 14b · main counts each source's findings itself, fence-aware, BEFORE
        #       dispatching; k = the tooling file's numbered entries (0 with none).
        #       ONE fresh code-reviewer, foreground, given the source paths
        #       (never a glob), k and merge-review-verdicts.md writes ONLY
        #       run_dir/merged-findings.md, numbered from k+1.
        k = count_findings_fence_aware(tooling)
        input_counts = {s: count_findings_fence_aware(s) for s in sources}
        dispatch_foreground("code-reviewer", sources, k, f"{run_dir}/merged-findings.md", "merge-review-verdicts.md")
        # 14c · main assembles; leg-failures.md joins the cat only when a run
        #       failed; a failed write exits non-zero and prints merged-findings.md.
        sh(f"cat {run_dir}/stamp.md {tooling} {run_dir}/leg-failures.md {run_dir}/merged-findings.md | write-atomically.py {merged_path}")
        if merge_verified(merged_path, sources, k):          # 14d · main checks, without reading the file
            # 14d · non-empty, body and prose checkers exit 0 (a prose hit
            #       re-dispatches the merge agent ONCE), count == k + summed
            #       input_counts + one per leg with no finished run - absorbed,
            #       and no heading lacks exactly one lens tag.
            move(refactor_and_auto_review_files, run_dir)    # 14e · never delete; record moved paths for the report
            merged = merged_path
            # 14f · delete each in-goal scout task named by a **Scout task** line;
            #       an in-goal id with no such line stays and the report names it.
            for task_id in scout_task_lines(merged):
                task_update(task_id, status="deleted")
        else:
            move(merged_path, run_dir)                       # 14g · fallback: every source file goes back to CWD
            # 14g · as this run's output, no scout task is deleted, and the report says so.
    # ---- Step 4.2 - the Fix-or-Skip judge, auto-solve only ----
    if mode == "auto-solve":                                 # 15 · auto-solve?
        if not merged:                                       # 15a · did the merge pass?
            judge_report = "judge: not run (merge fell back)"     # 15b · apply test-sdd only
        else:
            # 15c · main copies the merged file to run_dir/pre-judge.md, then
            #       dispatches ONE code-reviewer (foreground) with fix-judge.md §1:
            #       it rules every finding Fix or Skip.
            copy(merged, f"{run_dir}/pre-judge.md")
            dispatch_foreground("code-reviewer", merged, "fix-judge.md#1")
            if not judge_checks_pass(merged):                # 15d · no line deleted, apply-list check, body checker
                # 15e · restore: cat pre-judge.md | write-atomically.py merged,
                #       then re-dispatch the judge ONCE with the failure output.
                restore(merged, f"{run_dir}/pre-judge.md")
                dispatch_foreground("code-reviewer", merged, "fix-judge.md#1")
                if not judge_checks_pass(merged):            # 15f · still failing?
                    restore(merged, f"{run_dir}/pre-judge.md")    # 15g · apply test-sdd only; no
                    judge_report = "judge: FAIL (<reason>)"       #       fallback apply of the other lenses
            if judge_checks_passed_on_either_try:            # 15h · file each **Scout task** line in the
                for line in scout_task_lines(judge_reply):   #       judge's reply as one [Scout] tasklist entry
                    task_create(f"[Scout] {line}")
    # ---- 16 · Step 5 - assemble the whole apply list. ----
    apply_list = []
    if plans and merged_or_test_sdd_file_has_test_sdd_findings:
        # 16a · Step 5.1 - every finding get-test-sdd-dispatch-list.py prints
        #       enters unconditionally, report-only as on auto-solve. A planned
        #       test over prose still enters, annotated SKIPPED. The
        #       unplanned-tests finding is reported for the human.
        apply_list += get_test_sdd_dispatch_list(merged or test_sdd_leg.verdict_path)

    if mode == "auto-solve":                                 # 16b · Step 5.2 - mode?
        # 16d · the numbers get-fix-apply-list.py prints for the judge's Fix
        #       rulings (refactor, auto-review, metrics and scout findings);
        #       no tooling entry enters, only [metrics] judge findings.
        apply_list += get_fix_apply_list(merged)
    else:
        # 16c · Report-only - nothing else contributes.
        pass
    print(apply_list)                                        # 16e · the whole list, one line per finding, before applying
    if not apply_list:                                       # 17 · apply list empty?
        # a run with nothing to apply skips §6 entirely and
        # closes straight from what this run resolved (19a still runs).
        list_unreviewed_and_refresh(reviewed)                # 19a
        return report(ledger=None)
    # ---- 18 · Step 6 - hand the WHOLE apply list to /address-verdicts in
    #      ONE invocation, in THIS session (never a subagent). Applying is
    #      that skill's job, not this one's. ----
    test_cmd = resolve_test_command()                        # 18a · nothing left for the callee to guess
    ledger = skill("address-verdicts",                       # 18b · invoked in this session
                   findings=apply_list, auto=True,            # 18c · explicit ids + file paths, never a severity floor; 18d · --auto
                   test_cmd=test_cmd)                          # 18e · nothing left to infer
    # 18f · a scout found while applying goes to the tasklist; the scout leg never re-runs.
    # 18g · it owns the tasklist seeding, lens routing, verify, commit and the [Done] / APPLIED / SKIPPED annotation.
    # 19 · Step 6.1 - the fix review over every applied commit is DISABLED
    #      since 2026-11-17 (the user is finding out what makes a run slow).
    #      Skipped; the report says "fix review: disabled".
    # 19a · Step 6.2 - with a recorded reviewed commit: append "## Unreviewed
    #       commits" to the verdict; refresh the PR description only when the
    #       developer ran /quality-gate, an open PR exists and they confirm
    #       (their own --auto confirms: push the fix commits, then write);
    #       skip it when the description holds a later stamp.
    list_unreviewed_and_refresh(reviewed)
    # 20 · Step 7 - close with a report that OPENS with the clock script's
    #      timing report (phase, start, end, minutes; last row = total vs
    #      the 30-minute §3 legs target, slowest phase named), pasted verbatim.
    #      Then report each item references/final-report.md lists.
    return report(ledger)
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. The §3 legs target 30 minutes or less; the clock script<br/>records each phase's start and end<br/><br/>/quality-gate &lt;spec&gt; &lt;plan&gt; --tasks &lt;ids&gt; --base-ref &lt;ref&gt;<br/>--intent-dir &lt;dir&gt; --runs &lt;n&gt; --auto | --report-only<br/><br/>or another skill's batch-end dispatch"]):::start
  n1a{"1a. The retired --auto-solve passed?"}
  n1b(["1b. STOP before any work: print<br/>--auto-solve is retired; use --auto.<br/>No file changed, nothing dispatched, no queue record"])
  n2{"2. Both --auto and<br/>--report-only passed?"}
  n2a(["2a. STOP - contradiction, not a<br/>precedence puzzle. Print and halt."])
  n3{"3. Either --auto or<br/>--report-only passed?"}
  n3a["3a. Step 1 · ONE question, before anything else:<br/>report only or auto-solve (default)?<br/>Covers the refactor, auto-review, metrics and scout lenses ONLY -<br/>test-sdd applies on every run that dispatches it (§5.1)"]:::gate
  n4["4. Step 2 · Resolve spec + plan: arg paths by<br/>spec_/plan_ prefix, else glob CWD"]
  n5{"5. More than one spec, or more than one plan?"}
  n5a{"5a. Either flag passed on the<br/>command line? (nobody standing by)"}
  n5b["5b. Drop the multi-matched kind and say so,<br/>exactly as a zero match resolves"]
  n5c["5c. Prompt with a numbered list;<br/>the user picks which files feed the run"]:::gate
  n6{"6. Does a git repo enclose CWD?"}
  n6a["6a. No git - skip base-ref resolution, NEVER stop.<br/>Only the metrics leg runs; the merged file is no-git"]:::state
  n7["7. Step 2 · Resolve BASE_REF from --base-ref when passed,<br/>else resolve-base-ref.sh: origin/HEAD, then local main, then local master"]
  n8{"8. Base ref detection failed<br/>(none of the three found)?"}
  n8a{"8a. Either flag passed on the<br/>command line? (nobody standing by)"}
  n8b(["8b. STOP the run and print what failed -<br/>no safe default the way a missing spec has"])
  n8c["8c. Ask which branch to diff against"]:::gate
  n9["9. Step 3 · Mint RUN_DIR (mktemp -d scratchpad/quality-gate.XXXXXX)<br/>BEFORE any dispatch; step 4.1 reuses it"]:::state
  n9a{"9a. Step 3 · Git repo? Record REVIEWED (git rev-parse HEAD)<br/>before any leg or fix can move HEAD.<br/>No git: no stamp and no step 6.2"}
  n9b{"9b. references/re-review.md §1 · Stamp found and usable<br/>(commit exists, ancestor of REVIEWED)?"}
  n9c{"9c. REVIEWED equals the stamp, no write pending?"}
  n9d["9d. Full review. The verdict names the cause: commit missing, stamp left<br/>the history, verdict file missing, or the run's goal changed.<br/>Posted findings are never raised again"]:::state
  n9e(["9e. Intent unchanged: print head SHA already reviewed.<br/>Run no leg, post no second guide, and stop"]):::gate
  n9f["9f. Re-review: write RUN_DIR/rereview.diff<br/>(git log -p --cc --reverse stamp..REVIEWED --not BASE_REF).<br/>Legs review only that diff; findings already raised are not raised again.<br/>A diff with no line starting #quot;diff --#quot; runs no leg, and the stamp still moves"]:::state
  n10["10. Run export-open-scouts.py with the session id and<br/>RUN_DIR/open-scouts.md; it prints the pending Scout count"]:::hook
  n10a{"10a. Export exited non-zero?"}
  n10b["10b. Do not dispatch the scout leg;<br/>the report reads scout leg: FAIL (export exited rc)"]
  n11{"11. Count is 0?"}
  n11a["11a. Do not dispatch the scout leg; the report reads<br/>scout leg: not run (no pending scout), or (no task directory for session id)"]
  n11b{"11b. check-machine-headroom.py exits 0 (GO)?<br/>Run it with --wait (backoff), up to 3 calls (30 minutes),<br/>then count the held leg or run as one failed run"}:::gate
  n11c["11c. Check the --risk-tier-file file: use its tier on a match,<br/>otherwise re-rate with review-risk and store it with write;<br/>a failed re-rating counts as High.<br/>N, the run count of the legs that repeat (12a, 12b, 12k), is 1 at every tier<br/>unless the developer passes --runs; the tier sets the evidence depth of 12k. stamp.md gets Tier and Runs lines"]:::skill
  subgraph legs["12. Step 3 · Dispatch every leg in the SAME turn - independent report-only passes. Each leg IS the fresh-context reviewer, so none spawns a nested one."]
    direction TB
    n12a["12a. code-reviewer · reads refactor/SKILL.md (no --metrics)<br/>N runs after 11c (agent-pinned, background, ∥)<br/>→ verdict_refactor_&lt;ts&gt;.md"]:::dispatch
    n12b["12b. code-reviewer · reads auto-review/SKILL.md (no --metrics)<br/>(agent-pinned, background, ∥)<br/>→ verdict_auto-review_&lt;ts&gt;.md"]:::dispatch
    n12c["12c. test-reviewer · reads test-sdd/SKILL.md, scoped by --tasks<br/>(omitted: main derives it; non-zero exit = no leg, FAIL), --out-dir RUN_DIR<br/>(agent-pinned, background, ∥) → RUN_DIR/verdict_test-sdd_&lt;ts&gt;.md<br/>ONLY when a plan resolved"]:::dispatch
    n12d["12d. code-reviewer · follows references/scout-leg.md<br/>(agent-pinned, background, ∥): classifies each pending scout in-goal or off-goal,<br/>report-only → RUN_DIR/scout-leg_&lt;ts&gt;.md + scout-classification.md<br/>ONLY when the export count is above 0"]:::dispatch
    n12e["12e. Main runs the metrics-review skill (no-git or not, plan or no plan),<br/>which dispatches the read-only metrics-tool-inspector (Explore) only when the<br/>tool map has no entry for this repo, then a code-reviewer following<br/>metrics-lens.md with RUN_DIR, BASE_REF, HEAD (background, ∥)<br/>→ RUN_DIR/verdict_metrics_&lt;ts&gt;.md + metrics-judge_&lt;ts&gt;.md.<br/>Main runs check-metrics-judge-coverage.py; non-zero after one re-dispatch fails the leg"]:::dispatch
    n12i["12i. Main runs find-change-coupling.py (change-coupling leg, no agent, ∥)<br/>→ stdout; report-only"]:::dispatch
    n12j["12j. code-reviewer · follows agents-md-compliance-leg.md<br/>(agent-pinned, background, ∥) → RUN_DIR/agents-md-compliance_&lt;ts&gt;.md;<br/>applied like the other legs, except Pre-Existing findings"]:::dispatch
    n12k["12k. code-reviewer · follows verification-evidence-leg.md, N runs after the 11c rating<br/>(agent-pinned, background, ∥) → RUN_DIR/verification-evidence_&lt;ts&gt;.md<br/>+ evidence-section_&lt;ts&gt;.md; report-only.<br/>Judges every agreed proof item on every tier, Low included;<br/>a NOT PROVEN line is an Important finding that fails its item, never blocks the delivery"]:::changed
  end
  n12f["12f. Hook: check-reviewer-writes.<br/>Each leg is told /tmp is writable"]:::hook
  n12g{"12g. Does a leg report a tooling ask?<br/>MAIN fixes the tool, never the subagent"}
  n12h["12h. Main fixes the tool without asking, in every mode.<br/>The leg resumes only after the fixed tool runs"]:::gate
  n13{"13. Step 4 · Each leg run finished: no error, rate limit,<br/>turn cap or 30 minutes of silence, and its file<br/>present and non-empty?"}
  n13a["13a. Re-dispatch THAT run ONCE, alone, after a headroom GO.<br/>Never report from a capped return message"]:::dispatch
  n13b{"13b. Retry finished?"}
  n13c["13c. Retry failed too: write the leg, run number and reason<br/>to RUN_DIR/leg-failures.md; the leg merges its finished runs"]:::gate
  n13d["13d. A leg with no finished run: an Important finding names<br/>the leg and says its checks were not reviewed"]:::gate
  subgraph merge["14. Step 4.1 · Merge the legs' files into ONE verdict_quality-gate_&lt;branch&gt;_&lt;ts&gt;.md - on every run."]
    direction TB
    n14{"14. Did any leg produce a file?"}
    n14a["14a. None did - skip the merge"]
    n14b["14b. Record the source paths; k = main's fence-aware count of the<br/>tooling_metrics file's numbered entries (0 with none); main counts each source too.<br/>Dispatch ONE code-reviewer (fresh context, foreground) with exactly those paths<br/>- never a glob - k and merge-review-verdicts.md. It writes ONLY<br/>RUN_DIR/merged-findings.md, numbered from k+1"]:::dispatch
    n14c["14c. Main assembles: cat stamp.md tooling leg-failures.md merged-findings.md<br/>| write-atomically.py merged path (leg-failures.md only when a run failed);<br/>a killed write leaves no partial verdict, and a failed write<br/>exits non-zero and prints merged-findings.md to stdout"]:::state
    n14d{"14d. Main verifies without reading the file:<br/>non-empty, body and prose checkers exit 0 (a prose hit<br/>re-dispatches the merge agent ONCE first),<br/>count == k + input counts + one per leg with no finished run - absorbed,<br/>no heading without exactly one lens tag (fence-aware)?"}
    n14e["14e. Pass - MOVE (never delete) the refactor and auto-review files into RUN_DIR.<br/>Record the moved paths for the report"]:::state
    n14f["14f. Delete each in-goal scout task named by a Scout task line<br/>in the merged file; an in-goal id with no such line stays<br/>in the tasklist and the report names it"]:::state
    n14g["14g. Fail - every source file goes back to CWD as this run's output;<br/>the failed merged file moves into RUN_DIR; no scout task is deleted"]:::gate
    n14 -->|"no"| n14a
    n14 -->|"yes"| n14b --> n14c --> n14d
    n14d -->|"yes"| n14e --> n14f
    n14d -->|"no"| n14g
  end

  subgraph judge["15. Step 4.2 · Fix-or-Skip judge - auto-solve only, when the merge passed"]
    direction TB
    n15{"15. Mode is auto-solve?"}
    n15a{"15a. Did the merge pass (no fallback)?"}
    n15b["15b. judge: not run (merge fell back) -<br/>apply test-sdd only"]:::gate
    n15c["15c. Main copies the merged file to RUN_DIR/pre-judge.md, then dispatches<br/>ONE code-reviewer (fresh context, foreground) with fix-judge.md §1.<br/>It rules every refactor, auto-review, metrics and scout finding Fix or Skip"]:::dispatch
    n15d{"15d. Main's checks pass: no line deleted or changed,<br/>get-fix-apply-list.py --check exits 0, body checker exits 0?"}
    n15e["15e. Restore pre-judge.md over the merged file,<br/>then re-dispatch the judge ONCE with the failure output"]:::dispatch
    n15f{"15f. Checks pass now?"}
    n15g["15g. Restore pre-judge.md again, apply test-sdd only,<br/>report judge: FAIL (reason); no fallback apply of the other lenses"]:::gate
    n15 -->|"yes"| n15a
    n15a -->|"no"| n15b
    n15a -->|"yes"| n15c --> n15d
    n15d -->|"no"| n15e --> n15f
    n15f -->|"no"| n15g
    n15h["15h. File each Scout task line in the judge's reply<br/>as one [Scout] tasklist entry"]:::state
    n15d -->|"yes"| n15h
    n15f -->|"yes"| n15h
  end

  subgraph applylist["16. Step 5 · Assemble the apply list - two groups enter on different terms."]
    direction TB
    n16a["16a. Step 5.1 · Every finding get-test-sdd-dispatch-list.py<br/>prints enters the apply list UNCONDITIONALLY, report-only exactly as auto-solve.<br/>A planned test over prose still enters; address-verdicts marks it SKIPPED.<br/>The unplanned-tests finding is reported for the human, never applied"]
    n16b{"16b. Step 5.2 · Mode == auto-solve?"}
    n16c["16c. Report-only - nothing else contributes,<br/>including trivially-safe findings"]
    n16d["16d. Auto-solve - add the numbers get-fix-apply-list.py prints for the judge's<br/>Fix rulings; no tooling entry enters, only [metrics] judge findings"]
    n16e["16e. Print the composed list, one finding per line,<br/>before applying anything"]
    n16a --> n16b
    n16b -->|"report-only"| n16c --> n16e
    n16b -->|"auto-solve"| n16d --> n16e
  end

  n17{"17. Step 6 · Apply list empty?"}

  subgraph delegate["18. Step 6 · Hand the WHOLE apply list to /address-verdicts in ONE invocation - never one call per lens. Applying is NOT this skill's job."]
    direction TB
    n18a["18a. Resolve the repo's test command<br/>(package.json script, Makefile target, its CLAUDE.md)<br/>so the callee has nothing left to guess about"]
    n18b["18b. Invoke /address-verdicts IN THIS SESSION, never wrapped in a subagent:<br/>permission prompts render only in the main session"]:::skill
    n18c["18c. Pass the apply list as EXPLICIT ids with their verdict file paths,<br/>never a severity floor"]
    n18d["18d. Pass --auto: nobody is standing by, on either mode,<br/>so the AI judge rules an ambiguous finding"]:::gate
    n18e["18e. Pass --test-cmd, so its own inference has nothing left to guess"]
    n18f["18f. A scout found while applying goes to the tasklist;<br/>the scout leg never re-runs in this run, so the run never loops"]:::state
    n18g["18g. It owns the tasklist seeding, lens routing, verify, commit<br/>and the [Done] / APPLIED / SKIPPED annotation"]:::state
    n18a --> n18b --> n18c --> n18d --> n18e --> n18f --> n18g
  end

  n19["19. Step 6.1 · Fix review over every applied commit:<br/>DISABLED since 2026-11-17. Skip it; the report says<br/>fix review: disabled"]:::gate
  n19a["19a. Step 6.2 · With a recorded REVIEWED: append ## Unreviewed commits to the verdict.<br/>Refresh the PR description only when the developer ran /quality-gate<br/>themselves, an open PR exists and they confirm;<br/>their own --auto confirms: push the fix commits, then write;<br/>leave it alone when it holds a later stamp;<br/>re-read the PR state before the push: merged or closed pushes nothing<br/>and opens §7 with a warning; any unpushed fix commit is a §7 warning"]:::state
  n20(["20. Step 7 · Close with a report that opens with the clock script's report<br/>(phase, start, end, minutes; slowest phase named). Then read<br/>references/final-report.md and report each item it lists: verdict paths,<br/>metrics results, findings by outcome, judge and fix-review status,<br/>what /address-verdicts skipped or failed, and the scout leg"])
  n1 --> n1a
  n1a -->|"yes"| n1b
  n1a -->|"no"| n2
  n2 -->|"yes"| n2a
  n2 -->|"no"| n3
  n3 -->|"yes"| n4
  n3 -->|"no"| n3a --> n4
  n4 --> n5
  n5 -->|"no"| n6
  n5 -->|"yes"| n5a
  n5a -->|"yes"| n5b --> n6
  n5a -->|"no"| n5c --> n6
  n6 -->|"no"| n6a --> n9
  n6 -->|"yes"| n7 --> n8
  n8 -->|"no"| n9
  n8 -->|"yes"| n8a
  n8a -->|"yes"| n8b
  n8a -->|"no"| n8c --> n9
  n9 --> n9a
  n9a -->|"no git"| n10
  n9a -->|"git"| n9b
  n9b -->|"no stamp: first review"| n10
  n9b -->|"not usable"| n9d
  n9b -->|"usable"| n9c
  n9c -->|"yes, intent unchanged"| n9e
  n9c -->|"yes, intent changed"| n9d
  n9c -->|"no: new commits or pending write"| n9f
  n9d --> n10
  n9f --> n10
  n10 --> n10a
  n10a -->|"yes"| n10b
  n10a -->|"no"| n11
  n10b --> n11b
  n11 -->|"yes"| n11a
  n11 -->|"no"| n11b
  n11a --> n11b
  n11c --> n12a
  n11b --> n11c
  n11c --> n12b
  n11c --> n12k
  n11b --> n12i
  n11b --> n12j
  n11b --> n12c
  n11b --> n12e
  n11b -->|"count above 0"| n12d
  n12d -.->|"guards"| n12f
  n12a -.->|"guards"| n12f
  n12b -.->|"guards"| n12f
  n12c -.->|"guards"| n12f
  n12e -.->|"guards"| n12f
  n12e --> n12g
  n12g -->|"no ask"| n13
  n12g -->|"ask"| n12h --> n13
  n12a --> n13
  n12b --> n13
  n12c --> n13
  n12d --> n13
  n12i --> n13
  n12j --> n13
  n12k --> n13
  n13 -->|"yes"| n14
  n13 -->|"no"| n13a --> n13b
  n13b -->|"yes"| n14
  n13b -->|"no"| n13c --> n13d --> n14
  n14a --> n15
  n14f --> n15
  n14g --> n15
  n15 -->|"no"| n16a
  n15b --> n16a
  n15h --> n16a
  n15g --> n16a
  n16e --> n17
  n17 -->|"yes"| n19a
  n17 -->|"no"| n18a
  n18g --> n19 --> n19a --> n20

  subgraph Legend["Legend"]
    lg1["changed step"]:::changed
  end

  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
