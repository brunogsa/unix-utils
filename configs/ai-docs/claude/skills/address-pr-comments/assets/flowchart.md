---
# performance-check budget overrides, not part of the diagram itself.
# This file renders one flow twice - once as pseudo-code, once as a diagram - so
# its size is fixed by the skill's step count, and trimming to the bundled defaults
# would drop steps from the flow audit or drop a whole rendering.
# Parked in assets/ and never loaded by the model, so its words cost no context.
words-budget: 8192
lines-budget: 1024
---

# address-pr-comments - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

The run writes every unresolved thread into a verdict file and pauses. The developer's "marks are in" message approves every commit, the push and every reply, with no further prompt.

Step 5 only answers `AI?` findings and challenges `AI!` ones, and asks for no approval. After the marks are in, every fork is decided by a rule in the steps, so the run can finish while the user is away.

With `--auto` the user is asked nothing at all: a judge rules the unresolved threads and the resolved ones holding no reply of this skill's, and the flag itself is the approval that the "marks are in" message gives otherwise. The run never resolves a thread, with or without the flag.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
# 1 · Entry: /address-pr-comments PR# [filters] [--auto] [--in-watch]
def address_pr_comments(pr, filters, auto_solve):
    state = create(f"{scratchpad_dir}/address-pr-comments_{session_id}_{ts}.json")   # 2

    if auto_solve:                                         # 2a
        # 2a1 · load references/auto-solve-judge.md; ask nothing. The defaults
        #       abort off the PR branch, on a dirty tree or when HEAD is not the
        #       PR's head commit (headRefOid), and turn off the
        #       baseline, the repo-green gate and the tails.
        answers = auto_solve_defaults()                    # 2a1
    else:
        # 3 · Step 0 - read-only probing: is the tree dirty, which runners exist,
        #     is this checkout on the PR's branch, and does another worktree hold it?
        dirty = git("status", "--porcelain")
        runners = probe_lint_and_test_markers()
        pr_branch, cur_branch = gh_pr_head_ref(pr), git("branch", "--show-current")
        held_elsewhere = other_worktree_holds(pr_branch)   # from git worktree list

        # 4 · Step 0 - ask-me call, asking only the conditions that hold;
        #     4 per call, so a 5th or 6th question goes in an immediate second call.
        answers = ask_in_batches_of_4(
            "Switch this checkout to the PR branch?"
                if cur_branch != pr_branch and not held_elsewhere else None,
            "Dirty tree - commit now?" if dirty else None,
            "Green baseline check?",              # default no - step 1c
            "Which runner?" if ambiguous(runners) else None,
            "Repo-green gate after changes?",     # default no - step 7 baseline + gate
            "Tails after this batch?",            # default no - step 9b
        )
    state.write(answers)   # 5 · persisted, so the answers survive compaction

    # ---- Step 1 · 1a-1d run sequentially, fail-fast on the first failure;
    #      the one recovery is the branch switch the user approved in step 0 ----
    # 6 · Step 1a - the persisted step-0 answers decide.
    if state.answers.branch == "stop_here":                # 6
        return abort("not on the PR branch - user chose to stop")    # 6a · before committing anything
    if state.answers.tree_is_dirty:
        if state.answers.dirty == "commit_now":            # 6b
            load_skill("commit-standards")                 # 6b1
            commit_dirty_files()                           # 6b2 · on the current branch, before any switch
        elif state.answers.dirty == "stop_here":           # 6c
            return abort("dirty tree - user chose to stop")              # 6c1
        # proceed_without_committing falls through

    if cur_branch != pr_branch:                            # 7 · Step 1b
        if state.answers.branch != "switch":               # 7a · another worktree holds it, or unanswered
            return abort("not on the PR branch - run gh pr checkout, "
                         "or work in the worktree holding it")           # 7a1
        gh("pr", "checkout", pr)                           # 7a2
        if checkout_failed() or git("branch", "--show-current") != pr_branch:  # 7a3
            # 7a3a · never stash or force: the stash stack is shared across worktrees.
            return abort("checkout failed - surface git's error")        # 7a3a
        run_repo_post_checkout_steps()                     # 7a4 · e.g. rebuild a library, regenerate a client

    if state.answers.baseline_check:                       # 8 · Step 1c
        lint_result, test_result = run_lint(), run_test()  # 8a
        if not both_green(lint_result, test_result):       # 8b
            load_skill("debug-standards")                  # 8b1
            return abort("fix the pre-existing breakage first")          # 8b2

    tails_on = state.answers.tails                         # 9 · Step 1d (not a pass/fail check)

    owner_repo, me = resolve_repo_and_login()              # 10 · Step 2

    if auto_solve:                                         # 10a · Step 3 under the flag
        run = mktemp_dir("/tmp/address-pr-comments.XXXXXX")  # 10a1 · persisted
        # 10a2 · fetch pass, foreground: 3a-3e, then writes items.json,
        #        pr.diff and candidates.json (inline threads, unresolved or
        #        resolved with no signed reply of this skill's, whose latest
        #        comment is not ME's and that hold no ME marker).
        dispatch("general-purpose · sonnet · high", pass_="fetch", run=run)
        # 10a2a · recompute the candidates from gql.json with --me and the
        #         by/in filters; name each thread missing or extra.
        while check_auto_solve_fetch_candidates(run, me, filters) != 0:
            if already_redispatched:                       # 10a2b
                return stop(checker_output)                # 10a2c · nothing committed or posted
            dispatch("general-purpose · sonnet · high", pass_="fetch",
                     extra=checker_output)                 # 10a2d · once
        if candidates(run):                                # 10a3
            # 10a4 · the judge: pinned opus · high, so no model= in the call.
            #        Writes judge-rulings.json: AI! / AI? / none + PT-BR reason
            #        + evidence. Its markers are never posted to GitHub.
            dispatch("code-reviewer", pinned=True, background=False, run=run)
            while check_auto_solve_judge_coverage(run) != 0:   # 10a5
                if already_redispatched:                   # 10a5a
                    return stop(checker_output)            # 10a5a1 · nothing committed or posted
                dispatch("code-reviewer", extra=checker_output)  # 10a5b · once
        # 10a6 · cluster pass, foreground: each AI! ruling counts as a
        #        ME marker tagged (judge); none and AI? threads stay out.
        clusters = dispatch("general-purpose · sonnet · high", pass_="cluster", run=run)
    else:
        # 11 · Step 3 first pass - ONE subagent, general-purpose · sonnet · high,
        #      background. Runs 3a-3e and 3h: fetch, filter, and write every
        #      unresolved thread (or resolved with no signed reply of this
        #      skill's) into the verdict file, reusing the PR's earlier file
        #      and its marks. Returns only the file path and finding counts.
        verdict_file = dispatch("general-purpose · sonnet · high", background=True)

        # 11a · Pause for marks: one chat message naming the file and its
        #       finding count, then stop. The developer marks findings in the
        #       file and says the marks are in; that message approves every
        #       commit, push and reply. Nothing is clustered or committed yet.
        wait_for_marks_are_in(verdict_file)                # 11a

        # 11b · Marks pass - the same agent, background, 3a-3g skipping 3h,
        #       reading marks from the verdict file only. Per AI! it
        #       generalizes the finding into a PR-wide Rule and sweeps every
        #       added line for Sites. It returns no answer and no concern. Items
        #       dropped as already answered are listed (url + note preview),
        #       and step 5 lets the user pull one back. Returns only the
        #       proposal block.
        clusters = dispatch("general-purpose · sonnet · high", background=True)   # 11b

    if not clusters:                                       # 12
        if auto_solve and none_rulings(run):               # 12a
            post_none_replies(run)                         # 12a1 · same as 25d1, steps 4-8 skipped
            return print(final_summary())                  # 12a1 · then step 10
        return stop("no candidate comments")               # 12a2

    # 12b · same message as step 4, never waits on the window; once per run.
    launch_learn_run(f"/improve-from-user PR {owner_repo}#{pr}")   # 12b

    # 13 · Step 4 - tasklist BEFORE any chat or edit, so it survives compaction.
    #      One parent [Task] per cluster, one [Sub-Step] per marker with
    #      metadata.mark = AI! | AI | AI?. Parent metadata holds
    #      comment_ids, thread_ids, urls. An answer-only cluster still gets a [Task].
    for c in clusters:
        parent = tasklist_add(f"[Task] {c.title}", metadata=c.ids_and_urls)
        for marker in c.markers:
            tasklist_add(f"[Sub-Step] {marker}", metadata={"mark": marker.mark})

    if auto_solve:                                         # 13a
        # 13a1 · no debate and no Plan subagent: each user AI? replies with the
        #        answer main wrote into the verdict file, each judge AI? posts its question to ME, each AI! is applied as proposed, and the
        #        proposal's cluster order + reply texts are persisted as the plan.
        state.write(plan_from_proposal(clusters))          # 13a1
    else:
        debate_then_plan(clusters)                         # 14-17 below

    # 14 · Step 5 - ONE chat message: answer EVERY marked AI? from the
    #      finding and the code, then challenge each AI! that looks wrong,
    #      over-reaching, or already handled. Each tied to path:line.
    #      It lists every apply cluster's Rule + Sites, contested or not, and
    #      asks for no approval: the "marks are in" message already gave it.
    send_qa_message(clusters)

    # 14a · wait for a reply only when the message answered an AI? finding
    #       or challenged an AI! one; with nothing to say, go to step 6.
    while raised_challenge_or_answered_ai_question(clusters):   # 14a, debate in chat
        reply = read_user()
        if is_bare_ok(reply) and len(open_items()) > 1:    # 15a
            ask_which_items_it_closes()                    # 15a1
        elif reply.names_a_conclusion:                     # 15b
            # "change X" / "tell the reviewer Y" / "drop it" - no GitHub round-trip
            record_planned_command_or_reply(reply)         # 15b1 · persisted to the run-state file
            tasklist_add("[Sub-Step] <conclusion>", parent=c.task)  # 15b1 · its own sub-step
        if reply.says_question_is_clear:                   # 15c
            mark_sub_step_done(reply.question)             # 15c1
        # 15 · handle the reply first, then leave only when it changed no
        #      decision and nothing is open; no extra approval round exists
        if not (open_questions() or open_challenges() or reply.names_a_conclusion):
            break

    # The "marks are in" message (or --auto) approved every commit, the
    # push and every reply: bypassPermissions means none of them fires a
    # permission prompt.

    # 16 · Step 6 - ONE Plan subagent, sonnet · medium, foreground, read-only.
    #      Follows references/plan-draft.md: reads the run-state file +
    #      reply-patterns.md and returns only the
    #      plan: per cluster intent (apply / answer / drop), for apply the
    #      Rule + Sites exactly as the file holds them, a one-line reply
    #      preview per reply. Every AI? cluster: a reply, or "no reply - <reason>".
    plan = dispatch("Plan · sonnet · medium", background=False, reads=state)

    # 17 · nobody else reviews the plan, so main checks it against the
    #      run-state file: same clusters, intents equal to the file's actions,
    #      apply Sites equal to the file's, every AI? cluster covered. Main
    #      fixes a mismatch from the file, or builds the plan from the file
    #      itself if the agent errored or returned no plan - never
    #      re-dispatches, never asks.
    plan = check_against(state, plan) if plan else build_plan_from(state)   # 17
    state.write(plan)          # 17 · steps 7, 9, 10 re-read it after a compaction
    post_chat_line(f"next: commits, push, replies per the plan in {state.path}")  # 17 · never waits

    # ---- Step 7 · from here on, no questions to the user ----
    if tails_on:                                           # 18 · Step 7 opening captures
        batch_base_sha = git("rev-parse", "HEAD")          # 18a
    if state.answers.repo_green_gate:                      # 18b
        # 18b1 · mode=baseline: fixes nothing, records evidence to diff against later.
        dispatch("repo-green-runner", mode="baseline", background=True)  # 18b1

    while apply_clusters_remaining():                      # 19 · in the plan's order
        c = next_apply_cluster()
        load_skill("code-standards", "test-standards", "doc-standards")  # 19a
        for site in c.sites:                               # 19b
            # 19b · located by CONTENT, not line number - earlier cluster
            #       commits shift lines. No match -> skip, list in Step 10.
            if not content_still_matches(site):
                sites_skipped.append(site)
                continue
            edit(site)                      # every site, not only commented lines
        git("add", only_files_in_scope_of(c))              # 19c
        load_skill("commit-standards")                     # 19d
        # 19e · subject `type(scope): cluster title`; body: blank line, then
        #       `Addresses:` (comment URLs) and `Sites:` (edited sites).
        sha = git("commit")                                # 19e
        # 19f · both surfaces updated: the [Task]'s metadata and the run-state file.
        tasklist_update(c.task, metadata={"action": c.action, "commit_sha": sha,
                                     "status": "done"})
        state.write(c)
        mark_done(c.command_sub_steps)                     # 19f · after capturing the SHA

        if touched_files_outside(c.scope):                 # 19g
            # 19g1 · no one to ask, so the split is always made and
            #        reported in Step 10; a separate commit stays revertable.
            drift_sha = git("commit", files=outside_scope)  # 19g1 · [Drift] commit

    # 20 · repo-green GATE, opt-in, after all apply clusters, before the push.
    #      Fixes only batch-caused red; never touches pre-existing red.
    if state.answers.repo_green_gate:                      # 20
        dispatch("repo-green-runner", mode="gate", background=True)  # 20a
        verdict = read_gate_verdict()                      # 20b
        if verdict == "HALT":                              # 20b
            # 20b1 · never push broken commits; never hand-fix what the
            #        runner already handed back.
            return abort("repo-green gate HALT - surface surviving red")  # 20b1

    # 21 · Step 7 - fix verification, ONCE, every run (with and without
    #      --auto). One fresh general-purpose opus reviewer per cluster that gets
    #      a reply, parallel, background; each sees only the thread text + URL,
    #      Rule + Sites, commit SHA(s) and planned reply - never the run's reasoning.
    verdicts = dispatch_parallel("general-purpose", model="opus",
                                 per=clusters_with_a_reply)   # 21 · solved / not solved + gap
    if any(v.not_solved for v in verdicts):                # 22
        # 22a · fix each gap once and never re-verify: a failed fix is reported,
        #       not retried, and its reply says what remains open.
        for v in verdicts.not_solved:
            if v.code_gap:
                sha = dispatch(same_agent_as_step_7, follow_up_commit=True)  # 22a · never amend
                v.cluster.commit_shas.append(sha)          # 22a · tasklist metadata + run-state file
            else:
                state.rewrite_reply(v.cluster)             # 22a · reply gap only

    # 23 · Step 8 - single batch push, no confirmation: step 1b verified the
    #      branch and the "marks are in" message (or the --auto flag) covered the push.
    git("push")                                            # 23
    if push_rejected_remote_moved():                       # 24
        # 24a · the commits stand; never auto-rebase. The user resolves the
        #       divergence, then only the push is re-attempted, skipping step 7.
        return abort("remote moved")                       # 24a

    # ---- Step 9 · one reply per reply target, skipping "no reply" clusters ----
    # A target is one thread_id, one top-level comment, or one review-summary -
    # never a single comment inside a thread, which would post duplicates.
    while targets_remaining_in_planned_clusters():         # 25
        # 25a · per reply-patterns.md templates (apply / answer / drop; main
        #       loads it itself before the first reply, and reloads it if a
        #       compaction dropped it). Signature none only on text
        #       the user dictated verbatim. Loop, never batch.
        #       inline -> GraphQL addPullRequestReviewThreadReply(thread_id)
        #       top-level / review-summary -> REST issue comment
        #       cluster also holds an AI? -> append the answer summary after the commit URL
        #       a cluster with several commits -> one commit URL per commit
        #       judge-marked cluster -> the auto-solve judge signature instead
        result = post_reply(next_target())                 # 25a
        if result.gh_api_failed:                           # 25b
            retry = retry_gh_api_once()                    # 25b1
            if not retry.succeeded:                        # 25b2
                skip_and_list_in_final_report()            # 25b3 · target URL + unposted text
                continue                                   # 25b3 · cluster's [Task] stays open; loop never stops
        if cluster_done_or_no_reply(target):               # 25c
            mark_done(cluster.task, cluster.open_sub_steps)  # 25c · last reply posted, or plan said "no reply"

    if auto_solve and none_rulings(run):                   # 25d
        # 25d1 · one signed PT-BR reply per none thread: the ruling's reason,
        #        then its evidence; same retry-once-then-list rule as 25b.
        post_none_replies(run)                             # 25d1

    if tails_on:                                           # 26 · Step 9b
        # 26a · tail pair per opt-in-gates.md: 2x code-reviewer, parallel,
        #       background, BASE_REF = batch_base_sha, no spec/plan.
        #       Report-only: the check-reviewer-writes.sh hook enforces it.
        dispatch_parallel("code-reviewer", base_ref=batch_base_sha)  # 26a

    if not developer_asked_merge_forward:                  # 26g · Step 9c, opt-in only
        stack = skipped("not asked")                       # 26g · never asked, --auto never turns it on
    else:
        stack = check_stack_merged_forward(pr, json=True)  # 26b
    if stack.exit == 1:                                    # 26b
        first = stack.merge_order[0]                       # 26d · direct child only
        if first.parent == pr.head_branch:                 # 26d
            seed_task(first)                               # 26c · one task, this pair only
            # 26e · per stack-merge-forward.md: fetch, child's clean
            #       worktree or a temp one, merge --no-edit, validate,
            #       push (never --force), mark the pair's task done.
            merge_validate_push(first)                     # 26e · conflict / red / dirty / rejected: STOPPED
        defer_rest(stack.merge_order, pr.head_branch)      # 26f · every other pair:
                                                           #       "deferred - merged on <child>'s own turn"

    # 26h · Step 9d - after the last push (9c's merge-forward push, else step 8's).
    #       Toggle "Watch CI after pushing?" defaults yes; --auto with no
    #       flag answering it keeps yes and asks nothing; --in-watch makes it no.
    #       Nothing pushed: no watch. The watch gets this run's auto-solve mode.
    if watch_toggle and not in_watch and pushed_anything:  # 26h
        start_watch_pr(pr, auto_solve=auto)                # 26i

    # 27 · Step 10 - applied / sites skipped / answered / dropped / no reply
    #      (per plan) / drift commits / fix verification counts / reply failures (target URL + unposted
    #      text) / open threads link,
    #      plus the repo-green verdict (when it ran) and tails report paths,
    #      and the stack merge-forward outcome per pair.
    #      Under --auto: judge-marked clusters tagged (judge), plus the
    #      judge's ruling counts and the none replies posted. No thread is resolved.
    return print(final_summary())
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. /address-pr-comments PR# [filters] [--auto] [--in-watch]"]):::start
  n2["2. Create run-state file<br/>scratchpad/address-pr-comments_&lt;session_id&gt;_&lt;ts&gt;.json"]:::state
  n2a{"2a. --auto passed?"}
  n2a1["2a1. Load references/auto-solve-judge.md; ask nothing<br/>defaults: abort off the PR branch, on a dirty tree,<br/>or when HEAD is not the PR head commit;<br/>no baseline, no repo-green gate, no tails"]:::skill
  n3["3. Step 0: git status --porcelain;<br/>probe lint/test runner markers;<br/>compare PR head branch to current branch;<br/>git worktree list (all read-only)"]
  n4["4. Step 0: ask-me call, 4 per call<br/>(only conditions that hold; a 5th/6th goes in a second call)<br/><br/>- Switch this checkout to the PR branch?<br/>(if not on it and no other worktree holds it)<br/>- Dirty tree -&gt; commit now? (if dirty)<br/>- Green baseline check? (default no)<br/>- Runner pick (if ambiguous/none)<br/>- Repo-green gate after changes? (default no)<br/>- Tails after this batch? (default no)"]:::gate
  n5["5. Persist step-0 answers to<br/>run-state file - survives compaction"]:::state
  n6{"6. Step 1a &middot; Branch answer stop_here,<br/>or working tree dirty?<br/>(1a-1d run sequentially, fail-fast on first failure;<br/>persisted step-0 answers decide)"}
  n6a["6a. Abort before committing anything:<br/>user chose not to switch branch"]
  n6b["6b. Dirty-tree answer commit_now"]
  n6b1["6b1. Load commit-standards<br/>(skill load)"]:::skill
  n6b2["6b2. Commit the dirty files<br/>on the current branch, before any switch"]
  n6c["6c. Dirty-tree answer stop_here"]
  n6c1["6c1. Abort: user chose to stop"]
  n7{"7. Step 1b &middot; On PR's branch?"}
  n7a{"7a. Branch answer switch?"}
  n7a1["7a1. Abort: not on PR branch<br/>run gh pr checkout, or work in<br/>the worktree that already holds it"]
  n7a2["7a2. gh pr checkout &lt;n&gt;<br/>then re-read the current branch"]
  n7a3{"7a3. Checkout succeeded<br/>and branch matches?"}
  n7a3a["7a3a. Abort with git's error<br/>never stash or force"]
  n7a4["7a4. Run the post-checkout steps the repo's CLAUDE.md names<br/>(rebuild a library, regenerate a client)"]
  n8{"8. Step 1c &middot; Baseline check<br/>opted in (step 0)?"}
  n8a["8a. Step 1c &middot; Run lint then test"]
  n8b{"8b. Step 1c &middot; Lint and test green?"}
  n8b1["8b1. Load debug-standards<br/>(skill load)"]:::skill
  n8b2["8b2. Abort: fix pre-existing<br/>breakage first"]
  n9["9. Step 1d: read persisted tails answer<br/>(not a pass/fail check; default no)"]:::state
  n10["10. Step 2: Resolve owner/repo<br/>and own gh login"]
  n10a{"10a. Step 3 &middot; --auto passed?"}
  n10a1["10a1. mktemp -d /tmp/address-pr-comments.XXXXXX<br/>persist the run dir"]:::state
  n10a2["10a2. Fetch pass: step-3 subagent, foreground<br/>3a-3e, then writes items.json, pr.diff, candidates.json<br/>(inline threads unresolved, or resolved with no signed skill reply,<br/>not last answered by ME, holding no ME marker)"]:::dispatch
  n10a2a{"10a2a. check-auto-solve-fetch-candidates.py<br/>exit 0?"}
  n10a2b{"10a2b. Fetch pass already<br/>re-dispatched once?"}
  n10a2c["10a2c. Stop with the checker output<br/>nothing committed or posted"]
  n10a2d["10a2d. Re-dispatch the fetch pass once<br/>with the checker output"]:::dispatch
  n10a3{"10a3. candidates.json<br/>non-empty?"}
  n10a4["10a4. Judge: agent-pinned code-reviewer<br/>opus &middot; high, foreground, fresh context<br/>writes judge-rulings.json: AI! / AI? / none<br/>none = PT-BR reason + evidence; markers never posted"]:::dispatch
  n10a5{"10a5. check-auto-solve-judge-coverage.py<br/>exit 0?"}
  n10a5a{"10a5a. Judge already<br/>re-dispatched once?"}
  n10a5a1["10a5a1. Stop with the checker output<br/>nothing committed or posted"]
  n10a5b["10a5b. Re-dispatch the judge once<br/>with the checker output"]:::dispatch
  n10a6["10a6. Cluster pass: step-3 subagent, foreground<br/>each AI! ruling counts as a ME marker, tagged (judge);<br/>none and AI? threads stay out; returns the proposal block"]:::dispatch
  n11["11. Step 3 first pass: dispatch subagent<br/>general-purpose &middot; sonnet &middot; high<br/>background<br/><br/>3a-3e and 3h: fetch, filter, write every unresolved thread<br/>(or resolved with no signed skill reply) into the verdict file,<br/>reusing the PR's earlier file and its marks<br/>Returns only the file path and finding counts"]:::dispatch
  n11a["11a. Pause for marks: one chat message naming the verdict file<br/>and its finding count, then stop<br/>developer marks findings and says the marks are in<br/>that message approves every commit, push and reply"]:::gate
  n11b["11b. Marks pass: same agent, background<br/>3a-3g skipping 3h, marks read from the verdict file only<br/><br/>AI! cluster: generalizes the finding into a PR-wide Rule,<br/>sweeps every added line, returns Sites (before -&gt; after previews)<br/>Returns no answer and no concern<br/>Lists items dropped as already answered (url + note preview)<br/>Returns only the proposal block"]:::dispatch
  n12{"12. Subagent found zero<br/>candidate comments?"}
  n12a{"12a. --auto with<br/>a none ruling?"}
  n12a1["12a1. Skip steps 4-8: post the none replies (as 25d1),<br/>then print the step-10 summary"]
  n12a2["12a2. Stop - no candidate comments"]
  n12b["12b. Step 3: launch lateral learn run<br/>/improve-from-user PR &lt;OWNER_REPO&gt;#&lt;n&gt;<br/>same message as step 4, never wait on the window"]:::dispatch
  n13["13. Step 4: Create the tasklist (before any chat or edit)<br/>one parent [Task] per cluster<br/>one [Sub-Step] per marker, metadata.mark = AI! | AI | AI?<br/>parent metadata: comment_ids, thread_ids, urls<br/>(an answer-only cluster still gets a [Task])"]:::state
  n13a{"13a. --auto passed?"}
  n13a1["13a1. No debate, no Plan subagent:<br/>each user AI? replies with the answer main wrote into the verdict file,<br/>each judge AI? posts its question to ME,<br/>each AI! is applied as proposed;<br/>persist cluster order + reply texts as the plan"]:::state
  n14["14. Step 5: ONE chat message<br/>answer EVERY marked AI? from the finding and the code first,<br/>then challenge each AI! that looks wrong, over-reaching,<br/>or already handled<br/>each tied to path:line;<br/>lists every apply cluster's Rule + Sites;<br/>asks for no approval (the marks-are-in message gave it)"]:::gate
  n14a{"14a. Answered an AI? finding<br/>or raised a challenge?"}
  n15{"15. Reply handled: any question or<br/>challenge open, or did it change a decision?"}
  n15a{"15a. User replies: bare ok while<br/>several items are open?"}
  n15a1["15a1. Ask which open items it closes<br/>(never guess)"]:::gate
  n15b{"15b. User names a conclusion?<br/>(change X / tell reviewer Y / drop it)"}
  n15b1["15b1. Record as a planned command or reply,<br/>persisted to the run-state file<br/>(no GitHub round-trip)<br/>+ its own [Sub-Step] under the cluster's [Task]"]:::state
  n15c{"15c. User says a question<br/>is clear?"}
  n15c1["15c1. Mark that question's sub-step done"]:::state
  n16["16. Step 6: Dispatch Plan subagent<br/>Plan &middot; sonnet &middot; medium &middot; foreground, read-only<br/><br/>Follows references/plan-draft.md: reads the run-state file + reply-patterns.md<br/>returns only the plan: per cluster intent apply / answer / drop;<br/>apply: Rule + Sites exactly as the file holds them;<br/>one-line reply preview, or explicit no reply - reason"]:::dispatch
  n17["17. Main checks the plan against the run-state file<br/>(same clusters, intents, apply Sites; every AI? covered)<br/>fixes a mismatch from the file, or builds the plan itself if the agent errored or returned none;<br/>persists the plan, posts one chat line<br/>next: commits, push, replies per the plan - never waits"]:::state
  n18{"18. Step 7 &middot; Tails toggle on?"}
  n18a["18a. Capture BATCH_BASE_SHA = git rev-parse HEAD<br/>before the first commit"]:::state
  n18b{"18b. Repo-green gate<br/>toggle on (step 0)?"}
  n18b1["18b1. Dispatch repo-green-runner<br/>mode=baseline (background)<br/><br/>Fixes nothing; records log path,<br/>failure signatures, suite inventory<br/>for the gate below to diff against"]:::dispatch
  n19{"19. Step 7 &middot; More apply clusters<br/>to commit? (plan's order)"}
  n19a["19a. Load code-standards / test-standards /<br/>doc-standards as applicable<br/>(skill load)"]:::skill
  n19b["19b. Edit every site of the cluster (not only the commented lines),<br/>each located by content, not line number;<br/>a site whose content no longer matches is skipped<br/>and listed in the final report"]
  n19c["19c. Stage only files relevant to the cluster"]
  n19d["19d. Load commit-standards<br/>(skill load)"]:::skill
  n19e["19e. Commit: type(scope): cluster title<br/>body: blank line, then Addresses: (comment URLs)<br/>+ Sites: (edited sites)"]
  n19f["19f. Update cluster's [Task] metadata<br/>+ run-state file<br/>(action, commit_sha, status)<br/>then mark the cluster's command sub-steps done"]:::state
  n19g{"19g. Edits touched files<br/>outside cluster scope?"}
  n19g1["19g1. Always split them into a separate [Drift] commit<br/>(user is away, so no question)<br/>listed in the final report"]
  n20{"20. Repo-green gate<br/>toggle on (step 0)?"}
  n20a["20a. Dispatch repo-green-runner<br/>mode=gate (background)<br/><br/>Fixes only batch-caused red<br/>(own 3-cycle/signature budget);<br/>never touches pre-existing red"]:::dispatch
  n20b{"20b. Gate verdict?<br/>GREEN / GREEN-WITH-EXCEPTIONS / HALT"}
  n20b1["20b1. Abort: stop before push<br/>surface surviving red set<br/>never hand-fix, never auto-retry"]
  n21["21. Step 7 &middot; Fix verification, once: dispatch one general-purpose &middot; opus reviewer<br/>per cluster that gets a reply (parallel, background)<br/>gets only thread text + URL, Rule + Sites, commit SHA(s), planned reply<br/>answers solved / not solved + gap + path:line"]:::dispatch
  n22{"22. Any thread<br/>not solved?"}
  n22a["22a. Main fixes each gap once, never re-verifies<br/>code gap: same agent as step 7, follow-up commit (never amend),<br/>SHA added to the cluster's commit list<br/>reply gap: rewrite reply text in run-state file<br/>a failed fix is reported; its reply says what stays open"]:::state
  n23["23. Step 8: git push origin &lt;branch&gt; - single batch push<br/>no confirmation (the marks-are-in message, or the --auto flag, covered it)"]
  n24{"24. Push rejected<br/>remote moved?"}
  n24a["24a. Abort: surface to user<br/>commits stand, never auto-rebase<br/>user resolves; only the push is re-attempted"]
  n25{"25. Step 9 &middot; More reply targets in<br/>clusters with a planned reply?<br/>(target = one thread_id, top-level, or review-summary)"}
  n25a["25a. Post reply per reply-patterns.md templates<br/>(main loads it itself before the first reply)<br/>apply / answer / drop<br/>signature none only on user-dictated text<br/>inline &rarr; GraphQL addPullRequestReviewThreadReply<br/>top-level/review-summary &rarr; REST issue comment<br/>cluster also holds an AI? &rarr; append the answer summary after the commit URL<br/>judge-marked cluster &rarr; auto-solve judge signature"]:::gate
  n25b{"25b. gh api<br/>call failed?"}
  n25b1["25b1. Retry gh api once"]
  n25b2{"25b2. Retry<br/>succeeded?"}
  n25b3["25b3. Skip reply; cluster's [Task] stays open<br/>list target URL + unposted text in final report"]
  n25c["25c. Cluster's last reply posted, or plan said no reply:<br/>mark its parent [Task] and any open sub-steps done"]:::state
  n25d{"25d. --auto with<br/>a none ruling?"}
  n25d1["25d1. Post one signed PT-BR reply per none thread<br/>reason + Evidência: path:line / URL / SHA<br/>retry once, then list the failure in the final report"]:::gate
  n26{"26. Step 9b &middot; Tails toggle on<br/>(step 1d)?"}
  n26a["26a. Dispatch code-reviewer tail pair per opt-in-gates.md<br/>2x code-reviewer, parallel, background<br/>BASE_REF = BATCH_BASE_SHA, no spec/plan<br/>report-only (check-reviewer-writes.sh hook enforces it)"]:::dispatch
  n26g{"26g. Step 9c &middot; developer asked<br/>for a merge forward?<br/>(never asked; --auto alone never)"}:::gate
  n26b{"26b. check-stack-merged-forward.py<br/>--json exit code?"}
  n26d{"26d. First merge_order pair's parent<br/>is this PR's branch?<br/>(direct child only)"}
  n26c["26c. One task for that pair only"]:::state
  n26f["26f. Report every other pair<br/>deferred - merged on &lt;child&gt;'s own turn"]:::state
  n26e{"26e. Merged, validated and pushed?<br/>per stack-merge-forward.md<br/>child's clean worktree or a temp one<br/>merge --no-edit, never --force / rebase"}:::gate
  n26h{"26h. Step 9d &middot; watch toggle yes,<br/>no --in-watch, and a push happened?<br/>(--auto keeps the default yes)"}:::gate
  n26i["26i. Start watch-pr on this PR<br/>auto-solve on with --auto, off without it"]:::dispatch
  n27["27. Step 10: Print final summary<br/>applied / sites skipped / answered / dropped /<br/>no reply (per plan) / drift commits /<br/>fix verification counts (solved / fixed after review / fix failed) /<br/>reply failures (target URL + unposted text) / open-threads link<br/>+ repo-green verdict (if it ran)<br/>+ tails report paths and top findings (if they ran)<br/>+ stack merged forward: pushed SHA / STOPPED / deferred per pair<br/>+ watch: started (auto-solve on / off) or not started, with the reason<br/>--auto: (judge) tags, ruling counts, none replies posted;<br/>no thread is ever resolved"]

  n1 --> n2
  n2 --> n2a
  n2a -->|"yes"| n2a1
  n2a1 --> n5
  n2a -->|"no"| n3
  n3 --> n4
  n4 --> n5
  n5 --> n6
  n6 -->|"branch stop_here"| n6a
  n6 -->|"clean / proceed_without_committing"| n7
  n6 -->|"dirty"| n6b
  n6b --> n6b1
  n6b1 --> n6b2
  n6b2 --> n7
  n6 -->|"dirty"| n6c
  n6c --> n6c1
  n7 -->|"yes"| n8
  n7 -->|"no"| n7a
  n7a -->|"no - another worktree holds it, or unanswered"| n7a1
  n7a -->|"yes"| n7a2
  n7a2 --> n7a3
  n7a3 -->|"no"| n7a3a
  n7a3 -->|"yes"| n7a4
  n7a4 --> n8
  n8 -->|"no / unanswered"| n9
  n8 -->|"yes"| n8a
  n8a --> n8b
  n8b -->|"red"| n8b1
  n8b1 --> n8b2
  n8b -->|"green"| n9
  n9 --> n10
  n10 --> n10a
  n10a -->|"yes"| n10a1
  n10a1 --> n10a2
  n10a2 --> n10a2a
  n10a2a -->|"yes"| n10a3
  n10a2a -->|"no"| n10a2b
  n10a2b -->|"yes"| n10a2c
  n10a2b -->|"no"| n10a2d
  n10a2d --> n10a2a
  n10a3 -->|"no - empty"| n10a6
  n10a3 -->|"yes"| n10a4
  n10a4 --> n10a5
  n10a5 -->|"yes"| n10a6
  n10a5 -->|"no"| n10a5a
  n10a5a -->|"yes"| n10a5a1
  n10a5a -->|"no"| n10a5b
  n10a5b --> n10a5
  n10a6 --> n12
  n10a -->|"no"| n11
  n11 --> n11a
  n11a -->|"marks are in"| n11b
  n11b --> n12
  n12 -->|"yes"| n12a
  n12a -->|"yes"| n12a1
  n12a -->|"no"| n12a2
  n12 -->|"no"| n12b
  n12b --> n13
  n13 --> n13a
  n13a -->|"yes"| n13a1
  n13a1 --> n18
  n13a -->|"no"| n14
  n14 --> n14a
  n14a -->|"yes - wait for the reply"| n15a
  n14a -->|"no - nothing to say"| n16
  n15 -->|"yes - wait for the next reply"| n15a
  n15a -->|"yes"| n15a1
  n15a1 --> n15
  n15a -->|"no"| n15b
  n15b -->|"yes"| n15b1
  n15b1 --> n15c
  n15b -->|"no"| n15c
  n15c -->|"yes"| n15c1
  n15c1 --> n15
  n15c -->|"no"| n15
  n15 -->|"no - nothing open, no decision changed"| n16
  n16 --> n17
  n17 --> n18
  n18 -->|"yes"| n18a
  n18a --> n18b
  n18 -->|"no"| n18b
  n18b -->|"yes"| n18b1
  n18b1 --> n19
  n18b -->|"no"| n19
  n19 -->|"yes"| n19a
  n19a --> n19b
  n19b --> n19c
  n19c --> n19d
  n19d --> n19e
  n19e --> n19f
  n19f --> n19g
  n19g -->|"yes"| n19g1
  n19g1 --> n19
  n19g -->|"no"| n19
  n19 -->|"no - all committed"| n20
  n20 -->|"yes"| n20a
  n20a --> n20b
  n20b -->|"GREEN / GREEN-WITH-EXCEPTIONS"| n21
  n20b -->|"HALT"| n20b1
  n20 -->|"no"| n21
  n21 --> n22
  n22 -->|"yes"| n22a
  n22a --> n23
  n22 -->|"no"| n23
  n23 --> n24
  n24 -->|"yes"| n24a
  n24 -->|"no"| n25
  n25 -->|"yes"| n25a
  n25a --> n25b
  n25b -->|"no"| n25c
  n25b -->|"yes"| n25b1
  n25b1 --> n25b2
  n25b2 -->|"yes"| n25c
  n25b2 -->|"no"| n25b3
  n25b3 --> n25
  n25c --> n25
  n25 -->|"no - all replied"| n25d
  n25d -->|"yes"| n25d1
  n25d1 --> n26
  n25d -->|"no"| n26
  n26 -->|"yes"| n26a
  n26a --> n26g
  n26 -->|"no"| n26g
  n26g -->|"yes"| n26b
  n26g -->|"no - not asked"| n26h
  n26b -->|"exit 1"| n26d
  n26b -->|"exit 0 / 2"| n26h
  n26d -->|"yes"| n26c
  n26c --> n26e
  n26d -->|"no"| n26f
  n26e -->|"yes / no (STOPPED)"| n26f
  n26f --> n26h
  n26h -->|"yes"| n26i
  n26h -->|"no"| n27
  n26i --> n27

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
```
