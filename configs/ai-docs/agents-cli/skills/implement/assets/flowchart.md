---
# performance-check budget overrides, not part of the diagram itself.
# This file's size is fixed by the number of steps the skill actually has, and
# it renders each step twice - once as pseudo-code, once as a diagram node - so
# trimming to the bundled defaults would drop steps from the flow audit or drop
# a whole rendering. Two renderings is the point: they cross-check each other.
# Parked in assets/ and never loaded by the model, so its words cost no context.
words-budget: 8192
lines-budget: 1024
---

# implement - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

## Pseudo-code

Python-shaped for readability only; nothing here is runnable, and the function names stand for orchestrator actions, not real APIs.

```python
# 1 · Entry: /implement <task-ids> | <PR-label(s)> [--auto]
#     or natural language ("let's implement that") when plan_<slug>.md exists.
def implement(arg):
    load_skill("evidence-standards")
    plan, spec = locate_plan_and_spec()                    # 2 · §1.1, CWD top-level glob
    if not plan:                                            # 3
        return stop("no plan given")                       # 3a
    # 4 · §1.2 - pre-flight DEFAULTS, stated in chat as one assumptions block
    #     before the first dispatch, never asked: worktree no · stacked no
    #     · quality-gate tail yes, auto-fix yes · repo-green gate yes (runs
    #     BOTH the full-suite baseline AND the batch-end gate, or neither)
    #     · base branch = resolve-base-ref.sh · draft PR yes, unless the
    #     repo's CLAUDE.md says commit straight to the default branch.
    #     · An explicit developer choice in the invocation or conversation
    #       overrides its default - read, never asked.
    #     · Ticket ID resolves by create-pr's ticket-id rule without asking;
    #       left open → "none", said in the block. pr-creator cannot ask,
    #       so 37b3's dispatch passes the ID or "none".
    #     · Only plan pick / plan path (§1.1) are asked - no default exists.
    #       Under --auto neither is asked: the run stops with an error
    #       naming "plan pick" or "plan path", before any dispatch.
    answers = state_defaults_and_overrides()                # 4

    # 5-9 · §1.2 - stacked delivery (one PR per task, layered) is OPT-IN: it
    #      turns the whole unit strictly sequential, so only a run whose
    #      developer explicitly asked for the stack pays that. On the default
    #      'no' nothing below runs and the reference is never loaded.
    if not answers.stacked:                                 # 5
        stack_choice = not_stacked()                        # 5a · the unit ships as
                                                              #      ONE PR, its tasks
                                                              #      commits inside it
    else:
        load("references/stacked-by-task.md")               # 6 · only on a request
        if not gh("stack", "--help"):                       # 7 · exits non-zero:
            stack_choice = forced_non_stacked(              # 7a   extension missing
                reason="gh-stack extension not installed")
        else:
            verdict = run("resolve-task-order.sh", plan, arg.task_ids)   # 8
            if verdict.exit_code == 1:
                stack_choice = forced_non_stacked(          # 8a · a task has 2+
                    reason=verdict.stderr)                  #      in-scope parents
                                                              #      (a true join);
                                                              #      surfaced verbatim
            elif verdict.exit_code == 2:
                return stop(verdict.stderr)                 # 8b · usage/parse error,
                                                              #      same as any other
                                                              #      pre-flight failure
            else:
                stack_choice = stacked(layer_order=verdict.stdout)

        # 9 · §1.2 - an ask-me call, only on this opt-in, still before
        #     any dispatch: confirm or reorder the topological layer order (ties
        #     lowest-id-first; only another DAG-valid order is accepted), or -
        #     when 7a/8a fired - confirm the forced non-stacked run, naming which
        #     gate did it. Neither gate is overridable by the stacked request.
        stack_choice = confirm_in_follow_up_call(stack_choice)   # 9

    # 10 · §1.3 - re-validate ALL THREE checks ONCE, before any execution.
    if not (check_tasks_dag(plan) and check_pr_dag(plan)     # 11
            and check_pr_task_projection(plan)):
        return stop(script_stderr_verbatim)                 # 11a · fix the plan, re-invoke

    if answers.worktree:                                    # 12
        load("references/worktree-setup.md")                # 12a
        enter_worktree(symlink=[plan, spec], copy=[".env*"])    # 12b · §1.4

    if arg.is_pr_labels:                                    # 13
        load("references/pr-awareness.md")                  # 13a
        units = [get_pr_tasks(label) for label in arg.labels]   # 13b · §1.5
        # 13c · §1.5 - decide the CROSS-UNIT stack mode ONCE: a PR with 2+ parents
        #      (diamond) → merge; linear AND the gh-stack extension installed
        #      → native; else merge. Independent of 5-9's per-task stack_choice,
        #      which decides delivery WITHIN one unit, not chaining BETWEEN units.
        #      Recorded as a Mode: line under the plan's PR Breakdown heading.
        plan.record_stack_mode(decide_cross_unit_stack_mode(units))
    else:
        units = [Unit(arg.task_ids)]                        # the whole batch is one unit

    # 14 · §1.6 - capture a full-suite green baseline, only when §1.2's
    #     repo-green gate is on; runs once worktree (12b) and
    #     PR-label resolution (13b) have settled.
    if answers.repo_green_gate:                             # 14
        load("references/full-suite-baseline.md")           # 14a
        state.baseline = capture_full_suite_baseline()       # 14b · full lint + full test
                                                              #      suite; log PATH + failing
                                                              #      signatures only, never content

    # 15 · §2.1 + 16 · §2.2 - seed the WHOLE run upfront, in execution order:
    #     ALL PRs, each PR's tasks before its own batch-end reminders.
    for unit in units:
        for task in unit.tasks:
            task_create(f"{unit.label} · {task.id}. {task.title}",
                        status="in_progress" if is_first_of_run(task) else "pending")
            # tasklist carries status ONLY - attempts, gates and SHAs live in the JSON.
        for step in BATCH_END_STEPS:      # FOUR separate entries:
            task_create(f"[Reminder] {step}")
            # 16a · 1/4 push the branch(es); record it in the PR entry; draft PR when wanted
            # 16b · 2/4 quality-gate tail, auto-fix or report-only per §1.2 (opt-in)
            # 16c · 3/4 repo-green gate, fix-loop until green (opt-in)
            # 16d · 4/4 re-push + PR-body refresh when 16b/16c landed commits;
            #           package print, closing review notification
            # Never one chain: a combined entry has one completed flag, so a
            # step-level skip would have nowhere to land.

    # 17 · §2.3 - durable state NOW, kept current as the run goes.
    for unit in units:
        write_json(f"/tmp/implement_{session_id}{unit.suffix}.json",
                   phase="tasks", start_sha=head(), batch_base_sha="",
                   quality_gate={"wanted": answers.quality_gate_tail,
                                 "auto_fix": answers.auto_fix},   # default true
                   stack={"wanted": stack_choice.wanted,        # this unit's confirmed
                          "order": stack_choice.layer_order,    # layer order (§3.4 advances
                          "refused": stack_choice.forced_reason})  # through it) + which gate,
                                                                     # if any, forced it off
    notes = create(f"{scratchpad_dir}/notes.md")  # harness scratchpad dir, never /tmp
    # Interrupted task execution restarts with a fresh state file.
    # 17a · EXCEPT phase "watching": report the watch "interrupted" (unreviewed fix
    #       SHAs listed), write phase "presented", push and resume nothing.

    # 46 · a task-ids run has one unit; a PR-label run repeats §3-§8 per PR, in order.
    for unit in units:
        run_unit(unit)

    return  # 49 · invocation ends
            # 49a · Stop hook releases only on
            #       phase "presented" or "halted"


def run_unit(unit):
    if unit.is_pr and need_git_checkout(plan, unit.label):  # 18
        load("references/pr-branch-creation.md")            # 18a
        create_branch(unit)   # 18b · §3.1 - ONCE, here. Never mid-loop, never a subagent.
        # 18b · When `git branch -d` refuses to delete a half-built branch, ask the
        #       user; under --auto, stop with an error naming that question.

    state.batch_base_sha = head()                           # 19 · §3.2
    recap(git_log(base_branch, "HEAD"), read="COMMIT MESSAGES, not the diff")

    tasks = exact_match(unit.task_ids, plan.headings)       # 20 · §3.3
    # A prefix matching two headings means a malformed plan, not a question - stop.

    # `while True`, never "while something is pending": an empty-looking queue is
    # NOT the gates. It empties two ways, and only 30's verdict can tell them apart.
    while True:
        # 21 · §5.4 - route by delivery shape for the WHOLE unit, every iteration,
        #      never just the first: a stacked unit is strictly sequential and
        #      never calls --eligible-set or the parallel-worktrees skill at all,
        #      because each layer branches off the previous layer's tip and two
        #      parallel siblings would leave no single tip to stack the next one on.
        if state.stack.wanted:
            task_id = state.stack.order[next_unresolved_index()]   # 21a · from
                                                                     #  stack.order,
                                                                     #  NEVER the
                                                                     #  verdict
                                                                     #  script's
                                                                     #  own ordering
            if not is_stack_order_first_entry(task_id):             # 21b
                create_layer_branch(task_id)     # 21c · git checkout -b
                                                  #      <layer-1-branch>-t<task-id>
                                                  #      from the previous layer's
                                                  #      tip; existing-branch adopt
                                                  #      check first; branch recorded
                                                  #      into this task's state entry
            run_one_task(task_id)                            # -> 23-29
        else:
            # 22 · ask --eligible-set, NEVER the plain verdict, while anything
            #      is in flight: the plain one assumes nothing is, so mid-wave it
            #      answers "halted" and stops the run to wait for a human.
            wave = eligible_set(state_file)

            if len(wave) > 1:
                for leftover_task in run_parallel_wave(wave):  # 22a-22f; each lane
                    run_one_task(leftover_task)                 # that fell below 2
                                                                  # leaves its task(s)
                                                                  # here, 0-2 total
            elif len(wave) == 1:
                run_one_task(wave.first)                        # 23-29

        # 30 · ONLY this script sends a unit to the gates. Never infer "gates"
        #      from an empty-looking queue - it empties two ways.
        v = implement_loop_state(state_file)
        while v == "wait":                                  # 30 · a dispatched sibling
                                                              # hasn't reported yet -
                                                              # dispatch nothing, no
                                                              # halt; re-run THIS verdict
                                                              # in place. A bare `continue`
                                                              # would fall to 21 and
                                                              # dispatch again, so this
                                                              # is its own inner loop,
                                                              # not the outer `while True`
            v = implement_loop_state(state_file)
        if v == "next-task":
            continue                                        # back to 21 - re-checks
                                                              # stack.wanted every time,
                                                              # never straight to 22
        elif v == "next-chunk":
            run_one_task(v.task)                            # task passed a chunk and is
                                                              # still in_progress: back to
                                                              # 24 (lane re-picked) for its
                                                              # next chunk, same task; the
                                                              # unit's verdict is re-run
                                                              # once that chunk reports
        elif v == "gates":
            break                                            # every task in the unit is done
        else:                                                # "halted" | "halt-budget"
            halt()

    # ---- 31-39 · §8.1 · push, branch record & the draft PR, ahead of both gates ----
    load("references/batch-end-review.md")                  # 31

    # 32 · §8.1 step 1 - ALWAYS, on every batch end, whatever pr.wanted says.
    #      It leads batch end so a gate that never terminates cannot strand
    #      delivered work: two audited batches sat with the repo-green gate
    #      in_progress and no verdict, leaving 9 and 16 commits local across
    #      ~40 hours because push waited behind it.
    #      A pushed branch with no PR is the ordinary outcome, not a half state.
    #      A stacked unit pushes EVERY layer branch, in layer order, in one
    #      command; a non-stacked unit pushes its own single branch, as before.
    branches = unit.layer_branches if state.stack.wanted else [current_branch()]
    if not git_push("-u", "origin", *branches):             # 32 · push; 33 checks
        halt()                                              #      it succeeded (no
                                                              #      remote, a rejected
                                                              #      non-fast-forward,
                                                              #      missing credentials)

    # 33a · §8.1 - check-plan-id-leaks.py --base BATCH_BASE_SHA until exit 0;
    #       a fix per printed line is committed and re-pushed.
    while run("check-plan-id-leaks.py", "--base", BATCH_BASE_SHA) != 0:
        commit_fix(); git_push("origin", *branches)

    # The three batch-end-pr* files load under three separate conditions - each
    # `if` below reads only its own, so no run pays for a branch it skips.
    if unit.is_pr:                                          # 34
        load("references/batch-end-pr-branch-record.md")    # 34a
        # 35 · §8.1 step 2, PR-label runs only: the Branch: clause (the
        #      unit's LAST layer's branch when stacked, else the unit's own
        #      branch) + the PR-level [Done] marker, both on this PR's own
        #      plan line.
        plan.record_branch_clause(unit.label, unit.last_layer_branch_or_own())
        plan.mark_pr(unit.label, "[Done]")

    if state.stack.wanted:                                  # 36
        # 36a · EACH layer's branch, on its own task heading beside the [Done]
        #      marker §6 already writes there. A plain <task-ids> run has no
        #      PR Breakdown entry (34 never ran for it), so it records only
        #      this per-layer half.
        for task in unit.stack.order:
            plan.record_task_branch(task, task.layer_branch)

    if answers.draft_pr:                                    # 37
        load("references/batch-end-pr.md")                  # 37a
        rate_tier_and_record_after_deploy_rows(plan)        # 37c
        # Every PR here opens as a DRAFT describing the pre-gate diff; 44
        # refreshes that body once the gates have landed whatever they land.
        if state.stack.wanted:                               # 37b
            # 37b1 · one pr-creator dispatch per layer, bottom-up, so every
            #       parent PR exists before its child targets it. --base is
            #       the PREVIOUS layer's branch; layer 1's --base is whatever
            #       batch-end-pr.md already resolves for the unit. Each body
            #       is scoped to that task's own plan slice and cross-links
            #       the chain (Stack: #A ← #B ← current).
            prs = [dispatch("pr-creator", task_diff(layer),
                            base=layer.previous_branch_or_unit_base(),
                            body_path=f"./pr_{slug}_t{layer.task_id}.final.md")
                   for layer in unit.stack.order]            # serial, bottom-up
            if not all(pr.opened for pr in prs):             # 37b2
                halt()
            # 37b2a · once per unit, at THIS unit's own batch end - never
            #        deferred to the run's last PR-label, unlike 38 below.
            #        `gh stack link --help` checked first; a failed link is a
            #        platform-limit note in the package, never a halt.
            gh("stack", "link", layer=prs.topmost)
        else:
            pr = dispatch("pr-creator", batch_diff)          # 37b3 · composes the body and
                                                              #       CREATES ONLY - 33 pushed,
                                                              #       so it must never push
            if not pr.opened:                                # 37b4
                halt()
        # Native mode + the run's last PR only: register the CROSS-UNIT chain,
        # reusing the already-created PRs. Linking runs LAST so no branch is
        # server-rebased mid-run. Independent of 37b2a, which registers only
        # THIS unit's own layers - both can fire on the same run.
        if plan.stack_mode == "native" and unit.is_last_label:
            load("references/batch-end-pr-native-link.md") # 38
            if not gh("stack", "link"):                     # 39 · a failed link
                plan.record_stack_mode("merge")             #      downgrades Mode:
                                                             #      to merge, never halts

    # ---- 40-43 · §8.2-§8.3 · the two opt-in gates, in that order ----
    if answers.quality_gate_tail:                           # 40 · else skipped by request
        # 41 · §8.2 - IN THIS SESSION, never wrapped in a subagent: its legs are
        #     already fresh-context reviewers, and its commits need a permission
        #     prompt only main can render. The spec argument goes in only when
        #     §1.1 resolved one - the skill matches paths by spec_/plan_ prefix.
        #     §1.2's auto-fix choice picks the flag: yes → --auto,
        #     no → --report-only. One of the two is ALWAYS passed -
        #     omitting both drops into /quality-gate's own interview,
        #     stalling on a prompt nobody is watching.
        run_skill("/quality-gate", spec_if_resolved, plan,
                  tasks=unit.task_ids, base_ref=state.batch_base_sha,
                  flag="--auto" if state.quality_gate.auto_fix
                       else "--report-only")
        # 41a · inside it: refactor ∥ auto-review ∥ test-sdd ∥ metrics legs →
        #       one merged verdict_quality-gate_*.md carrying metrics and
        #       test-sdd entries. Auto-fix yes: a fresh judge rules each
        #       finding Fix or Skip, every Fix applies (commit → mark
        #       [Done]), then one fix review reports on those commits.
        #       Auto-fix no: only test-sdd findings apply; the rest wait
        #       for /address-verdicts.
        # 41b · hook: check-reviewer-writes (only verdict_*.md writes approved).
        state.record_verdict_paths()   # 41c · PATHS, never content; a finding
                                       #       left unapplied stays in its verdict
                                       #       file, never a [Scout];
        state.phase = "tails"          #       then phase=tails
    else:
        # 40a · quality gate skipped by request: the package says exactly
        #       "hard metrics not run (quality gate skipped by request)".
        package.note("hard metrics not run (quality gate skipped by request)")

    if answers.repo_green_gate:                             # 42 · else skipped by request
        while True:
            # 43 · §8.3 - repo-wide, never scoped to the batch's own files. Runs
            #     AFTER the quality gate, so it measures a tree already holding
            #     whatever this tail applied - true under EITHER flag, since the
            #     test-sdd leg writes the plan's missing tests on every run of it
            #     (and --auto also applies every Fix-ruled finding).
            #     That's why no "the gate applied something, so re-run the suite"
            #     rule exists.
            if full_lint() and full_test_suite():           # 43a
                break
            # A failure the batch didn't cause is a [Scout], never a blocker.
            if not fix_attempts_left():                     # 43b
                halt()
            report = dispatch("tdd-coder", failure, timeout_ms=3_600_000)  # 43c
            preserve_red(report)

    # ---- 44-45a · §8.4 · re-push, refresh the PR body, package, finalize ----
    landed = git_rev_list_count("@{u}..HEAD") > 0            # 44
    if landed and route != "by-hand":
        if not git_push("origin", *branches):               # 44a · push; 44b checks
            halt()                                          #      it succeeded, on
                                                              #      33's terms
    report = write_delivery_report()                       # 44r
    check_and_recapture_stale_proof(report)                 # 44s
    cleanup_verification_and_mark_dead_links(report)       # 44t
    if landed and answers.draft_pr:                         # 44c
        dispatch("pr-creator", batch_diff, update_existing=True)  # 44d
    if answers.draft_pr:                                    # 44e · did 37 open a PR?
        skill("code-review-guide", pr_number)               # 44f · main posts the guide,
                                                            #       landed commits or not

    print_review_package()          # 45 · §8.4 step 2 - the package, closing with
    complete_remaining_reminders()
    if last_unit and answers.watch and watched_prs:         # 45w · §8.4 · watch-after-push.md:
        state.phase = "watching"    #      no watch on a by-hand route, a unit with
        skill("watch-pr", watched_prs,  #  pr.wanted false, or a no answer; every PR the
              auto_solve=answers.watch_auto_solve)  # run pushed is watched; presented waits
                                    #      for the CI outcome block
    state.phase = "presented"       # 45a · §8.4 step 3, written HERE and nowhere
    delete(state_file)              #       earlier: above the gates it would free
                                    #       the Stop hook with them unrun and a PR
                                    #       already open
    if last_unit:                   #       the last unit's deletion also trashes the
        delete(expected_marker)     #       .expected marker, else the hook blocks


def run_one_task(task):
    # 23 · §3.4 - the only orchestrator work between two dispatches: flip the
    #      status, hand over a breadcrumb. The checklist key, if any, is
    #      lane-conditional - decided at 24 below, not here.
    task_update(task, "in_progress", breadcrumb=plan.acceptance_titles(task))
    # 23 · also per task: when get-enabled-modules.py (run ONCE per run) said
    #      linear=true and this task's PR-N entry has a non-empty **Linear**: field
    #      not yet claimed this run, assign that issue to the user and set it In
    #      Progress per references/linear-issue-start.md. Status-guarded: never moves
    #      an issue already past In Progress; reassigns a teammate's issue. A Linear
    #      failure never halts the run.
    if linear_enabled and not already_claimed(plan.pr_entry_for(task).linear_issue):
        claim_linear_issue(task)

    while True:   # retry loop: 28c's "retry" comes back HERE, not to activation -
                   # 24 re-picks the lane on every attempt, never cached from a
                   # prior pass
        # 24 · §4.0 - pick the lane before EVERY dispatch: tdd-coder or
        #      direct-coder, decided fresh, never reused across retries.
        verdict = run("extract-planned-tests-for-task.sh", plan_path, task.id)
        if verdict.exit_code != 0:                          # 24a · malformed task
            return stop(verdict.stderr)                     #       section - a plan
                                                              #       defect, per §1.3
        elif not verdict.stdout:
            load("references/direct-coder-dispatch.md")     # 24b · empty stdout,
            report = dispatch("direct-coder", task,          #      direct-coder lane
                              timeout_ms=3_600_000)           # 24c · agent-pinned,
            # 24c1 · hooks: subagent-model-guard + git-guard  #      background,
                                                                #      serial, 1h cap
        else:
            report = dispatch("tdd-coder", task,              # 25 · tdd-coder lane
                              timeout_ms=3_600_000)           #      (also the bounce
            # 25a · hooks: subagent-model-guard + git-guard   #      target below, 26)
                                                                #      agent-pinned, bg,
                                                                #      serial
            # 25b · THE SUBAGENT owns its RED-GREEN checklist end to end: it
            #       derives /tmp/tdd-coder_substeps_<run-label>.md, writes it,
            #       and resumes from it. The orchestrator never names it,
            #       reads it, or gates on it.

        if report.timed_out:
            task_stop(report.agent)   # 24c2 (direct-coder) / 25c (tdd-coder):
            report.status = "timeout" #  resolves as a timeout either way

        # Needs-TDD is a field on the report, not a status value - it can
        # co-occur with `Status: done/partial/blocked`. The diagram renders
        # it as a branch off 26's decision for legibility; here it is a
        # pre-check that falls through to the same status check below.
        if report.needs_tdd:                                # 26 · direct-coder lane
            report = dispatch("tdd-coder", report.needs_tdd, #      only: bounces that
                              timeout_ms=3_600_000)           #      named part back to
                                                                #      25, same task and
                                                                #      run-label, then
                                                                #      falls through to
                                                                #      the status check
                                                                #      below on ITS report

        if report.agent_type == "tdd-coder" and not report.timed_out:
            preserve_red(report)                           # 25d · §4.4

        if report.status == "done":                        # 26 · §4.4
            # 27 · §5.1 - the orchestrator's whole part: no dispatch, no re-run,
            #      no checklist. One `git cat-file -e <sha>^{commit}` per SHA
            #      the report named - existence only, never content.
            accepted = all_reported_commits_resolve(report)          # 28
        else:
            accepted = False  # `blocked`, `partial` (direct-coder only) and
                               # `timeout` all take the failure path too

        if accepted:
            return advance(task, report)                   # 29 · §5.4

        load("references/failure-and-halt.md")             # 28a
        state.record_attempt(task, result, signature)      # 28b · §5.2
        v = implement_loop_state(state_file)                # 28c
        if v != "retry":                                    # retry loads debug-standards
            break

    if v == "stuck":                                        # 28d · §5.3
        mark_terminal(task)
        chain_abort_dependents(task, transitive=True)
        plan.mark(task, "[Blocked]")
        task_update(task, "completed")
        if not next_runnable():                            # 28e
            halt()
    elif v in ("halted", "halt-budget"):
        halt()


def advance(task, report):
    state.set(task, status="done")     # 29 · §5.4 - flipped BEFORE the verdict script,
    plan.mark(task, "[Done]")          #      which picks by status: a passed task left
    task_create_scouts(report.scouts)  #      pending gets re-dispatched later.
    task_update(task, "completed")     #      §4.3 - one [Scout] task each.


def run_parallel_wave(wave):
    # Everything a worktree is for lives in the parallel-worktrees skill: the two
    # file predicates, the cap, the branch layout, the in_progress-before-spawn
    # guard, the merge order, the cleanup. Parallelism is still derived from the
    # plan's DAG rather than asked, which is why §1.2 never grew a
    # choice for it. This function only supplies inputs and judges reports.
    # NEVER entered for a stacked unit - 21 routes those away before this call.

    # 22a · §4.0 - partition BEFORE any dispatch: run the lane extractor on
    #      EVERY eligible id first, never one task at a time here. A non-zero
    #      exit on any id stops the run, same rule as 24a.
    lanes = partition_by_lane(wave, plan_path)   # {"tdd-coder": [...], "direct-coder": [...]}

    leftover = []
    for agent_name, lane_wave in lanes.items():   # 22b-22f run once PER non-empty lane
        if not lane_wave:
            continue

        load_skill("parallel-worktrees")                    # 22b

        # 22c · A DAG says ordering, never shared files, so the skill re-filters
        #       this lane's set against each sibling's Files list AND the main
        #       tree's uncommitted paths, then caps at 4. Below 2 there are no
        #       concurrent siblings to keep off one index, so the leftover task
        #       falls through to 23 and no worktree is created at all.
        lane_wave = parallel_worktrees.filter(lane_wave, files_by_task,
                                              base=state.batch_base_sha, slug=slug)
        if len(lane_wave) < 2:
            leftover += lane_wave        # falls back to 23 - no worktree for a
            continue                     # subset this small

        # 22d · The skill writes in_progress + branch + worktree_path into OUR
        #       state file before each spawn. Its ledger is ours by necessity:
        #       --eligible-set is what reads that mark back to skip a task
        #       already in flight.
        reports = parallel_worktrees.create_and_dispatch(lane_wave, agent=agent_name)

        for r in reports:                                   # 22e · as each report lands
            if agent_name == "tdd-coder":
                preserve_red(r)
            if all_reported_commits_resolve(r):
                advance(r.task, r)
            else:
                handle_failure(r)

        # 22f · Ascending task-id order, rebase inside each worktree then --ff-only
        #       in the main tree, cleanup per merge. A conflict means a file
        #       predicate was wrong for that pair, and the skill keeps every
        #       worktree on the way out - halt() below is already the
        #       no-cleanup path, so nothing extra here.
        if not parallel_worktrees.merge_back(lane_wave):
            halt()

    return leftover


def halt():
    # RAISES, never returns: every call site above is terminal at whatever depth
    # it sits, and a returned halt would be discarded by run_one_task's caller
    # and misread as the next `wave` by run_parallel_wave's.
    load("references/failure-and-halt.md")                 # 47
    set_halted_phase_on_all_units()                        # 48 · §5.5
    notes.write(what_each_blocker_needs)  # <scratchpad>/notes.md, per blocked task
    leave_pending(remaining_reminders)
    # Cleanup stops entirely on the way out: an unmerged branch holds work only
    # a human can resolve, so every worktree stays and the halt names each one.
    raise Halted    # run NOTHING further; wait for the human
```

