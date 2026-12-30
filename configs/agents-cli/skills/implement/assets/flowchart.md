---
words-budget: off
lines-budget: off
---

# Implement workflow

The [implement skill](../SKILL.md) defines the workflow. Its numbered steps take precedence over the diagrams and pseudo-code. Match numbered comments to diagram node IDs to check coverage.

The diagrams and pseudocode below assume GitHub access. When access alone fails, follow [pending publication](../references/failure-and-halt.md#pending-publication) in place of every push or PR halt below. Keep local checks running. Resume the remote steps in order once access returns.

## Glossary

- **Agent dispatch** - The agent definition specifies its model. A background agent runs while the orchestrator continues. ∥ means the agents run at the same time.

- **Agent reports**. `done` supplies commits. `blocked` names the obstacle. `partial` reports unfinished work. `Needs-TDD` transfers the affected part to the task's TDD team.

- **Batch base** - The commit at the start of a unit. The unit saves it as `BATCH_BASE_SHA` for review, tests, and reporting.

- **`by-hand`** - The push route for the default branches `main` and `master`. It skips remote publishing and watches.

- **Dispatch lane**. Planned tests select one `general-purpose` coordinator per task. Otherwise `direct-coder` owns it.

- **TDD team**. One coordinator gives all task cases to a writer, a fresh RED verifier and a GREEN coder, in order.

- **Full-suite gate** - Runs repository-wide lint and tests against a preflight baseline. The local full-suite policy controls eligibility.

- **Full-suite verdicts** - `GREEN` passes. `GREEN-WITH-EXCEPTIONS` requires an independent comparison and a [draft PR decision](../../quality-gate/SKILL.md). `HALT` stops on surviving failures or missing input.

- **Loop verdicts**. `pending` holds incomplete reviews. `challenge` requires reassessment. Rejection holds only its ID. `recovery` blocks the defect, approval and dependents. `stuck` blocks dependents. `halt-budget` stops dispatch.

- **`NOT PROVEN`** - A required check has insufficient current evidence. After-deploy verification stays pending until the expected merge and deploy are verified.

- **Plan ID leak** - An internal task ID or PR label in a commit message whose readers lack the plan context.

- **Quality-gate publication hold** - An unresolved fix judgment or a missing or failed required check on the final commit. It stops branch splitting, re-push, and opening the pull request.

- **Stack mode**. Native mode uses `gh-stack` for a linear chain across units. Merge mode supports multiple parents and is the fallback.

- **Stacked delivery** - Each task in a unit opens a PR based on the previous task. For PR-label runs, a separate plan setting controls stacking across units.

- **State phases** - `tasks`, `gates` and `tails` identify unfinished work. Only the supervisor can authorize one continuation. `watching`, `presented` and `halted` do not qualify.

- **TDD** - Test-driven development. RED is a failing test. GREEN is the passing test after the fix.

- **Unit** - One `PR-N` plan entry, or all selected tasks in a task-ID run.

## Flowchart

The main delivery starts by resolving the plan. A merge or deployment notification starts [after-deploy verification](#resume-after-deployment) directly.

### Overall flow

~~~mermaid
flowchart TD
  invocation(["Implementation request or merge/deploy notice"]):::start
  resolve["Resolve the plan and delivery defaults"]
  mode["Choose stacked or single-PR delivery"]
  checkout["Validate dependencies and prepare the checkout"]
  seed["Seed the tasklist and state"]
  unit["Start the unit and choose a dispatch lane"]
  wave["Run a parallel wave"]
  dispatch["Dispatch and evaluate its report"]
  advance["Record failures and advance"]
  push["Push and record the branches"]
  gates["Run review and full-suite gates"]
  package["Split refactors, re-push, and write proof"]
  draft["Open pull requests and print the package"]
  halt["Halt or close the invocation"]
  deploy["Resume after deployment"]
  finished(["Invocation ends"])

  invocation -->|"Implementation"| resolve
  invocation -->|"Merge or deployment notice"| deploy
  resolve -->|"Plan and defaults resolved"| mode
  resolve -->|"Unresolved plan or interrupted watch"| finished
  mode -->|"Delivery mode resolved"| checkout
  mode -->|"Invalid plan or invocation"| finished
  checkout -->|"Checks pass"| seed
  checkout -->|"Checks fail"| finished
  seed --> unit
  unit -->|"Readiness or base check failed"| halt
  unit -->|"Multiple eligible tasks"| wave
  unit -->|"One eligible task"| dispatch
  unit -->|"No eligible task"| advance
  wave -->|"One task after filtering"| dispatch
  wave -->|"Wave reports"| advance
  wave -->|"Merge conflict"| halt
  dispatch -->|"Accepted or failed report"| advance
  advance -->|"Authorized retry"| dispatch
  advance -->|"Next eligible task"| unit
  advance -->|"Unit ready for gates"| push
  advance -->|"Cannot proceed"| halt
  push -->|"Branch state recorded"| gates
  push -->|"Push fails"| halt
  gates -->|"Checks pass or are disabled"| package
  gates -->|"Required check cannot clear"| halt
  package -->|"Proof written"| draft
  package -->|"Split, revalidation or push fails"| halt
  draft -->|"Next delivery unit"| unit
  draft -->|"Pull request dispatch fails"| halt
  draft -->|"Final delivery, with CI watch if enabled"| finished
  halt --> finished
  deploy --> finished

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Resolve the plan and delivery defaults

~~~mermaid
flowchart TD
  n1(["1. /implement with task IDs or pull request labels"]):::start
  n1a["1a. Load proof-standards"]:::skill
  n1b["1b. Report interrupted watch, list unreviewed commits, mark presented, and end"]:::state
  n2["2. Step 1.1 · Find plan and optional matching spec in the current directory"]
  n3{"3. Unique plan selection?"}
  n3a["3a. Ask for candidate selection or missing path"]:::gate
  n3b(["3b. Stop if --auto needs input or no plan path is supplied"])
  n4["4. Step 1.2 · State defaults and explicit overrides before dispatch"]:::state

  n1 -->|"Interrupted watch"| n1b
  n1 -->|"Task execution"| n1a
  n1a --> n2
  n2 --> n3
  n3 -->|"Yes"| n4
  n3 -->|"No, interactive"| n3a
  n3 -->|"No, --auto"| n3b
  n3a -->|"No plan supplied"| n3b
  n3a -->|"Plan selected"| n4

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Use a plan without a spec when the plan resolves on its own. Default to no worktree and one PR per unit.
Open a PR after the gates unless the repository commits directly.

Enable the quality gate and its auto-fixes. Enable the full-suite gate for eligible units. By default, watch continuous integration (CI) and fix review threads.
Use `--no-watch` to skip the watch or `--no-watch-auto-solve` to watch without applying review fixes.

Resolve the base and ticket without prompting. Warn when the run would open more than four PRs. Explicit choices override defaults.
With `--auto`, stop before dispatch if a required decision has no answer.

After stating defaults, [choose stacked or single-PR delivery](#choose-stacked-or-single-pr-delivery).

### Choose stacked or single-PR delivery

~~~mermaid
flowchart TD
  n5{"5. Step 1.2 · Stacked delivery explicitly requested?"}
  n5a["5a. Use one pull request per unit"]
  n6["6. Step 1.2 · Load stacked delivery rules"]:::skill
  n7{"7. Is the gh-stack extension installed?"}:::hook
  n7a["7a. Offer forced non-stacked delivery"]
  n8{"8. What does resolve-task-order.py return?"}:::hook
  n8a["8a. Offer non-stacked delivery and list tasks with multiple in-scope parents"]
  n8b(["8b. Stop with the plan or invocation diagnostic"])
  n9["9. Ask to accept the PR order, reorder it, or confirm forced fallback"]:::gate
  n9a{"9a. Does resolve-task-order.py --verify accept the proposed order?"}:::hook

  n5 -->|"No"| n5a
  n5 -->|"Yes"| n6
  n6 --> n7
  n7 -->|"No"| n7a
  n7a --> n9
  n7 -->|"Yes"| n8
  n8 -->|"Join, exit 1"| n8a
  n8a --> n9
  n8 -->|"Usage error, exit 2"| n8b
  n8 -->|"Valid order, exit 0"| n9
  n9 -->|"User reorders"| n9a
  n9a -->|"Invalid, report diagnostic and ask again"| n9

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Verify a reordered list against the original in-scope task IDs. Exit 1 reports dependency violations. Exit 2 reports a missing or repeated ID.
On acceptance or fallback, continue to **Validate dependencies and prepare the checkout**.

### Validate dependencies and prepare the checkout

~~~mermaid
flowchart TD
  n10["10. Step 1.3 · Check milestone requirements, both graphs and their projection once"]:::hook
  n11{"11. Did preflight pass?"}
  n11a(["11a. Stop with the checker diagnostic"])
  n12{"12. Worktree requested?"}
  n12a["12a. Load worktree setup"]:::skill
  n12b["12b. Track the worktree setup in the tasklist when it takes time"]:::state
  n12c["12c. Step 1.4 · Create worktree from HEAD, link plan and spec, copy environment files"]:::state
  n13{"13. Pull request labels requested?"}
  n13a["13a. Load pull request label rules"]:::skill
  n13b["13b. Track slow pull request preparation in the tasklist"]:::state
  n13c["13c. Step 1.5 · Resolve each pull request label to task IDs"]:::hook
  n13d["13d. Step 1.5 · Record cross-unit native or merge stack mode in the plan"]:::state
  n14{"14. Local full-suite gate enabled for any unit?"}
  n14a["14a. Load full-suite baseline rules"]:::skill

  n10 --> n11
  n11 -->|"No"| n11a
  n11 -->|"Yes"| n12
  n12 -->|"Yes"| n12a
  n12a --> n12b --> n12c --> n13
  n12 -->|"No"| n13
  n13 -->|"Yes"| n13a
  n13a --> n13b --> n13c --> n13d --> n14
  n13 -->|"No"| n14
  n14 -->|"Yes"| n14a

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Set native mode only for a linear cross-unit stack with the extension. A pull request with multiple parents requires merge mode.

After identifying which units need a baseline, [seed the tasklist and state](#seed-the-tasklist-and-state). Each eligible unit captures its baseline at its own batch base.

### Seed the tasklist and state

~~~mermaid
flowchart TD
  n15["15. Step 2.1 · Seed every task across all units in execution order"]:::state
  n16["16. Step 2.2 · Number applicable batch-end reminders in order"]:::state
  subgraph reminders["Seed each applicable batch-end reminder upfront so it survives compaction"]
    direction TB
    n16a["16a. Add a [Reminder] for pushing and recording the branch"]:::state
    n16b["16b. Add a [Reminder] for the plan ID leak check before the gates"]:::state
    n16c["16c. Add a [Reminder] for the quality gate when enabled"]:::state
    n16d["16d. Add a [Reminder] for the full-suite gate when enabled"]:::state
    n16e["16e. Add a [Reminder] for re-push, opening the pull request, and the review package"]:::state
    n16a --> n16b --> n16c --> n16d --> n16e
  end
  n17["17. Step 2.3 · Write all unit state files and scratchpad notes"]:::state

  n15 --> n16 --> n16a
  n16e --> n17

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Task entries track status. Mark the first active and the rest pending. Create three to five reminders per unit so each step survives compaction and can finish independently.

Then [start the unit and choose a dispatch lane](#start-the-unit-and-choose-a-dispatch-lane).

### Start the unit and choose a dispatch lane

~~~mermaid
flowchart TD
  n18{"18. Step 3.1 · Are outside task prerequisites and PR gates done?"}:::hook
  n18a(["18a. Halt before checkout or dispatch"]):::gate
  n18e{"18e. Verify shared tools. Can any task proceed?"}:::gate
  n18b{"18b. Does this PR need a checkout?"}:::hook
  n18c["18c. Load PR branch rules"]:::skill
  n18d["18d. Resume or create the branch. Check the base for new branches with parents."]:::gate
  n19["19. Step 3.2 · Record batch base commit and recap its commit messages"]:::state
  n19a{"19a. Does this unit need a full-suite baseline?"}
  n19b["19b. Track baseline capture in the tasklist"]:::state
  n19c["19c. Step 1.6 · Run repo-green-runner baseline (agent-pinned · background · serial)"]:::dispatch
  n20["20. Step 3.3 · Match exact task IDs, stopping on any ambiguous heading"]
  n21{"21. Step 5.4 · Is this unit stacked?"}
  n21a{"21a. Is the next eligible task in stored PR order first in the stack?"}
  n21b["21b. Create or adopt the branch from the preceding task and record it"]:::state
  n22{"22. How many tasks are eligible for a worktree wave?"}:::hook
  n23["23. Step 3.4 · Mark task active, give breadcrumb, and claim eligible tracker issue"]:::state

  n18 -->|"No or check failed"| n18a
  n18 -->|"Yes"| n18e
  n18e -->|"All tasks need a failed tool"| n18a
  n18e -->|"Hold only tasks needing a failed tool. Continue independent work"| n18b
  n18b -->|"Yes"| n18c --> n18d --> n19
  n18b -->|"No, or task-ID run. Stay on the current branch"| n19
  n19 --> n19a
  n19a -->|"Yes"| n19b --> n19c --> n20
  n19a -->|"No"| n20
  n20 --> n21
  n21 -->|"Yes"| n21a
  n21a -->|"Later task"| n21b
  n21b --> n23
  n21a -->|"First task"| n23
  n21 -->|"No"| n22
  n22 -->|"One"| n23

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Run [the readiness check](../scripts/check-pr-dependencies-ready.py) with `--tasks` on a fresh public plan copy for every unit, including resumes. Require `[Done]` for outside dependencies such as clarifications and for linked PR gates.

Verify shared tools before dispatching dependent work, including repairs. Run [fast checks](../../test-standards/SKILL.md) after relevant changes and before expensive runs.

Ask once for a PR-label checkout in an interactive run. With `--auto`, follow the checkout script. Only new branches with parents need ancestry and stray-commit checks. Halt on failure.

Capture a baseline before the unit's first dispatch. Save the suite inventory, log path, and failure signatures. A timed-out or failed capture leaves those fields empty.

A next-task verdict returns to the stacked decision. For multiple eligible tasks, follow **Run a parallel wave**. For one active task, follow **Dispatch and evaluate its report**.
If no task qualifies, use the state script's verdict, including `wait` if a sibling is still running.

### Run a parallel wave

[Swarm](../../swarm/SKILL.md) coordinates eligible tasks with disjoint paths. Each task gets a worktree with its own checkout and staging area.

~~~mermaid
flowchart TD
  n22a["22a. Step 4.0 · Run the planned-test extractor for every eligible task and group by lane"]:::hook
  n22b["22b. Load git-worktrees for each nonempty lane"]:::skill
  n22c{"22c. Still at least two disjoint tasks after filtering and limiting the wave?"}
  n22d["22d. Use /swarm across worktrees (Sonnet TDD owner or agent-pinned direct-coder · background · ∥)"]:::dispatch
  n22e["22e. Preserve RED evidence and check each report, including the final harness verdict, before merging"]
  n22f["22f. Merge accepted branches in task order and collect cleanup outcomes"]:::state

  n22a -->|"Every section valid"| n22b
  n22b --> n22c
  n22c -->|"Yes"| n22d
  n22d --> n22e --> n22f

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Pass the lane's task IDs, file lists, the unit branch's current HEAD and the plan slug. Mark tasks in progress in the unit state before dispatch.
Activate a single task directly. Stop on a malformed plan. For failed reports, follow **Record failures and advance**.
On a merge conflict, retain the worktrees and follow **Halt or close the invocation**.

Report the branch and path for each worktree kept because it contains `proofs/` or cleanup failed. Include the Git error for failed cleanup.

### Dispatch and evaluate its report

Use [dispatch-and-verify-agent](../../dispatch-and-verify-agent/SKILL.md) for each launch and result. Have [swarm](../../swarm/SKILL.md) confirm stops before retrying timed-out work.

~~~mermaid
flowchart TD
  n24{"24. Step 4.0 · Does planned-test extraction succeed, and does it return tests?"}:::hook
  n24a(["24a. Stop on a malformed task section"])
  n24b["24b. Load metrics checks and use dispatch-and-verify-agent before every launch"]:::skill
  n24c["24c. Load direct-coder dispatch rules"]:::skill
  n24d["24d. Step 4 · Dispatch direct-coder (agent-pinned · background · serial)"]:::dispatch
  n24d1["24d1. Apply subagent-model-guard and git-guard"]:::hook
  n24d2["24d2. After 30 minutes, request stop and confirm all descendants stopped"]:::hook
  n24e["24e. Step 4.1 · Give the task coordinator all planned cases"]
  n24g["24g. Run writer, independent RED verifier and GREEN coder (agent-pinned · background · serial)"]:::dispatch
  n25c["25c. After 30 minutes, request stop and confirm all descendants stopped"]:::hook
  n25d["25d. Step 4.4 · Save masked RED evidence or note missing proof"]:::state
  n26{"26. Step 4.4 · Done, blocked, partial, or Needs-TDD?"}

  n24 -->|"Extractor failure"| n24a
  n24 -->|"Valid section"| n24b
  n24b -->|"Empty stdout"| n24c
  n24c --> n24d
  n24d -.->|"Guards"| n24d1
  n24d -->|"30-minute timeout"| n24d2
  n24d -->|"Report"| n26
  n24b -->|"Planned tests"| n24e
  n24e --> n24g
  n24g -.->|"Guards"| n24d1
  n24g -->|"30-minute timeout"| n25c
  n24g -->|"Report"| n25d
  n25d --> n26
  n26 -->|"Needs-TDD on same task"| n24e
  n26 -->|"Done"| verify(["26a. Check the completed report"])

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Check the completed report

~~~mermaid
flowchart TD
  n27["27. Step 5.1 · Verify results via dispatch-and-verify-agent and commits with git cat-file"]:::hook
  n28{"28. At least one reported commit, and all resolve?"}
  n28r{"28r. Does the completed task change the harness?"}
  n28s["28s. Pin assignment and head, save pending via implement-loop-state.py --save-review"]:::state
  n28t["28t. Use /dispatch-and-verify-agent to coordinate harness review and obtain independent rulings"]:::skill
  n28u{"28u. Save evidence and replay. Current verified PASS and no holds?"}:::hook
  n28v(["28v. Route saved review to loop verdict"])
  n28w(["28w. Accept report"])
  n28x(["28x. Record ordinary failure"])

  n27 --> n28
  n28 -->|"No"| n28x
  n28 -->|"Yes"| n28r
  n28r -->|"No"| n28w
  n28r -->|"Yes"| n28s --> n28t --> n28u
  n28u -->|"Yes"| n28w
  n28u -->|"No"| n28v

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Before the first dispatch that needs metrics, load the metrics-check rules and relay the agent's tool requests.

Send every planned case for a task through one cycle. Record the attempt, evidence for each case and any prior commits. Use new log paths for each run.

Keep one active label per task. For a rejected RED saved in the open attempt, retain its proof and history. On authorized retry, use a clean label and replace only the verifier and coder bound to the old label.

The root checks commits and harness approval. On resume, reconcile IDs, checkout, pinned SHAs, logs and approvals before continuing. Hold uncertain work.

A timeout, blocked or partial report, or failed commit check goes to **Record failures and advance**. An accepted report enters at the advancement step.

Task agents commit their work. `tdd-red-verifier` reviews assertions and matches each intended failure before committing tests or approving a temporary check. `tdd-green-coder` writes and commits only GREEN.

Commit refactors separately. Wait until the gates for batch-wide reviews.

### Record failures and advance

~~~mermaid
flowchart TD
  n28a["28a. Load failure and halt rules"]:::skill
  n28b["28b. Step 5.2 · Record ordinary attempt or reuse saved review round"]:::state
  n28c{"28c. Step 5.2 · What does the state script decide?"}:::hook
  n28d["28d. Step 5.3 · Mark task blocked, complete tasklist entry, and chain-abort dependents"]:::state
  n28e{"28e. Step 5.3 · Any independent task runnable?"}
  n29["29. Step 5.4 · Count pass once, mark finished task done and file Scouts"]:::state
  n30{"30. Step 5.4 · What does the state script decide after advancement?"}:::hook

  n28a --> n28b --> n28c
  n28c -->|"Pending or challenge"| n28f(["28f. Resume or complete reassessments, then replay"])
  n28c -->|"Retry ordinary work or only confirmed, authorized repair IDs on fail with can_review"| n28g(["28g. Confirm stops before overlapping retries, then repeat assignment checks with feedback"])
  n28c -->|"Recovery"| n28h{"28h. Latest handoff open for each recovery ID?"}:::state
  n28h -->|"No, require evidence and authority, save and verify open, then replay"| n28c
  n28h -->|"Yes, maintain holds"| n28e
  n28c -->|"Stuck"| n28d --> n28e
  n28c -->|"Halt-budget"| n28i(["28i. Halt at the ordinary batch limit"]):::gate
  n28c -->|"Reconcile task"| n29a{"29a. Complete evidence, current approvals and no holds?"}
  n29a -->|"Yes"| n29
  n29a -->|"No"| n29b(["29b. Resume the first unverified step or hold the task"])
  n29 --> n30
  n30 -->|"Wait for sibling report"| n30

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Load marker rules before edits and `debug-standards` for repeated retries. Require review clearance for dependents. Follow **Halt or close the invocation** on halt. Only `gates` starts **Push and record the branches**.

### Push and record the branches

~~~mermaid
flowchart TD
  n31["31. Load batch-end review rules when the unit enters gates"]:::skill
  n31a{"31a. Step 8.1 · Does get-push-route.py return by-hand?"}:::hook
  n32["32. Step 8.1 · Read branch, push explicit refspecs in order, record remote commit"]:::gate
  n33{"33. Did the push succeed?"}
  n33a["33a. Step 8.1 · Check for plan ID leaks, fix and re-push until clean"]:::hook
  n34{"34. Pull request label run?"}
  n34a["34a. Load pull request branch record rules"]:::skill
  n35["35. Step 8.1 · Record unit's final branch and mark pull request [Done]"]:::state
  n36{"36. Stacked task delivery?"}
  n36a["36a. Record each branch beside its task's [Done] marker"]:::state

  n31 --> n31a
  n31a -->|"By hand, skip push"| n33a
  n31a -->|"Remote"| n32
  n32 --> n33
  n33 -->|"Yes"| n33a
  n33a --> n34
  n34 -->|"Yes"| n34a
  n34a --> n35 --> n36
  n34 -->|"No"| n36
  n36 -->|"Yes"| n36a

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

If a remote push fails, follow **Halt or close the invocation**. The by-hand route runs the leak check but skips its re-push.
Both delivery modes continue to **Run review and full-suite gates**. Wait until after the gates to open pull requests.

### Run review and full-suite gates

~~~mermaid
flowchart TD
  n40{"40. Quality gate enabled?"}
  n40a["40a. Report that hard metrics were skipped by request"]
  n41["41. Step 8.2 · Rate the branch with /rate-change-risk and pass the file to /quality-gate"]:::skill
  n41a["41a. Preserve reviewed SHA, review.json, authorization, evidence, verdict paths and publication result"]:::state
  n41b{"41b. Clear or held with complete failed command for enabled classification?"}
  n41b1["41b1. Report the hold and local commits, then halt"]
  n42{"42. Local full-suite gate enabled for this PR?"}
  n42a{"42a. Does the baseline have all three required fields?"}:::hook
  n42b["42b. Report missing baseline fields and halt"]
  n42c["42c. Coordinator runs missing full commands through check-once and shares original receipts and logs"]
  n43["43. Step 8.3 · Have repo-green-runner classify the suite against baseline"]:::dispatch
  n43a{"43a. What verdict did repo-green-runner return?"}
  n43b{"43b. Only inherited failures and explicit quality-gate clearance for this authorized draft?"}
  n43c["43c. Check the run budget and report surviving failures"]:::hook

  n40 -->|"No"| n40a
  n40a --> n42
  n40 -->|"Yes"| n41
  n41 --> n41a --> n41b
  n41b -->|"Clear or classify under hold"| n42
  n41b -->|"Any other or missing result"| n41b1
  n42 -->|"No"| finalize["Continue to Finalize"]
  n42 -->|"Yes"| n42a
  n42a -->|"Yes"| n42c --> n43
  n42a -->|"No"| n42b
  n43 --> n43a
  n43a -->|"GREEN"| finalize
  n43a -->|"GREEN-WITH-EXCEPTIONS"| n43b
  n43b -->|"Yes, retain failed receipts and disclose failures"| finalize
  n43b -->|"No"| n43c
  n43a -->|"HALT, timeout or unknown result"| n43c

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Follow [per-PR gates](../references/batch-end-review.md#gate-each-pr) bottom-up. Pass spec or `none`, plan, scoped task IDs, verified base SHA and risk tier to `/quality-gate`. Use `--report-only` when auto-fix is off. Count reviews separately. Keep unapplied findings in verdicts.

Pass baseline failures, inventory and log path. The runner compares failures with baseline even with complete receipts. Dispatch it serially in the background with its pinned model. Count the lint, test and repair run against the budget.

After repairs or independent classification resume held validation. At Finalize, check approvals and enabled gates for each checkout before setting the phase to `tails`, even if both gates were disabled. Recheck draft scope before every write.

For a publication hold, missing baseline, unknown verdict, remaining batch failures or timeout, follow **Halt or close the invocation**.

### Split refactors, re-push, and write proof

~~~mermaid
flowchart TD
  n43d{"43d. Any harness edits since the last PASS?"}
  n43e["43e. Recheck affected changes through step 5.1"]:::dispatch
  n43f(["43f. Halt delivery and preserve budgets and history"]):::gate
  n43g{"43g. Do approvals and all enabled gates clear current HEAD?"}
  n43h["43h. Set phase to tails"]:::state
  n44["44. Step 8.4 · Split forced refactors when a pull request is wanted"]:::hook
  n44a(["44a. Pause publication for manual milestone numbering or a failed check"]):::gate
  n44b["44b. Revalidate plan and diagrams, then gate and approve both new heads bottom-up"]:::hook
  n45{"45. Manual route or authorized remote targets?"}
  n45a["45a. Verify parents and reconcile surviving heads bottom-up, skipping remote matches"]:::gate
  n45b{"45b. All remote tips verified?"}
  n45c{"45c. Pull request requested on the remote route?"}
  n45d["45d. Check final tier with /rate-change-risk and reconcile after-deploy checks"]:::skill
  n46["46. Write the delivery report at final HEAD"]:::state
  n47["47. Check links and re-capture stale proof"]
  n48["48. After cleanup, reconcile changed PR proof and recheck the report"]:::state

  n43d -->|"No"| n43g
  n43d -->|"Yes"| n43e
  n43e -->|"PASS"| n43g
  n43e -->|"Failed or missing"| n43f
  n43g -->|"No"| n43f
  n43g -->|"Yes"| n43h --> n44
  n44 -->|"Milestone needs a split"| n44a
  n44 -->|"Moved commits"| n44b
  n44b -->|"Failed"| n44a
  n44b -->|"Passed"| n45
  n44 -->|"Kept, conflict or skipped"| n45
  n45 -->|"Unrepresentable split or uncertain authority"| n44a
  n45 -->|"Authorized remote"| n45a
  n45a --> n45b
  n45b -->|"Yes"| n45c
  n45b -->|"No"| n44a
  n45 -->|"Manual"| n45c
  n45c -->|"Yes"| n45d --> n46
  n45c -->|"No"| n46
  n46 --> n47 --> n48

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

A required milestone split stops before moving commits. Allocate a unique PR number in the index before splitting manually.

Use the saved gated parent SHA for a stacked split and a freshly verified base SHA for an external parent. Save the replacement order once. Update both diagrams and validate the changed plan. Gate new heads bottom-up and retain matching evidence.

Follow [target reconciliation](../references/forced-refactor-split.md#reconcile-final-targets). Hold before any Finalize send if supervision cannot authorize both layers independently. For an authorized split of B above A, check A, Ba and Bb in order, including gate fixes on A.

Before resuming this phase, confirm a clear publication result when quality-gate ran. A held or missing result goes to **Halt or close the invocation** before any branch mutation or pull request.

A kept outcome leaves commits on the feature branch. A conflict leaves them in place and adds its finding to the package.
If the run skips PR creation, report the skipped split in the package.

Defer GitHub access failures under [pending publication](../references/failure-and-halt.md#pending-publication). Other push failures go to **Halt or close the invocation**. Otherwise continue to **Open pull requests and print the package**.

### Open pull requests and print the package

~~~mermaid
flowchart TD
  n37{"37. Pull request requested on the remote route?"}
  n37a["37a. Load PR rules. Before repeating a dispatch, run reconcile-publication.py for that PR"]:::skill
  n37b{"37b. Is the unit stacked?"}
  n37b1["37b1. Request drafts bottom-up. Record intent, publish and verify each gated base and head"]:::dispatch
  n37b2a["37b2a. Register the verified PR chain from the final gated branch"]:::hook
  n37b3["37b3. Ask pr-creator for a draft. Coordinator records intent, publishes and verifies the unit PR"]:::dispatch
  n38{"38. Native cross-unit stack at its final pull request?"}:::skill
  n39["39. Link cross-unit stack, falling back to merge mode if linking fails"]:::hook
  n50a["50a. Verify the authored description has the guide for final HEAD"]:::skill
  n51["51. Step 8.4 · Print review package and complete remaining reminders"]:::state
  n51a["51a. Set watching and call /watch-pr with opened PRs and watch policy"]:::skill
  n52["52. Mark presented and remove unit state and final expected marker"]:::state
  n53{"53. Pull request labels remaining?"}

  n37 -->|"Yes"| n37a
  n37 -->|"No"| n51
  n37a --> n37b
  n37b -->|"Yes"| n37b1
  n37b1 -->|"Every PR opened"| n37b2a
  n37b2a --> n38
  n37b -->|"No"| n37b3
  n37b3 -->|"Opened"| n38
  n38 -->|"Yes"| n39
  n39 --> n50a
  n38 -->|"No"| n50a
  n50a --> n51
  n51 -->|"Final unit, watch enabled, PRs to watch"| n51a
  n51a --> n52
  n51 -->|"No watch for this unit"| n52
  n52 --> n53

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Open each PR after both gates. Write the description once using the final diff and evidence. Use the [final target order](../references/stacked-by-task-batch-end.md) for drafts, publication, records and registration, including both replacement branches after a split.

After each successful create, record its PR number under Artifacts in `notes.md` for the run's final watch.

A failed pull request dispatch goes to **Halt or close the invocation**. Report a failed within-unit link in the package. Start each remaining PR unit at the [readiness check](#start-the-unit-and-choose-a-dispatch-lane).

Verify the guide in the authored description at the final commit. Set the watch phase before polling.
Pass recorded PR numbers and the watch auto-solve setting to `/watch-pr`, then report its CI outcomes.

### Halt or close the invocation

~~~mermaid
flowchart TD
  n54["54. Read the failure and halt reference"]
  n55["55. Step 5.5 · Record blockers, preserve worktrees, and leave reminders pending"]:::gate
  n55a["55a. Call /watch-pr with already-opened eligible PRs and watch policy"]:::skill
  n56(["56. Invocation ends"])
  n56a["56a. Check whether Stop can continue verified work once"]:::hook

  n54 --> n55
  n55 -->|"Eligible watch"| n55a
  n55a --> n56
  n55 -->|"No watch"| n56
  n56 -.->|"Check active work and permission"| n56a

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Write notes with each blocker and what would clear it. Mark units halted, keeping the watched unit's phase `watching` until its CI outcome prints.

### Resume after deployment

~~~mermaid
flowchart TD
  n57(["57. User reports merged or deployed, or watch-pr hands off a verified deploy"]):::start
  n58["58. Resolve exact delivery, ask if ambiguous, and read pending Verification rows"]
  n59{"59. Merge CI and expected deployment green?"}
  n60["60. Run ready AI-owned checks and record proof"]:::state
  n59a["59a. Report failed or unfinished runs and keep checks open"]:::state
  n61(["61. Report outcomes and wait for the user's decision"])

  n57 --> n58
  n58 -->|"Pending checks"| n59
  n59 -->|"Yes"| n60
  n60 --> n61
  n59 -->|"No"| n59a
  n59a --> n61

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

End if no verification rows are pending. Reuse `watch-pr` runs when verified and ask for external deployment status only when missing.

Keep human-owned and remote-write prerequisites pending. When CI, deployment, or proof fails, recommend a hotfix or revert and wait for the user's decision.

## Pseudo-code

Function names represent orchestrator actions. This pseudo-code is for reading.

~~~python
def implement(invocation):
    # 1 · Task IDs, PR labels, or natural language when a plan exists.
    if leftover_watch_is_interrupted():
        return report_unreviewed_fixes_and_mark_presented()              # 1b ·
    load("proof-standards")                                          # 1a ·

    candidates = find_top_level_plans_and_specs()                        # 2 · Step 1.1
    if not candidates.resolve_uniquely():                                # 3 ·
        if invocation.auto:
            return stop_plan_pick_or_path_required()                     # 3b ·
        candidates = ask_plan_pick_or_path(candidates)                   # 3a ·
        if not candidates.plan:
            return stop_and_name_to_plan()
    plan, spec = candidates.resolve_with_optional_matching_spec()

    # 4 · Step 1.2 · State one assumptions block and persist the options below.
    # Default to no worktree, no task stack, quality gate and auto-fix on,
    # a local full suite only when eligible, and a PR after the gates unless
    # the repo commits directly. Resolve the base and ticket, default both watch choices
    # to yes, and warn when more than four PRs would open. Honor explicit choices.
    options = state_defaults_and_overrides(invocation, plan)
    if not options.stacked:                                              # 5 · Step 1.2
        stack = one_pull_request_per_unit()                               # 5a ·
    else:
        load("stacked-by-task")                                          # 6 · Step 1.2
        if not gh_stack_available():                                    # 7 ·
            stack = force_non_stacked("gh-stack unavailable")             # 7a ·
        else:
            match resolve_task_order(plan, options.task_ids):             # 8 ·
                case JoinError(tasks):
                    stack = force_non_stacked_and_show_parents(tasks)    # 8a ·
                case UsageError(diagnostic):
                    return stop(diagnostic)                              # 8b ·
                case ValidOrder(order):
                    stack = task_stack(order)
        while True:
            selection = confirm_order_reorder_or_fallback(stack)          # 9 ·
            if not selection.reordered:
                break
            result = verify_task_order(plan, options.task_ids, selection.order)  # 9a ·
            if result.ok:
                stack.order = selection.order
                break
            show_diagnostic_and_ask_again(result)

    checks = validate_milestone_requirements_graphs_and_projection(plan)   # 10 · Step 1.3
    if checks.failed:                                                    # 11 ·
        return stop(checks.stderr)                                       # 11a ·
    if options.worktree:                                                 # 12 ·
        load("worktree-setup")                                            # 12a ·
        with track_if_slow("Create requested worktree"):                  # 12b ·
            enter_from_head_link_docs_and_copy_env(plan, spec)            # 12c · Step 1.4

    if invocation.pr_labels:                                             # 13 ·
        load("pr-awareness")                                              # 13a ·
        with track_if_slow("Prepare requested PR labels"):                 # 13b ·
            units = resolve_every_pr_label(invocation.pr_labels)           # 13c · Step 1.5
        persist_native_or_merge_mode(plan, units)                         # 13d · Step 1.5
    else:
        units = [unit_for_task_ids(invocation.task_ids)]
    if options.any_unit_wants_full_suite:                                 # 14 ·
        load("full-suite-baseline")                                       # 14a ·

    for unit in units:
        seed_all_unit_task_entries(unit)                                  # 15 · Step 2.1
        # 16 · Step 2.2 · Number the reminders actually seeded for this unit.
        with number_and_prefix_reminders(unit):
            remind("Push and record branch")                              # 16a ·
            remind("Check plan ID leaks")                                 # 16b ·
            if options.quality_gate:
                remind("Run quality gate")                                # 16c ·
            if unit.full_suite:
                remind("Run full-suite gate")                             # 16d ·
            remind("Re-push, open PR, and package")                       # 16e ·
    # 17 · Step 2.3 · Create JSON for every unit plus scratchpad notes.
    # Keep earlier rounds, holds, evidence and charges on restart.
    persist_all_run_state(units, options, stack)

    for unit in units:                                                   # 53 ·
        try:
            run_unit(unit)
        except HaltRequired as blocker:
            halt(blocker, units)
            break
    # 56 · Invocation ends.
    # 56a · Check whether Stop can continue verified work once.
    return


def run_unit(unit):
    if not tasks_ready(public_document_copy(unit.plan), unit.task_ids):   # 18 · Step 3.1
        raise HaltRequired(unit)                                         # 18a ·
    failures = verify_shared_tools(unit)                                 # 18e ·
    hold_only_tasks_requiring_failed_tools(unit, failures)
    if not unit.has_independent_or_ready_work():
        raise HaltRequired(unit)
    if unit.is_pr and should_checkout_for_label(unit):                    # 18b ·
        load("pr-branch-creation")                                       # 18c ·
        resume_or_create_and_check_new_branch_base_or_halt(unit)           # 18d ·
    state.batch_base_sha = record_head_and_recap_commit_messages()        # 19 · Step 3.2
    if unit.full_suite:                                                   # 19a ·
        with track_baseline_capture():                                   # 19b ·
            state.baseline = capture_runner_baseline(timeout_minutes=30)  # 19c · Step 1.6
    exact_match_task_ids_or_stop(unit)                             # 20 · Step 3.3
    verdict = next_task_verdict()

    while True:
        match verdict.kind:
            case "next-task":
                if state.stack.wanted:                                   # 21 · Step 5.4
                    task = require_next_eligible_task_in_stack()          # 21a ·
                    if not task.first_in_stack:
                        adopt_or_create_task_branch_from_previous(task)   # 21b ·
                    run_task(task)
                else:
                    wave = eligible_set(state)                            # 22 ·
                    if len(wave) > 1:
                        run_parallel_wave(wave)
                    elif len(wave) == 1:
                        run_task(wave.first)
            case "reconcile-task":                                         # 29a
                reconcile_evidence_approvals_and_stops_or_hold(verdict.task)
                finish_or_resume_first_unverified_step(verdict.task)       # 29b
            case "wait":
                wait_for_live_sibling_or_resume_held_review()
            case "gates":
                require_current_approvals_then_enter_gates()
                break
            case "halted" | "halt-budget":
                raise HaltRequired(verdict)
        verdict = implement_loop_state(state)                             # 30 · Step 5.4

    publish_and_gate(unit)


def run_parallel_wave(wave):
    lanes = extract_planned_tests_for_each_task_or_stop(wave)              # 22a · Step 4.0
    for lane, tasks in lanes.nonempty():
        load("git-worktrees")                                        # 22b ·
        subset = filter_disjoint_and_cap_wave(tasks)                        # 22c ·
        if len(subset) < 2:
            for task in subset:
                run_task(task)
            continue
        # 22d · Use wave-time HEAD and unit state as the dispatch ledger.
        grants = reserve_owner_and_descendant_slots(subset, session_limit=16)
        reports = swarm.run_owners_in_worktrees(lane, subset, grants, base=head(), state=state)
        for report in reports:                                            # 22e ·
            preserve_masked_red_if_needed(report)
            accept_or_retry(report, check=check_report, retry=review_or_ordinary_verdict)
        cleanup = merge_in_task_order_or_keep_worktrees_and_halt(subset)   # 22f ·
        report_retained_evidence_worktrees_and_cleanup_errors(cleanup)


def check_report(report):
    if report.status != "done" or not dispatcher.verify(report):           # 26
        return failure_from(report)
    if not report.commits or not cat_file_for_each_reported_commit(report): # 27, 28
        return failure("no-commits")
    if report.task.changes_personal_harness:         # 28r
        load("failure-and-halt")
        bind_assignment_and_head_and_save_pending_if_needed(report)         # 28s
        reuse_current_pass_or_coordinate_fresh_review(report)       # 28t
        decision = save_evidence_and_replay(report)                         # 28u
        if not current_pass_without_holds(decision):
            return saved_review(decision)                                   # 28v
    return accepted()                                                       # 28w

def run_task(task, activate=True):
    if activate:
        # 23 · Step 3.4 · Claim an issue only when the tracker passes the access
        # gate and the PR has an unclaimed issue. A tracker failure never halts the run.
        mark_active_with_breadcrumb_and_claim_eligible_issue(task)

    while True:
        lane = extract_planned_tests(task)                                 # 24 · Step 4.0
        if lane.invalid:
            return stop(lane.diagnostic)                                   # 24a ·
        require_dispatch_and_verify_agent_for_each_launch(task)
        load_metrics_check_if_needed_and_relay_tool_requests(task)          # 24b ·
        if lane.direct:
            load("direct-coder-dispatch")                                  # 24c ·
            # 24d1 · The model and Git guards apply.
            report = dispatch_direct_coder(task, timeout_minutes=30)        # 24d · Step 4
            if report.timed_out:
                swarm.stop_and_confirm_release(report.subtree)              # 24d2 ·
        if lane.tdd or report.status == "Needs-TDD":
            # 24d1 · The model and Git guards apply.
            team = resume_or_start_task_team(task, state, serial_root_fallback=True)
            cases = all_planned_cases_or_authorized_repairs(task)           # 24e · Step 4.1
            step = reconcile_or_hold(team, team.run_label, cases, task.attempt)
            if step.retry_authorized and step.persisted_rejected_red:
                preserve_rejection_and_history(task, step)
                team.replace_bound_verifier_and_coder_on_clean_label(task)
                step = return_to_same_writer_for_correction(step, team.run_label)
            report = team.resume_writer_red_green(step, timeout_minutes=30) # 24g · Step 4
            if report.status == "done":
                verify_pinned_commits_and_each_case_or_hold(report)
            if report.timed_out:
                swarm.stop_and_confirm_release(report.subtree)              # 25c ·
            else:
                preserve_red_or_record_missing_proof(report)                 # 25d · Step 4.4

        while True:
            result = check_report(report)                                    # 26a
            if result.accepted:
                return check_stops_count_pass_once_and_advance(task, report) # 29 · Step 5.4
            load("failure-and-halt")                                         # 28a
            if not result.saved_review:
                record_ordinary_attempt_and_signature(task, result)          # 28x, 28b
            match implement_loop_state_for_report(state, task):              # 28c
                case "pending" | "challenge":
                    resume_or_finish_reassessments_and_replay_or_hold(task)  # 28f
                    continue
                case "recovery":
                    if latest_handoff_open_per_recovery_id(task):            # 28h
                        return select_independent_work()
                    require_handoff_evidence_and_authority_or_hold(task)
                    save_and_verify_missing_or_pending_handoffs_as_open(task)
                    report = reload_same_review_report(task)
                    continue
                case "retry":
                    hold_overlapping_retries_until_stops_confirmed(task)
                    load("debug-standards")
                    if result.saved_review:
                        require_fail_and_can_review(result)
                        task.feedback = confirmed_authorized_repairs_excluding_rejections_or_hold(result)
                    else:
                        task.feedback = require_permitted_feedback(result)   # 28g
                    break
                case "stuck":
                    mark_blocked_and_chain_abort_dependents(task)            # 28d
                    if next_runnable_task():                                 # 28e
                        return
                    raise HaltRequired(task)
                case "halt-budget":
                    raise HaltRequired(task)                                 # 28i


def publish_and_gate(unit):
    load("batch-end-review")                                                 # 31 ·
    route = get_push_route()                                                 # 31a · Step 8.1
    if route != "by-hand":
        pushed = push_explicit_refs_in_stack_order_and_record_sha(unit)       # 32 · Step 8.1
        if not pushed:                                                       # 33 ·
            raise HaltRequired(unit)
    while plan_id_leaks_remain(state.batch_base_sha):                          # 33a · Step 8.1
        commit_leak_fixes_and_repush_if_remote(route)

    if unit.is_pr:                                                            # 34 ·
        load("batch-end-pr-branch-record")                                     # 34a ·
        record_unit_branch_and_mark_pr_done(unit)                              # 35 · Step 8.1
    if state.stack.wanted:                                                    # 36 ·
        record_each_task_branch(unit)                                    # 36a ·

    targets = restore_saved_targets_or_use_task_stack_or_single_branch(unit)
    for target in targets:
        if not saved_checks_and_approvals_match_live_scope(target):
            gate_target(unit, target)
    mark_phase_tails()                                                            # 43h
    finalize(unit, route, targets)


def gate_target(unit, target):
    restack_if_parent_moved_and_checkout(target)
    scope = pin_checkout_base_head_and_task_ids(target)
    restore_matching_run_or_start_new_scope_preserving_decisions(scope)
    baseline = require_or_refresh_baseline_for_base(scope) if unit.full_suite else None
    validation = collect_current_evidence(scope)
    if options.quality_gate:                                                    # 40 ·
        risk_tier = rate_branch_and_save_file(target)                             # 41 · Step 8.2
        gate = resume_or_call_quality_gate(plan_for_scope(scope), scope.task_ids or OMIT,
                                           spec=spec or "none", base=scope.base_sha,
                                           risk_tier=risk_tier, auto=True,
                                           report_only=not options.auto_fix)
        retain_gate_record_authority_evidence_and_publication(gate)               # 41a ·
        validation = gate.final_validation
        classify_while_held = unit.full_suite and complete_failed_full_command(validation)
        if gate.publication != "clear" and not classify_while_held:              # 41b ·
            raise HaltRequired(report_hold_and_local_commits(gate))             # 41b1 ·
    else:
        note_hard_metrics_skipped_by_request()                                   # 40a ·
    if unit.full_suite:                                                         # 42 ·
        if not all_baseline_fields_present(baseline):                           # 42a ·
            raise HaltRequired(report_missing_baseline_fields())                # 42b ·
        evidence = coordinator_check_once_for_missing_full_commands(head(), validation)  # 42c ·
        outcome = resume_or_dispatch_repo_green_runner(                         # 43 · Step 8.3
            baseline, directory_inputs_receipts_and_logs(evidence),
            classify_against_baseline=True, timeout_minutes=30)
        match outcome.verdict:                                                  # 43a ·
            case "GREEN":
                pass
            case "GREEN-WITH-EXCEPTIONS":
                require_classified_inherited_failures_and_quality_gate(outcome)  # 43b ·
                preserve_failures_for_draft_and_report(outcome)
            case _:
                check_budget_and_report_surviving_failures(outcome)             # 43c ·
                raise HaltRequired(target)
        if options.quality_gate and (gate.publication != "clear" or outcome.fixed or outcome.scouts):
            gate = resume_saved_final_validation_with_current_proof(gate, outcome)
            retain_gate_record_authority_evidence_and_publication(gate)
            require_current_clearance_for_requested_operation(gate, target)

    # On resume, confirm the recorded publication result again before Finalize.
    for change in target.harness_changes_since_review():                           # 43d
        if not recheck_full_task_with_history(change).accepted:                    # 43e
            raise HaltRequired(unit)                                               # 43f
    save_branch_results_and_final_head(scope, head())
    if not approvals_and_enabled_gates_cover(target, scope.base_sha, head()):      # 43g
        raise HaltRequired(hold_delivery_preserving_budgets_and_history(unit))     # 43f


def finalize(unit, route, targets):
    split = skip_split_for_no_pr()
    wants_pr = options.pr and route != "by-hand"
    if wants_pr:                                                                # 44 · Step 8.4
        if saved_split_exists(unit):
            split = restore_split(unit)
        else:
            source = targets[-1]
            base = verified_gated_parent_sha_or_fresh_external_base_or_halt(source)
            split = split_forced_refactors_once(source.head_branch, base=base)
        if split.requires_manual_milestone_number:
            raise HaltRequired(unit)                                            # 44a ·
        if split.moved:
            targets = save_or_restore_split_order_once(targets, split)
        if split.plan_changed or split.moved:
            update_both_diagrams_and_revalidate_or_halt(unit)                   # 44b ·
        if split.moved:
            for target in targets:
                if not saved_checks_and_approvals_match_live_scope(target):
                    gate_target(unit, target)
    if route != "by-hand":                                                      # 45 ·
        if wants_pr and not existing_scopes_cover_each_target_distinctly(targets):
            return hold_entire_chain_before_sending(targets)
        for target in targets:                                                    # 45a ·
            verify_local_head_and_remote_parent_or_hold(target)
            skip_match_or_push_missing_or_fast_forward_with_explicit_ref(target)
            if not confirmed_remote_sha_matches(target):                          # 45b ·
                return defer_chain_on_access_failure_or_halt(targets, target)
        if split.moved:
            update_task_and_unit_branch_records_from_gated_targets(unit, targets)
    if wants_pr:                                                                  # 45c ·
        tiers = rate_each_final_head_and_reconcile_after_deploy_checks(targets)    # 45d ·
    report = write_delivery_report_at_head(unit)                                  # 46 ·
    check_links_and_recapture_stale_proof(report)                                  # 47 ·
    cleanup_and_mark_dead_proof_links(report)                                      # 48 ·
    if wants_pr and proof_changed_since_reconciliation(report):
        reconcile_after_deploy_rows_and_recheck(report)

    prs = []
    if wants_pr:                                                                  # 37 ·
        load("batch-end-pr")                                                      # 37a ·
        if state.stack.wanted:                                                     # 37b ·
            for target in targets:                                                 # 37b1 ·
                restore_and_verify_gate_scope_and_parent_or_halt(target)
                pr = reconcile_then_publish_or_halt(target.base_branch, target.head_branch, target.evidence)
                verify_and_record_pr_against_target_or_halt(pr, target)
                prs.append(pr)
            require_exact_ordered_base_head_pairs(prs, targets)
            link_unit_stack_or_note_failure(prs, checkout=targets[-1].head_branch)  # 37b2a ·
        else:
            # One PR per split branch when the split moved commits.
            prs = reconcile_then_publish_or_record_each_verified_target(targets)   # 37b3 ·
            if not all(pr.opened for pr in prs):
                raise HaltRequired(unit)
        if is_last_label_in_native_mode(unit):                                      # 38 ·
            link_cross_unit_stack_or_write_merge_mode(prs)                          # 39 ·
    if prs:
        call_code_review_guide_in_main(prs, tiers)                                    # 50a ·
    print_package_and_complete_reminders(unit)                                     # 51 · Step 8.4
    if unit.is_last and options.watch and opened_prs_for_run():
        state.phase = "watching"                                                   # 51a ·
        report_ci_outcomes(call_watch_pr(opened_prs_for_run(), options.watch_auto_solve))
    present_and_remove_finalized_unit_state(unit)                                  # 52 ·


def halt(blocker, units):
    read_reference("failure-and-halt")                                             # 54 ·
    record_blockers_keep_worktrees_and_report_halt(blocker, units)                  # 55 · Step 5.5
    if options.watch and opened_prs_for_run():
        set_watch_state_before_first_poll()                                         # 55a ·
        report_ci_outcomes(call_watch_pr(opened_prs_for_run(), options.watch_auto_solve),
                           final_phase="halted")


def resume_after_deploy(delivery):
    # 57 · Enter on user merge/deploy report or verified watch-pr handoff.
    pending = resolve_delivery_and_read_pending_verification(delivery)                              # 58 ·
    if not pending:
        return
    load("proof-standards")
    runs = resolve_merge_ci_and_expected_deployment(delivery)                        # 59 ·
    if runs.succeeded:
        record_proof_for_ready_ai_owned_checks(pending)                              # 60 ·
    else:
        report_runs_and_keep_checks_open(runs)                                       # 59a ·
    report_outcomes_and_wait_for_user_decision()                                     # 61 ·
~~~