The after-deploy entry is independent of the task run:

```python
def resume_after_deploy(delivery):                          # R1 · merge or deploy handoff
    pending = read_pending_verification(delivery.plan)      # R2
    ci_and_deploy = read_merge_runs_and_deploy(delivery)     # R3
    if ci_and_deploy.succeeded:
        record_proof(run_ready_ai_checks(pending))          # R4
    else:
        report_run_outcomes_and_keep_checks_open()          # R5
    report_results_and_wait_for_user_decision()             # R6
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. /implement &lt;task-ids&gt; | &lt;PR-label(s)&gt; [--auto]<br/><br/>or natural language ('let's implement that')<br/>when plan_&lt;slug&gt;.md exists"]):::start
  n2["2. Step 1.1 · Locate plan_&lt;slug&gt;.md (+ the spec when one<br/>exists - a plan-only run is a supported mode)"]
  n3{"3. Plan found?"}
  n1a["1a. Load evidence-standards"]:::skill
  n3a(["3a. Stop: no plan given"])
  n4["4. Step 1.2 · Pre-flight DEFAULTS, stated in chat<br/>as one assumptions block, never asked:<br/><br/>- Worktree: no<br/>- Stacked PR per task: no<br/>- Quality-gate tail: yes, auto-fix yes<br/>- Repo-green gate: yes (runs both the full-suite<br/>baseline and the batch-end gate, or neither)<br/>- Base branch: resolve-base-ref.sh's output<br/>- Draft PR: yes, unless the repo's CLAUDE.md<br/>says commit straight to the default branch<br/>- Ticket ID: resolved without asking, else none<br/>(passed to pr-creator, which cannot ask)<br/>- An explicit developer choice overrides a default<br/><br/>Asked only when no default exists:<br/>plan pick (multiple candidates) or<br/>plan path (none found, §1.1)<br/>Under --auto: stop with an error naming<br/>plan pick or plan path, before any dispatch"]:::gate
  n5{"5. Step 1.2 · Developer explicitly asked for stacked? Stacked is<br/>OPT-IN because it turns the whole unit strictly<br/>sequential - no parallel dispatch for the run"}
  n5a["5a. Default 'no': the unit ships as ONE PR,<br/>its tasks commits inside it - nothing else in<br/>step 1.2 runs, and stacked-by-task.md is<br/>never loaded"]
  n6["6. Step 1.2 · Load references/stacked-by-task.md<br/>- only on that request, before its two gates below"]:::skill
  n7{"7. Step 1.2 · Gate 1 · Does 'gh stack --help'<br/>exit 0? (gh-stack extension installed -<br/>without it a stack can be built but never registered)"}:::hook
  n7a["7a. Gate 1 fired: gh-stack extension not installed"]
  n8{"8. Step 1.2 · Gate 2 (checked only once Gate 1<br/>passes) · resolve-task-order.sh &lt;plan-file&gt; &lt;task-ids&gt;<br/>- exit code?"}:::hook
  n8a["8a. Gate 2 fired (exit 1): a task in scope has<br/>2+ in-scope parents (a true join) - surface every<br/>offending task + its parents verbatim"]
  n8b(["8b. Stop (exit 2): usage/parse error -<br/>fix the plan/args and re-invoke, like any<br/>other pre-flight failure"])
  n9["9. Step 1.2 · An ask-me call, only on<br/>this opt-in, still before any dispatch: confirm or reorder<br/>resolve-task-order.sh's topological layer order<br/>(ties lowest-id-first; an order putting a task<br/>before an in-scope parent is rejected) - or, when<br/>7a / 8a fired, confirm the forced non-stacked run<br/>naming that gate, which the request cannot override"]:::gate
  n10["10. Step 1.3 · Re-validate ALL THREE checks ONCE,<br/>before any execution: check-tasks-dag.sh +<br/>check-pr-dag.sh + check-pr-task-projection.py"]:::hook
  n11{"11. All three checks valid?"}
  n11a(["11a. Stop: surface the script's stderr;<br/>fix the plan, re-invoke"])
  n12{"12. Worktree requested?"}
  n12a["12a. Load references/worktree-setup.md"]:::skill
  n12b["12b. Step 1.4 · EnterWorktree + symlink<br/>the plan and its spec, copy .env*"]
  n13{"13. Arg is PR-label(s)?"}
  n13a["13a. Load references/pr-awareness.md"]:::skill
  n13b["13b. Step 1.5 · Resolve EVERY PR-N to its<br/>task-id list (get-pr-tasks.sh),<br/>before any seeding"]
  n13c["13c. Step 1.5 · Decide the CROSS-UNIT stack mode<br/>ONCE - between PR-N units, independent of 5-9's<br/>per-task stack choice within one unit: diamond<br/>(a PR with 2+ parents) -&gt; merge; linear AND<br/>gh-stack extension installed -&gt; native; else merge.<br/>Record a Mode: line under the plan's PR Breakdown<br/>heading - sticky for the stack's whole life"]:::state
  n14{"14. §1.2's repo-green gate on?"}
  n14a["14a. Load references/full-suite-baseline.md"]:::skill
  n14b["14b. Step 1.6 · Capture the baseline: full lint +<br/>full test suite, once worktree (12b) and<br/>PR-label resolution (13b) have settled;<br/>save the log PATH + failing signatures into<br/>state.baseline (never the log content)"]:::state
  n15["15. Step 2.1 · tasklist: one entry per task,<br/>ALL PRs upfront in execution order<br/>(subjects prefixed 'PR-2 &middot;');<br/>1st in_progress, rest pending;<br/>status only"]:::state

  subgraph seedRemind["16. Step 2.2 · After each PR's task entries, seed that batch's [Reminder]s - N of up to 4, per §2.2 - separate entries, never one chain:<br/>a combined entry has one completed flag, so a step-level skip would have nowhere to land."]
    direction TB
    n16a["16a. Add to tasklist a [Reminder] for<br/>Batch-end (push): push the branch(es); record it in the<br/>PR entry; open the draft PR via pr-creator when wanted"]:::state
    n16b["16b. Add to tasklist a [Reminder] for<br/>Batch-end (quality-gate tail), auto-fix or<br/>report-only per §1.2 (only when opted in)"]:::state
    n16c["16c. Add to tasklist a [Reminder] for<br/>Batch-end (repo-green gate), fix-loop until green<br/>(only when opted in)"]:::state
    n16d["16d. Add to tasklist a [Reminder] for<br/>Batch-end (package): re-push and refresh the PR body when<br/>16b/16c landed commits; package print,<br/>closing review notification"]:::state
    n16a --> n16b --> n16c --> n16d
  end

  n17["17. Step 2.3 · Write durable state NOW,<br/>kept current as the run goes:<br/>one /tmp/implement_&lt;session_id&gt;[_prN].json<br/>per unit (phase=tasks, start_sha=HEAD,<br/>stack: {wanted, order, refused} from 4-9)<br/>+ &lt;scratchpad&gt;/notes.md in the harness<br/>scratchpad directory (never /tmp).<br/>Interrupted task execution starts fresh"]:::state

  subgraph perunit ["Per unit: the whole batch (task-ids run), or each PR in turn (PR-label list)"]
    n18{"18. PR-label run: checkout needed?<br/>(need-git-checkout.sh)"}:::hook
    n18a["18a. Load references/pr-branch-creation.md"]:::skill
    n18b["18b. Step 3.1 · Orchestrator creates this<br/>PR's branch - ONCE, here; never<br/>mid-loop, never by a subagent<br/>(git branch -d refusing a half-built branch:<br/>ask the user; under --auto, stop with an error<br/>naming that question)"]
    n19["19. Step 3.2 · Capture BATCH_BASE_SHA into<br/>the state file; recap the base from<br/>COMMIT MESSAGES, not the diff"]:::state
    n20["20. Step 3.3 · Exact-match this unit's task-ids<br/>(a collision means a malformed plan)"]
    n21{"21. Step 5.4 · Unit stacked (state.stack.wanted)?<br/>Checked EVERY loop iteration, never just the first -<br/>a stacked unit is strictly sequential and never<br/>calls --eligible-set or parallel-worktrees at all"}
    n21a["21a. Take the next task id from stack.order<br/>- NEVER the verdict script's own ordering"]
    n21b{"21b. Is this task stack.order's first<br/>entry (layer 1)?"}
    n21c["21c. Create this layer's branch:<br/>git checkout -b &lt;layer-1-branch&gt;-t&lt;task-id&gt;<br/>from the previous layer's tip (existing-branch<br/>adopt check first); branch recorded into<br/>this task's state-file entry"]:::state
    n22{"22. Step 5.4 · How many tasks are eligible right now?<br/>(implement-loop-state.py --eligible-set - NEVER the plain<br/>verdict while anything is in flight: the plain one assumes<br/>nothing is, so mid-wave it answers 'halted' and stops the<br/>run to wait for a human)"}:::hook
    n22a["22a. Step 4.0 · Run extract-planned-tests-for-task.sh<br/>on EVERY eligible id first, partitioning the set into a<br/>tdd-coder lane and a direct-coder lane by stdout -<br/>never one mixed dispatch (a non-zero exit on any id<br/>stops here, same as 24a)"]:::hook
    n22b["22b. Load the parallel-worktrees skill once per non-empty<br/>lane subset, handing it that subset's ids, each task's<br/>Files list, batch_base_sha and the plan slug. Every<br/>worktree, branch, dispatch and merge below is its flow,<br/>authored in its own file: this run supplies those four<br/>inputs per lane and judges the reports"]:::skill
    n22c{"22c. After its own two file predicates and its cap of 4,<br/>does this lane subset still hold 2 or more? (a DAG says<br/>ordering, never shared files, so undeclared-independent<br/>tasks can still collide - and a subset of 1 needs no<br/>worktree at all)"}
    n22d["22d. Opens one worktree + branch per task in this subset<br/>and dispatches one tdd-coder or direct-coder into each -<br/>whichever this lane is (agent-pinned, background, ∥),<br/>marking every task in_progress in THIS state file first -<br/>its ledger is ours, because --eligible-set is what reads<br/>that mark back to skip a task already in flight"]:::dispatch
    n22e["22e. Preserve RED from each tdd-coder return before cleanup.<br/>Accept or retry each report as it lands."]
    n22f["22f. Once every task in this lane is accepted it merges each<br/>branch back in ascending task-id order (mixed across lanes<br/>where both ran) and removes that worktree per merge,<br/>leaving history identical to a sequential run's"]:::state
    n23["23. Step 3.4 · Activate a task: tasklist_update<br/>in_progress + breadcrumb. The checklist key,<br/>if any, is lane-conditional - decided at 24,<br/>not here. Also per task: when get-enabled-modules.py<br/>(run once per run) said linear=true and this task's PR-N<br/>entry has a non-empty **Linear**: field not yet claimed<br/>this run, assign that issue to the user and set it In<br/>Progress per linear-issue-start.md (never moves an issue<br/>past In Progress; reassigns a teammate's; a Linear<br/>failure never halts the run)"]:::state
    n24{"24. Step 4.0 · Pick the lane, before EVERY dispatch<br/>(including every retry): extract-planned-tests-for-task.sh<br/>&lt;plan-path&gt; &lt;task-N&gt; - exit code / stdout?"}:::hook
    n24a(["24a. Stop: non-zero exit (malformed task section)<br/>- a plan defect, per §1.3's non-zero-exit rule"])
    n24b["24b. Load references/direct-coder-dispatch.md<br/>- empty stdout, direct-coder lane"]:::skill
    n24c["24c. Step 4 · Dispatch direct-coder (agent-pinned,<br/>background, serial, 1h Monitor cap) - Change/Files/<br/>Verification/Optional, using direct-coder.md's<br/>Inputs field names"]:::dispatch
    n24c1["24c1. Hooks: subagent-model-guard + git-guard"]:::hook
    n24c2["24c2. 1h Monitor expires: TaskStop the<br/>subagent (resolves as timeout)"]:::hook
    n25["25. Step 4 · Dispatch tdd-coder (agent-pinned,<br/>background, serial, 1h Monitor cap) - Context/Units/<br/>Verification/Optional, using tdd-coder.md's<br/>Inputs field names"]:::dispatch
    n25a["25a. Hooks: subagent-model-guard + git-guard"]:::hook
    n25b["25b. THE SUBAGENT owns its RED-GREEN checklist<br/>end to end: it derives<br/>/tmp/tdd-coder_substeps_&lt;run-label&gt;.md, writes it,<br/>and resumes from it. The orchestrator never<br/>names it, reads it, or gates on it"]:::state
    n25c["25c. 1h Monitor expires: TaskStop the<br/>subagent (resolves as timeout)"]:::hook
    n25d["25d. Preserve masked RED in evidences/<br/>or record the missing proof"]
    n26{"26. Step 4.4 · Subagent report: status, plus (direct-coder<br/>only) does it carry Needs-TDD?<br/>(tdd-coder: done/blocked;<br/>direct-coder: done/partial/blocked)"}
    n27["27. Step 5.1 · Accept the result: the orchestrator<br/>dispatches no reviewer, re-runs nothing and reads no<br/>checklist - its whole part is one<br/>git cat-file -e &lt;sha&gt;^{commit} per reported SHA"]
    n28{"28. Every reported commit resolves?<br/>(a 'done' reporting none fails too;<br/>existence only, never content)"}
    n28a["28a. Load references/failure-and-halt.md"]:::skill
    n28b["28b. Step 5.2 · Record the attempt<br/>(fail/timeout/blocked/partial + signature)<br/>into the state file"]:::state
    n28c{"28c. Step 5.2 · implement-loop-state.py:<br/>verdict?"}:::hook
    n28d["28d. Step 5.3 · Mark the task terminal;<br/>chain-abort dependents transitively;<br/>plan [Blocked]; tasklist_update completed"]:::state
    n28e{"28e. Step 5.3 · Any runnable task left?"}
    n29["29. Step 5.4 · Advance: state file status=done<br/>(flipped BEFORE the verdict script, which picks by<br/>status - a passed task left pending is re-dispatched);<br/>plan [Done]; tasklist_add [Scout] items; tasklist_update completed"]:::state
    n30{"30. Step 5.4 · implement-loop-state.py: verdict?<br/>ONLY this script sends a unit to the gates"}:::hook
    n31["31. Load references/batch-end-review.md"]:::skill
    n32["32. Step 8.1 · First run git branch --show-current as its<br/>own call, then git push -u origin &lt;branch&gt; with that<br/>name written literally -<br/>ALWAYS, on every batch end, whatever pr.wanted says, and<br/>BEFORE either gate: two audited batches sat with the<br/>repo-green gate in_progress and no verdict, stranding 9<br/>and 16 local commits for ~40 hours because push waited<br/>behind it. A stacked unit pushes EVERY layer branch, in<br/>layer order, one push per branch; else just the unit's single<br/>branch. A pushed branch with no PR is the ordinary<br/>outcome, not a half-finished state. Record the SHA it<br/>pushed - step 44 reads it back"]:::gate
    n33{"33. Push succeeded?<br/>(no remote / rejected non-fast-forward /<br/>missing credentials)"}
    n33a["33a. Step 8.1 · check-plan-id-leaks.py --base &lt;BATCH_BASE_SHA&gt;<br/>until exit 0; commit and re-push a fix per printed line"]:::gate
  n34{"34. PR-label run?"}
    n34a["34a. Load references/batch-end-pr-branch-record.md"]:::skill
    n35["35. Step 8.1 · Record the Branch:<br/>clause (the unit's LAST layer's branch when stacked,<br/>else the unit's own branch) + the PR-level [Done]<br/>marker on this PR's own plan line (PR-label runs only)"]:::state
    n36{"36. Unit stacked (state.stack.wanted)?"}
    n36a["36a. Record EACH layer's branch on its own task<br/>heading, beside its [Done] marker (a plain<br/>&lt;task-ids&gt; run has no PR Breakdown entry - 34 never<br/>ran for it - so it records only this per-layer half)"]:::state
    n37{"37. Draft PR requested?"}
    n37a["37a. Load references/batch-end-pr.md"]:::skill
    n37c["37c. Rate risk and record after-deploy rows<br/>High or Medium with yes adds prod proof<br/>Keep existing after-deploy rows on all tiers"]
    n37b{"37b. Unit stacked (state.stack.wanted)?"}
    n37b1["37b1. Open one PR per layer, bottom-up: one<br/>pr-creator dispatch each (serial), so every parent<br/>PR exists before its child targets it. --base is the<br/>PREVIOUS layer's branch; layer 1's --base is whatever<br/>batch-end-pr.md resolves for the unit. Each body is<br/>scoped to that task's own plan slice, cross-linking<br/>the chain (Stack: #A ← #B ← current)"]:::dispatch
    n37b2{"37b2. Every layer's PR opened?"}
    n37b2a["37b2a. Register THIS unit's chain: gh stack link<br/>from the topmost layer (gh stack link --help checked<br/>first). Once per unit, at this unit's own batch end -<br/>never deferred to the run's last PR-label, unlike 38.<br/>A failed link is a platform-limit note in the<br/>package, never a halt"]
    n37b3["37b3. Dispatch the pr-creator agent (agent-pinned):<br/>it composes the body and CREATES the PR ONLY -<br/>step 33 already pushed, so it must never push<br/>or force-push. It opens as a DRAFT describing the<br/>pre-gate diff, which step 44 refreshes"]:::dispatch
    n37b4{"37b4. PR opened or updated?"}
    n38["38. Native mode + the run's LAST PR only (skipped<br/>otherwise): load references/batch-end-pr-native-link.md.<br/>Registers the CROSS-UNIT chain - independent of 37b2a,<br/>which registers only this unit's own layers; both can<br/>fire on the same run"]:::skill
    n39["39. gh stack link registers the cross-unit chain,<br/>reusing the already-created PRs. Linking runs LAST so no<br/>branch is server-rebased mid-run; a failed link downgrades<br/>the plan's Mode: to merge and continues - never a halt"]
    n40{"40. Quality-gate tail requested?"}
    n41["41. Step 8.2 · Invoke /quality-gate [&lt;spec&gt;] &lt;plan&gt;<br/>--tasks &lt;this unit's ids&gt;, base ref = BATCH_BASE_SHA,<br/>plus §1.2's auto-fix flag: yes → --auto, no →<br/>--report-only (one is always passed, never both omitted -<br/>that drops /quality-gate into its own interview and stalls<br/>the batch on an unwatched prompt). Findings it leaves<br/>unapplied are the human's, via /address-verdicts.<br/>Spec argument goes in only when §1.1 resolved one.<br/>IN THIS SESSION, never wrapped in a subagent:<br/>its legs are already fresh-context reviewers, and<br/>its commits need a prompt only main can render"]:::skill
    n41a["41a. Inside it: refactor ∥ auto-review ∥ test-sdd ∥ metrics leg<br/>→ one merged verdict_quality-gate_*.md (metrics and test-sdd<br/>entries included). Auto-fix yes: a fresh judge rules each<br/>finding Fix or Skip, every Fix applies → commit → mark [Done],<br/>then one fix review reports on those commits. Auto-fix no:<br/>only test-sdd findings apply"]:::dispatch
    n41b["41b. Hook: check-reviewer-writes<br/>(only verdict_*.md writes are approved)"]:::hook
    n41c["41c. Record each verdict PATH into the state file<br/>(never its content); a finding left unapplied stays<br/>in its verdict file, never a [Scout]; then phase=tails"]:::state
    n40a["40a. Quality gate skipped by request: the package says<br/>'hard metrics not run (quality gate skipped by request)'"]
    n42{"42. Repo-green gate requested?"}
    n43["43. Step 8.3 · Repo-green GATE: full lint + full test<br/>suite, repo-wide, never scoped to the batch's own<br/>files. Runs AFTER the quality gate, so it measures a<br/>tree already holding whatever the tail applied: the<br/>test-sdd leg's written tests under either flag, plus every<br/>Fix-ruled finding under --auto. Why<br/>no 'it applied something, so re-run the suite' rule<br/>exists"]:::gate
    n43a{"43a. Green? (a failure the batch didn't<br/>cause is a [Scout], never a blocker)"}
    n43b{"43b. Fix attempts left?"}
    n43c["43c. Step 8.3 · Dispatch tdd-coder to fix it<br/>(agent-pinned, 1h Monitor cap, attempt recorded).<br/>Preserve RED on return, then re-run the suite."]:::dispatch
    n44{"44. Step 8.4 · New commits to push?<br/>git rev-list --count @{u}..HEAD &gt; 0"}
    n44a["44a. Step 8.4 · First run git branch --show-current as its<br/>own call, then git push origin &lt;branch&gt; with that name<br/>written literally (one push per branch), so the<br/>remote carries the gate fixes before anything<br/>describes them"]:::gate
    n44b{"44b. Re-push succeeded?<br/>(halts on 33's terms)"}
    n44r["44r. Write the delivery report at final HEAD"]
    n44s["44s. Check links and re-capture stale proof"]
    n44t["44t. Clean up verification resources, then<br/>re-check links and mark dead proofs NOT PROVEN"]
    n44c{"44c. New commits and a PR opened at 37?"}
    n44d["44d. Refresh that PR's body through the same<br/>pr-creator dispatch: the gate commits land under its<br/>'Unexpected extras' section"]:::dispatch
    n44e{"44e. Did 37 open a PR?<br/>Landed commits or not"}
    n44f["44f. Main runs code-review-guide &lt;number&gt;:<br/>a guide comment on the final head commit.<br/>pr-creator cannot post it as a subagent"]:::skill
    n45["45. Step 8.4 · Print the review<br/>package, closing with the review notification:<br/>base SHA + its subject, then one line per unit -<br/>label · branch · commit count · PR URL when one<br/>exists; complete the remaining [Reminder]s"]
    n45a["45a. Step 8.4 · phase=presented - written HERE and<br/>nowhere earlier: set above the gates it would free the<br/>Stop hook with them unrun and a PR already open.<br/>Then DELETE this unit's state file; with the last<br/>unit's, also the .expected marker"]:::state
  end

  n45w["45w. Step 8.4 · Last unit, watch toggle yes and a PR to watch:<br/>phase=watching, run watch-pr nested on every PR the run<br/>pushed with the auto-solve answer; no watch on by-hand,<br/>pr.wanted false or a no answer"]:::skill
  n17a["17a. Leftover state file with phase watching:<br/>report the watch interrupted, list unreviewed fix SHAs,<br/>write presented; push and resume nothing"]:::state

  n46{"46. PR-label run with PRs remaining?"}
  n47["47. Load references/failure-and-halt.md"]:::skill
  n48(["48. Step 5.5 · HALT and wait for the human:<br/>phase=halted on all units; write what each blocker<br/>needs into &lt;scratchpad&gt;/notes.md; leave remaining<br/>[Reminder]s pending. Cleanup stops entirely here -<br/>an unmerged branch holds work only a human can<br/>resolve, so every worktree stays and the halt names<br/>each one; run NOTHING further"]):::gate
  n49(["49. Invocation ends"])
  n49a["49a. Stop hook: releases only on<br/>phase presented or halted"]:::hook

  subgraph resume["After-deploy resume"]
    r1(["R1. User reports merged or deployed<br/>or watch-pr hands off a successful deploy"]):::start
    r2["R2. Read pending Verification rows"]
    r3{"R3. Merge CI and expected deploy green?"}
    r4["R4. Run ready AI checks and record proof"]
    r5["R5. Report CI or deploy status, keep checks open"]
    r6(["R6. Report outcomes and wait for user decision"])
    r1 --> r2 --> r3
    r3 -->|"yes"| r4 --> r6
    r3 -->|"no"| r5 --> r6
  end

  n1 --> n1a --> n2 --> n3
  n3 -->|"no"| n3a
  n3 -->|"yes"| n4 --> n5
  n5 -->|"no (default)"| n5a --> n10
  n5 -->|"yes"| n6 --> n7
  n7 -->|"no"| n7a --> n9
  n7 -->|"yes"| n8
  n8 -->|"1 (join)"| n8a --> n9
  n8 -->|"2 (usage/parse error)"| n8b
  n8 -->|"0 (pass)"| n9
  n9 --> n10 --> n11
  n11 -->|"no"| n11a
  n11 -->|"yes"| n12
  n12 -->|"yes"| n12a --> n12b --> n13
  n12 -->|"no"| n13
  n13 -->|"yes"| n13a --> n13b --> n13c --> n14
  n13 -->|"no"| n14
  n14 -->|"yes"| n14a --> n14b --> n15
  n14 -->|"no"| n15
  n15 --> n16a
  n16d --> n17 --> n18
  n18 -->|"yes"| n18a --> n18b --> n19
  n18 -->|"no / task-ids run"| n19
  n19 --> n20 --> n21
  n21 -->|"yes (stacked)"| n21a --> n21b
  n21b -->|"no - layer 2+"| n21c --> n23
  n21b -->|"yes - layer 1, no new branch"| n23
  n21 -->|"no"| n22
  n22 -->|"2 or more"| n22a
  n22a -->|"non-zero exit on any id"| n24a
  n22a -->|"partitioned"| n22b --> n22c
  n22c -->|"no - filtered down to 1"| n23
  n22c -->|"yes"| n22d --> n22e --> n22f --> n29
  n22e -->|"a task fails, blocks or times out"| n28a
  n22f -->|"it hits a rebase conflict and halts: the<br/>file-disjointness predicate was wrong for<br/>that pair, so it keeps every worktree"| n47
  n22 -->|"1 (or a run with no independent tasks)"| n23 --> n24
  n24 -->|"non-zero exit"| n24a
  n24 -->|"exit 0, empty stdout"| n24b --> n24c
  n24c -.->|"guards"| n24c1
  n24c -->|"1h timeout"| n24c2 --> n28a
  n24c --> n26
  n24 -->|"exit 0, non-empty stdout"| n25
  n25 -.->|"guards"| n25a
  n25 -.->|"owns"| n25b
  n25 -->|"1h timeout"| n25c --> n28a
  n25 --> n25d --> n26
  n26 -->|"Needs-TDD (direct-coder lane only):<br/>bounces that named part back to 25,<br/>same task &amp; run-label"| n25
  n26 -->|"blocked / partial"| n28a
  n26 -->|"done"| n27 --> n28
  n28 -->|"yes"| n29
  n28 -->|"no"| n28a
  n28a --> n28b --> n28c
  n28c -->|"retry (re-picks lane; loads debug-standards)"| n24
  n28c -->|"stuck"| n28d --> n28e
  n28c -->|"halt-budget"| n47
  n28e -->|"yes"| n21
  n28e -->|"no"| n47
  n29 --> n30
  n30 -->|"next-task"| n21
  n30 -->|"next-chunk (task still in_progress,<br/>more chunks remain)"| n24
  n30 -->|"wait (a dispatched sibling hasn't<br/>reported yet)"| n30
  n30 -->|"gates"| n31
  n30 -->|"halted / halt-budget"| n47
  n31 --> n32 --> n33
  n33 -->|"no"| n47
  n33 -->|"yes"| n33a --> n34
  n34 -->|"yes"| n34a --> n35 --> n36
  n34 -->|"no / task-ids run"| n36
  n36 -->|"yes"| n36a --> n37
  n36 -->|"no"| n37
  n37 -->|"yes"| n37a --> n37c --> n37b
  n37b -->|"yes"| n37b1 --> n37b2
  n37b2 -->|"no"| n47
  n37b2 -->|"yes"| n37b2a --> n38
  n37b -->|"no"| n37b3 --> n37b4
  n37b4 -->|"no"| n47
  n37b4 -->|"yes"| n38
  n38 --> n39 --> n40
  n37 -->|"no"| n40
  n40 -->|"yes"| n41 --> n41a --> n41c --> n42
  n41a -.->|"guards"| n41b
  n40 -->|"no, skipped by request"| n40a --> n42
  n42 -->|"yes"| n43 --> n43a
  n43a -->|"no"| n43b
  n43b -->|"no"| n47
  n43b -->|"yes"| n43c --> n43
  n43a -->|"yes"| n44
  n42 -->|"no, skipped by request"| n44
  n44 -->|"yes"| n44a --> n44b
  n44b -->|"no"| n47
  n44b -->|"yes"| n44r
  n44c -->|"yes"| n44d --> n44e
  n44c -->|"no"| n44e
  n44 -->|"no push needed"| n44r
  n44r --> n44s --> n44t --> n44c
  n44e -->|"yes"| n44f --> n45
  n44e -->|"no"| n45
  n45 --> n45w --> n45a --> n46
  n17 -.->|"leftover watching"| n17a
  n46 -->|"yes"| n18
  n46 -->|"no"| n49
  n47 --> n48 --> n49
  n49 -.->|"releases"| n49a

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
