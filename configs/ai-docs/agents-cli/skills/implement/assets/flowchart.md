---
words-budget: 8192
lines-budget: 1024
---

# Implement workflow

The [implement skill](../SKILL.md) defines the workflow. The diagrams and pseudo-code show how a delivery moves from the plan to review. Numbered comments in the pseudo-code match the diagram node IDs.

## Glossary

- **PR (pull request) and unit** - One `PR-N` plan entry is a unit. A task-ID run groups its selected tasks into one unit.

- **Stacked delivery** - Each task opens its own PR in a serial branch chain. Cross-unit stack mode is a separate plan setting for PR-label runs.

- **Native and merge modes** - Native uses the `gh-stack` extension for a linear cross-unit chain. Merge mode supports multiple parents and is the fallback.

- **`--auto`** - Take explicit answers and defaults without prompting. Stop before dispatch if a required decision has no answer.

- **`--watch` and `--no-watch`** - Enable or disable the final continuous integration (CI) watch. Enabled by default.

- **`--watch-auto-solve` and `--no-watch-auto-solve`** - Enable or disable fixes for review threads during that watch. Enabled by default and independent of gate auto-fixes.

- **Quality gate** - Batch review. Auto-fix passes the verdict's markers to `address-verdicts`. Its `--report-only` path still writes missing planned tests.

- **Full-suite gate** - Runs repository-wide lint and tests against a preflight baseline. The local full-suite policy controls eligibility.

- **DAG (directed acyclic graph)** - The task or PR dependency graph. A projection check catches dependencies in the wrong PR order.

- **HEAD and batch base** - HEAD is the current Git commit. A unit saves its starting HEAD as `BATCH_BASE_SHA` for review, tests, and final reporting.

- **TDD (test-driven development) and RED-GREEN** - Planned tests use `tdd-coder`. RED is the failing test. GREEN is the passing test after the fix.

- **Agent report statuses** - `done` supplies commits. `blocked` names what must change. `partial` reports incomplete work, and `Needs-TDD` hands work to tdd-coder.

- **Loop verdicts** - `retry` repeats a task, `stuck` blocks it and its dependents, and `halt-budget` stops dispatch. The post-attempt verdict picks the next task, chunk, wait, gate, or halt.

- **Full-suite verdicts** - `GREEN` passes. `GREEN-WITH-EXCEPTIONS` keeps baseline or unclassifiable findings for the package. `HALT` stops on surviving red or missing input.

- **Plan and tasklist markers** - Plan titles use `[Done]` or `[Blocked]`. The tasklist uses `[Reminder]` for batch-end steps and `[Scout]` for discoveries.

- **`by-hand`** - The push route for the default branches `main` and `master`. Skips remote publishing and watches.

- **Quality-gate publication hold** - An unresolved fix judgment or a failed or missing required final check. It stops branch splitting, re-push, and draft refresh.

- **State phases** - `tasks`, `gates`, and `tails` keep the Stop hook closed. `watching`, `presented`, and `halted` allow it to release.

- **`NOT PROVEN`** - A required check has insufficient current evidence. After-deploy Verification rows stay pending until the expected merge and deploy are verified.

- **Checkout and worktree** - A checkout is the local set of files for a branch. A separate worktree gives parallel tasks their own checkout and staging area.

- **Dispatch lane and wave** - Planned tests select `tdd-coder`. A task without tests selects `direct-coder`. A wave dispatches eligible tasks with disjoint paths together.

- **Refspec and force-push lease** - The refspec names both branches. The lease permits a rewritten push only if the remote commit matches expectations.

- **Plan ID leak** - An internal task or PR label that appears in a commit message where readers lack the plan context.

- **Split forced refactors** - Move refactor-only commits to a separate draft branch, then set that branch as the feature draft's comparison base.

- **Stop hook and Monitor** - The Stop hook keeps the session open during work. Monitor waits for agents and enforces the timeout.

- **Linear issue claim** - Mark a linked issue in Linear as owned by the unit when the optional integration is enabled and the issue is unclaimed.

- **Review package** - The final delivery report, review guide when a draft exists, and branch and PR links. The CI watch reports automated check results.

- **Agent-pinned, background, and ∥** - The agent definition selects its model. A background agent runs while the orchestrator continues, and ∥ means agents run in parallel.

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
  draft["Open and link draft pull requests"]
  gates["Run review and full-suite gates"]
  package["Refresh proof and package the delivery"]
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
  unit -->|"Multiple eligible tasks"| wave
  unit -->|"One eligible task"| dispatch
  unit -->|"No eligible task"| advance
  wave -->|"One task after filtering"| dispatch
  wave -->|"Wave reports"| advance
  wave -->|"Merge conflict"| halt
  dispatch -->|"Accepted or failed report"| advance
  advance -->|"Retry or next chunk"| dispatch
  advance -->|"Next eligible task"| unit
  advance -->|"Wait for sibling"| advance
  advance -->|"Unit ready for gates"| push
  advance -->|"Cannot proceed"| halt
  push -->|"Branch state recorded"| draft
  push -->|"Push fails"| halt
  draft -->|"Draft ready or skipped"| gates
  draft -->|"Draft fails"| halt
  gates -->|"Checks pass or are disabled"| package
  gates -->|"Required check cannot clear"| halt
  package -->|"Next delivery unit"| unit
  package -->|"Push or draft refresh fails"| halt
  package -->|"Final delivery, with CI watch if enabled"| finished
  halt --> finished
  deploy --> finished

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Resolve the plan and delivery defaults

~~~mermaid
flowchart TD
  n1(["1. /implement with task IDs or pull request labels"]):::start
  n1a["1a. Load evidence-standards"]:::skill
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

Use a plan without a spec when the plan resolves on its own. Default to no worktree and one PR per unit. Draft a PR unless the repository commits directly.

Enable the quality gate and its auto-fixes. Enable the full-suite gate for eligible units. Enable CI watch and watch auto-solve.

Resolve the base and ticket without prompting. Warn when the run would open more than four PRs. Explicit choices override defaults.

After stating defaults, [choose stacked or single-PR delivery](#choose-stacked-or-single-pr-delivery).

### Choose stacked or single-PR delivery

~~~mermaid
flowchart TD
  n5{"5. Step 1.2 · Stacked delivery explicitly requested?"}
  n5a["5a. Use one pull request per unit"]
  n6["6. Step 1.2 · Load stacked delivery rules"]:::skill
  n7{"7. Is the gh-stack extension installed?"}:::hook
  n7a["7a. Offer forced non-stacked delivery"]
  n8{"8. What does resolve-task-order.sh return?"}:::hook
  n8a["8a. Offer non-stacked delivery and list tasks with multiple in-scope parents"]
  n8b(["8b. Stop with the plan or invocation diagnostic"])
  n9["9. Ask to accept the layer order, reorder it, or confirm forced fallback"]:::gate
  n9a{"9a. Does resolve-task-order.sh --verify accept the proposed order?"}:::hook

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

Verify a reordered list against the original in-scope task IDs. Exit 1 reports dependency violations. Exit 2 reports a missing or repeated ID. On acceptance or fallback, **Validate dependencies and prepare the checkout**.

### Validate dependencies and prepare the checkout

~~~mermaid
flowchart TD
  n10["10. Step 1.3 · Run task graph, pull request graph, and projection checks once"]:::hook
  n11{"11. Did all three checks pass?"}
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
    n16a["16a. Add a [Reminder] for pushing, recording the branch, and opening the draft"]:::state
    n16b["16b. Add a [Reminder] for the plan ID leak check before opening the draft"]:::state
    n16c["16c. Add a [Reminder] for the quality gate when enabled"]:::state
    n16d["16d. Add a [Reminder] for the full-suite gate when enabled"]:::state
    n16e["16e. Add a [Reminder] for re-push, refresh, and the review package"]:::state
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

Task entries carry status. Mark the first active and the rest pending. Seed three to five separate reminders per unit so progress survives compaction and each step can finish independently. Then **Start the unit and choose eligible tasks**.

### Start the unit and choose a dispatch lane

~~~mermaid
flowchart TD
  n18{"18. Step 3.1 · Does this pull request unit need a branch checkout?"}:::hook
  n18a["18a. Load pull request branch creation"]:::skill
  n18b["18b. Orchestrator creates branch once, resolving any half-built branch with the user"]:::gate
  n19["19. Step 3.2 · Record batch base commit and recap its commit messages"]:::state
  n19a{"19a. Does this unit need a full-suite baseline?"}
  n19b["19b. Track baseline capture in the tasklist"]:::state
  n19c["19c. Step 1.6 · Run repo-green-runner baseline (agent-pinned · background · serial)"]:::dispatch
  n20["20. Step 3.3 · Match exact task IDs, stopping on any ambiguous heading"]
  n21{"21. Step 5.4 · Is this unit stacked?"}
  n21a["21a. Use the next task from the stored layer order"]
  n21b{"21b. Is this the first layer?"}
  n21c["21c. Create or adopt the branch from the previous layer and record it"]:::state
  n22{"22. How many tasks are eligible for a worktree wave?"}:::hook
  n23["23. Step 3.4 · Mark task active, give breadcrumb, and claim eligible Linear issue"]:::state

  n18 -->|"Yes"| n18a
  n18a --> n18b --> n19
  n18 -->|"No, or task-ID run"| n19
  n19 --> n19a
  n19a -->|"Yes"| n19b --> n19c --> n20
  n19a -->|"No"| n20
  n20 --> n21
  n21 -->|"Yes"| n21a
  n21a --> n21b
  n21b -->|"Later layer"| n21c
  n21c --> n23
  n21b -->|"First layer"| n23
  n21 -->|"No"| n22
  n22 -->|"One"| n23

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

A new unit starts at the checkout decision. Ask once for a PR-label checkout in an interactive run. With `--auto`, act on the checkout script's answer.

Capture a baseline before the unit's first dispatch. Save the suite inventory, log path, and failure signatures. A timed-out or failed capture leaves those fields empty.

A next-task verdict returns to the stacked decision. Several eligible tasks go to **Run a parallel wave**. One activated task goes to **Dispatch and evaluate its report**. With no eligible tasks, use the state-script verdict, including `wait` if a sibling is still running.

### Run a parallel wave

~~~mermaid
flowchart TD
  n22a["22a. Step 4.0 · Run the planned-test extractor for every eligible task and group by lane"]:::hook
  n22b["22b. Load parallel-worktrees for each nonempty lane"]:::skill
  n22c{"22c. Still at least two disjoint tasks after filtering and limiting the wave?"}
  n22d["22d. Dispatch tdd-coder or direct-coder per worktree (agent-pinned · background · ∥)"]:::dispatch
  n22e["22e. Preserve RED evidence and accept or retry each returned report"]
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

Pass the lane's task IDs, file lists, the unit branch's current HEAD, and the plan slug. Mark tasks in flight in the unit state before spawning. A singleton goes to task activation. A malformed plan stops. Failed reports use **Record failures and advance**. A merge conflict goes to **Halt or close the invocation** and keeps the worktrees.

Report the branch and path for each worktree kept because it contains `evidences/` or cleanup failed. Include the Git error for failed cleanup.

### Dispatch and evaluate its report

~~~mermaid
flowchart TD
  n24{"24. Step 4.0 · Does planned-test extraction succeed, and does it return tests?"}:::hook
  n24a(["24a. Stop on a malformed task section"])
  n24b["24b. Load coder metrics checks before the first dispatch that needs them"]:::skill
  n24c["24c. Load direct-coder dispatch rules"]:::skill
  n24d["24d. Step 4 · Dispatch direct-coder (agent-pinned · background · serial)"]:::dispatch
  n24d1["24d1. Apply subagent-model-guard and git-guard"]:::hook
  n24d2["24d2. Stop direct-coder on 30-minute Monitor timeout"]:::hook
  n24e["24e. Step 4.1 · Prepare a TDD chunk of up to three units"]
  n25["25. Step 4 · Dispatch tdd-coder (agent-pinned · background · serial)"]:::dispatch
  n25a["25a. Apply subagent-model-guard and git-guard"]:::hook
  n25b["25b. TDD subagent owns its checklist and records mid-task RED-GREEN substeps"]:::state
  n25c["25c. Stop tdd-coder on 30-minute Monitor timeout"]:::hook
  n25d["25d. Step 4.4 · Save masked RED evidence or note missing proof"]:::state
  n26{"26. Step 4.4 · Done, blocked, partial, or Needs-TDD?"}
  n27["27. Step 5.1 · Verify each reported commit with git cat-file"]:::hook
  n28{"28. At least one reported commit, and all resolve?"}

  n24 -->|"Extractor failure"| n24a
  n24 -->|"Valid section"| n24b
  n24b -->|"Empty stdout"| n24c
  n24c --> n24d
  n24d -.->|"Guards"| n24d1
  n24d -->|"30-minute timeout"| n24d2
  n24d -->|"Report"| n26
  n24b -->|"Planned tests"| n24e
  n24e --> n25
  n25 -.->|"Guards"| n25a
  n25 -.->|"Owns"| n25b
  n25 -->|"30-minute timeout"| n25c
  n25 -->|"Report"| n25d
  n25d --> n26
  n26 -->|"Needs-TDD on same task"| n24e
  n26 -->|"Done"| n27
  n27 --> n28

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Before the first dispatch that needs metrics, load the metrics-check rules and relay the agent's tool requests.

Run a task's TDD chunks serially on the same branch and index. Give each chunk its own run label. Give later chunks the base and a summary of landed work.

A timeout, blocked or partial report, or failed commit check goes to **Record failures and advance**. An accepted report enters at the advancement step.

The task agent commits each task. RED and GREEN share a commit in the TDD lane. A refactor is separate. Batch-wide reviews wait until the gates.

### Record failures and advance

~~~mermaid
flowchart TD
  n28a["28a. Load failure and halt rules"]:::skill
  n28b["28b. Step 5.2 · Record failure, timeout, blocked or partial attempt with its signature"]:::state
  n28c{"28c. Step 5.2 · What does the state script decide?"}:::hook
  n28d["28d. Step 5.3 · Mark task blocked, complete tasklist entry, and chain-abort dependents"]:::state
  n28e{"28e. Step 5.3 · Any independent task runnable?"}
  n29["29. Step 5.4 · Record pass, mark final task done, and file Scouts"]:::state
  n30{"30. Step 5.4 · What does the state script decide after advancement?"}:::hook

  n28a --> n28b --> n28c
  n28c -->|"Stuck"| n28d
  n28d --> n28e
  n29 --> n30
  n30 -->|"Wait for sibling report"| n30

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Load the plan-status marker rules before editing markers. Retry the same task from lane selection after loading `debug-standards`. A runnable task goes back to task selection, a next chunk goes to lane selection, and a halt goes to **Halt or close the invocation**. Only the script's `gates` verdict starts **Push and record the branches**.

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
  n36a["36a. Record each layer branch beside its task's [Done] marker"]:::state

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

A failed remote push goes to **Halt or close the invocation**. The leak check runs even on the by-hand route and that route skips its re-push. Either delivery shape proceeds to **Open and link draft pull requests**.

### Open and link draft pull requests

~~~mermaid
flowchart TD
  n37{"37. Draft pull request requested on the remote route?"}
  n37a["37a. Load draft pull request rules"]:::skill
  n37c["37c. Record risk tier and required after-deploy verification"]:::state
  n37b{"37b. Is the unit stacked?"}
  n37b1["37b1. Open and record drafts bottom-up via pr-creator (agent-pinned · background · serial)"]:::dispatch
  n37b2{"37b2. Every layer's draft opened?"}
  n37b2a["37b2a. Register the unit's layer stack from its top branch"]:::hook
  n37b3["37b3. Open and record unit draft via pr-creator (agent-pinned · background · serial)"]:::dispatch
  n37b4{"37b4. Unit draft opened or updated?"}
  n38{"38. Native cross-unit stack at its final pull request?"}:::skill
  n39["39. Link cross-unit stack, falling back to merge mode if linking fails"]:::hook

  n37 -->|"Yes"| n37a
  n37a --> n37c --> n37b
  n37b -->|"Yes"| n37b1
  n37b1 --> n37b2
  n37b2 -->|"Yes"| n37b2a
  n37b2a --> n38
  n37b -->|"No"| n37b3
  n37b3 --> n37b4
  n37b4 -->|"Yes"| n38
  n38 -->|"Yes"| n39

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

After each successful create or update, record its PR number under Artifacts in `notes.md` for the run's final watch.

A failed draft dispatch goes to **Halt or close the invocation**. A failed within-unit link is reported in the package. With no draft, no cross-unit link needed, or a completed link attempt, continue to **Run review and full-suite gates**.

### Run review and full-suite gates

~~~mermaid
flowchart TD
  n40{"40. Quality gate enabled?"}
  n40a["40a. Report that hard metrics were skipped by request"]
  n41["41. Step 8.2 · Call /quality-gate with the unit review scope and fix policy"]:::skill
  n41a["41a. Save verdict paths and the publication result"]:::state
  n41b{"41b. Did quality-gate clear publication?"}
  n41b1["41b1. Report the hold and local commits, then halt"]
  n41c["41c. Mark phase tails"]:::state
  n42{"42. Local full-suite gate enabled for this unit?"}
  n42a{"42a. Does the baseline have all three required fields?"}:::hook
  n42b["42b. Report missing baseline fields and halt"]
  n43["43. Step 8.3 · Run repo-green-runner (agent-pinned · background · serial)"]:::dispatch
  n43a{"43a. What verdict did repo-green-runner return?"}
  n43b["43b. Save Scouts and unclassifiable failures for the package"]:::state
  n43c["43c. Check the run budget and report surviving failures"]:::hook

  n40 -->|"No"| n40a
  n40a --> n42
  n40 -->|"Yes"| n41
  n41 --> n41a --> n41b
  n41b -->|"Clear"| n41c --> n42
  n41b -->|"Held or missing"| n41b1
  n42 -->|"Yes"| n42a
  n42a -->|"Yes"| n43
  n42a -->|"No"| n42b
  n43 --> n43a
  n43a -->|"GREEN-WITH-EXCEPTIONS"| n43b
  n43a -->|"HALT or timeout"| n43c

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Pass the spec or `none`, plan, task IDs, batch base, and risk tier to `/quality-gate`. Use `--report-only` when auto-fix is off. Save its returned verdict paths and publication result. Leave unapplied findings in their verdict files.

The runner owns the repository-wide lint, test, and repair loop. Pass the baseline failures, inventory, and log path. Count this dispatch against the run budget.

A green result, green with exceptions, or disabled suite proceeds to **Refresh proof and package the delivery**. A publication hold, missing baseline, remaining batch failures, or timeout goes to **Halt or close the invocation**.

### Refresh proof and package the delivery

~~~mermaid
flowchart TD
  n44["44. Step 8.4 · Split forced refactors when a draft was requested and opened"]:::hook
  n45{"45. New commits to push on the remote route?"}
  n45a["45a. Re-push explicit branch refspecs before refreshing the draft"]:::gate
  n45b{"45b. Re-push succeeded?"}
  n46["46. Write the delivery report at final HEAD"]:::state
  n47["47. Check links and re-capture stale proof"]
  n48["48. Clean up verification resources and mark dead proof links NOT PROVEN"]:::state
  n49{"49. Existing draft with new commits or moved refactors?"}
  n49a["49a. Refresh draft via pr-creator (agent-pinned · background · serial)"]:::dispatch
  n49b{"49b. Refresh succeeded and PR number recorded?"}
  n50{"50. Was a draft opened or updated?"}
  n50a["50a. Call /code-review-guide with the draft PR number and risk tier"]:::skill
  n51["51. Step 8.4 · Print review package and complete remaining reminders"]:::state
  n51a["51a. Set watching and call /watch-pr with opened PRs and watch policy"]:::skill
  n52["52. Mark presented and remove unit state and final expected marker"]:::state
  n53{"53. Pull request labels remaining?"}

  n44 --> n45
  n45 -->|"Yes"| n45a
  n45a --> n45b
  n45b -->|"Yes"| n46
  n45 -->|"No"| n46
  n46 --> n47 --> n48 --> n49
  n49 -->|"Yes"| n49a
  n49a --> n49b
  n49b -->|"Yes"| n50
  n49 -->|"No"| n50
  n50 -->|"Yes"| n50a
  n50a --> n51
  n50 -->|"No"| n51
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

When the split moves commits, push the refactor branch and the rewritten feature branch with its explicit lease. Open and record the refactor draft, retarget the feature draft, and force a refresh.

Before resuming this phase, confirm a clear publication result when quality-gate ran. A held or missing result goes to **Halt or close the invocation** before any branch or draft mutation.

A kept outcome leaves the commits on the feature branch. A conflict leaves them in place and adds its finding to the package. Without a draft, report the skipped split in the package.

A push or draft refresh failure goes to **Halt or close the invocation** without printing a package. Start each remaining PR unit at branch checkout.

Call `/code-review-guide` in the main session at the final commit so it can post the guide. Set the watch phase before polling. Pass recorded PR numbers and the watch auto-solve setting to `/watch-pr`, then report its CI outcomes.

### Halt or close the invocation

~~~mermaid
flowchart TD
  n54["54. Read the failure and halt reference"]
  n55["55. Step 5.5 · Record blockers, preserve worktrees, and leave reminders pending"]:::gate
  n55a["55a. Call /watch-pr with already-opened eligible PRs and watch policy"]:::skill
  n56(["56. Invocation ends"])
  n56a["56a. Stop hook blocks release during tasks, gates, or tails"]:::hook

  n54 --> n55
  n55 -->|"Eligible watch"| n55a
  n55a --> n56
  n55 -->|"No watch"| n56
  n56 -.->|"Checks phase"| n56a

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
    load("evidence-standards")                                          # 1a ·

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
    # a local full suite only when eligible, and draft PR unless the repo
    # commits directly. Resolve the base and ticket, default both watch choices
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

    checks = validate_task_dag_pr_dag_and_projection(plan)                 # 10 · Step 1.3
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
            remind("Push, record branch, and open draft")                 # 16a ·
            remind("Check plan ID leaks")                                 # 16b ·
            if options.quality_gate:
                remind("Run quality gate")                                # 16c ·
            if unit.full_suite:
                remind("Run full-suite gate")                             # 16d ·
            remind("Re-push, refresh draft, and package")                 # 16e ·
    # 17 · Step 2.3 · Create JSON for every unit plus scratchpad notes.
    # Restart interrupted task execution with fresh state and keep it updated.
    persist_all_run_state(units, options, stack)

    for unit in units:                                                   # 53 ·
        try:
            run_unit(unit)
        except HaltRequired as blocker:
            halt(blocker, units)
            break
    # 56 · Invocation ends.
    # 56a · Stop hook blocks while phase is tasks, gates, or tails.
    return


def run_unit(unit):
    if unit.is_pr and should_checkout_for_label(unit):                   # 18 · Step 3.1
        load("pr-branch-creation")                                       # 18a ·
        create_branch_or_resolve_half_built_branch(unit)                   # 18b ·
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
                    task = next_layer_from_stored_order()                  # 21a ·
                    if not task.first_layer:                              # 21b ·
                        adopt_or_create_layer_branch_from_previous(task)   # 21c ·
                    run_task(task)
                else:
                    wave = eligible_set(state)                            # 22 ·
                    if len(wave) > 1:
                        run_parallel_wave(wave)
                    elif len(wave) == 1:
                        run_task(wave.first)
            case "next-chunk":
                run_task(verdict.task, activate=False)
            case "wait":
                wait_for_dispatched_sibling()
            case "gates":
                state.phase = "gates"
                break
            case "halted" | "halt-budget":
                raise HaltRequired(verdict)
        verdict = implement_loop_state(state)                             # 30 · Step 5.4

    publish_and_gate(unit)


def run_parallel_wave(wave):
    lanes = extract_planned_tests_for_each_task_or_stop(wave)              # 22a · Step 4.0
    for lane, tasks in lanes.nonempty():
        load("parallel-worktrees")                                        # 22b ·
        subset = filter_disjoint_and_cap_wave(tasks)                        # 22c ·
        if len(subset) < 2:
            for task in subset:
                run_task(task)
            continue
        # 22d · Use wave-time HEAD and unit state as the dispatch ledger.
        reports = dispatch_in_worktrees(lane, subset, base=head(), state=state)
        for report in reports:                                            # 22e ·
            preserve_masked_red_if_needed(report)
            accept_or_retry(report)
        cleanup = merge_in_task_order_or_keep_worktrees_and_halt(subset)   # 22f ·
        report_retained_evidence_worktrees_and_cleanup_errors(cleanup)


def run_task(task, activate=True):
    if activate:
        # 23 · Step 3.4 · Claim an issue only when the module is enabled and
        # the PR has an unclaimed issue. A Linear failure never halts the run.
        mark_active_with_breadcrumb_and_claim_eligible_issue(task)

    while True:
        lane = extract_planned_tests(task)                                 # 24 · Step 4.0
        if lane.invalid:
            return stop(lane.diagnostic)                                   # 24a ·
        load_metrics_check_if_needed_and_relay_tool_requests(task)          # 24b ·
        if lane.direct:
            load("direct-coder-dispatch")                                  # 24c ·
            # 24d1 · The model and Git guards apply.
            report = dispatch_direct_coder(task, timeout_minutes=30)        # 24d · Step 4
            if report.timed_out:
                task_stop(report.agent)                                    # 24d2 ·
        if lane.tdd or report.status == "Needs-TDD":
            # 25a · The model and Git guards apply.
            # 25b · The subagent owns checklist updates and mid-task substeps.
            chunk = make_tdd_chunk(task, max_units=3)                      # 24e · Step 4.1
            report = dispatch_tdd_coder(chunk, timeout_minutes=30)           # 25 · Step 4
            if report.timed_out:
                task_stop(report.agent)                                    # 25c ·
            else:
                preserve_red_or_record_missing_proof(report)                 # 25d · Step 4.4

        if report.status == "done":                                         # 26 · Step 4.4
            commits_resolve = cat_file_for_each_reported_commit(report)      # 27 · Step 5.1
            if report.commits and commits_resolve:                           # 28 ·
                # 29 · Step 5.4 · Write pass before the next verdict.
                # Leave unfinished chunks in progress. For a final chunk,
                # mark the plan and tasklist done and route Scouts and deviations.
                return record_pass_and_advance(task, report)

        load("failure-and-halt")                                             # 28a ·
        record_failed_attempt_and_signature(task, report)                     # 28b · Step 5.2
        match implement_loop_state(state):                                    # 28c · Step 5.2
            case "retry":
                load("debug-standards")
                # Re-pick the lane without re-activating the task.
                continue
            case "stuck":
                mark_blocked_and_chain_abort_dependents(task)                 # 28d · Step 5.3
                if next_runnable_task():                                      # 28e · Step 5.3
                    return
                raise HaltRequired(task)
            case "halt-budget":
                raise HaltRequired(task)


def publish_and_gate(unit):
    load("batch-end-review")                                                 # 31 ·
    route = get_push_route()                                                 # 31a · Step 8.1
    if route != "by-hand":
        pushed = push_explicit_refs_in_layer_order_and_record_sha(unit)       # 32 · Step 8.1
        if not pushed:                                                       # 33 ·
            raise HaltRequired(unit)
    while plan_id_leaks_remain(state.batch_base_sha):                          # 33a · Step 8.1
        commit_leak_fixes_and_repush_if_remote(route)

    if unit.is_pr:                                                            # 34 ·
        load("batch-end-pr-branch-record")                                     # 34a ·
        record_unit_branch_and_mark_pr_done(unit)                              # 35 · Step 8.1
    if state.stack.wanted:                                                    # 36 ·
        record_each_task_layer_branch(unit)                                    # 36a ·

    prs = []
    if options.draft_pr and route != "by-hand":                                # 37 ·
        load("batch-end-pr")                                                  # 37a ·
        record_risk_and_after_deploy_verification(unit)                         # 37c ·
        if state.stack.wanted:                                                 # 37b ·
            prs = create_and_record_layer_drafts_serially_bottom_up(unit)                  # 37b1 ·
            if not all_layer_drafts_opened(prs):                                 # 37b2 ·
                raise HaltRequired(unit)
            link_unit_stack_or_note_failure(prs)                                # 37b2a ·
        else:
            prs = [dispatch_pr_creator_and_record_unit_draft(unit)]                     # 37b3 ·
            if not prs[0].opened:                                               # 37b4 ·
                raise HaltRequired(unit)
        if is_last_label_in_native_mode(unit):                                  # 38 ·
            link_cross_unit_stack_or_write_merge_mode(prs)                      # 39 ·

    if options.quality_gate:                                                    # 40 ·
        gate = call_quality_gate(plan, unit.task_ids, spec=spec or "none",       # 41 · Step 8.2
                                 base=state.batch_base_sha, risk_tier=risk_tier,
                                 report_only=not options.auto_fix)
        record_verdict_paths_and_publication_result(gate)                       # 41a ·
        if gate.publication != "clear":                                         # 41b ·
            raise HaltRequired(report_hold_and_local_commits(gate))             # 41b1 ·
        mark_phase_tails()                                                      # 41c ·
    else:
        note_hard_metrics_skipped_by_request()                                   # 40a ·
    if unit.full_suite:                                                         # 42 ·
        if not all_baseline_fields_present(state.baseline):                     # 42a ·
            raise HaltRequired(report_missing_baseline_fields())                # 42b ·
        outcome = dispatch_repo_green_runner(state.baseline, timeout_minutes=30) # 43 · Step 8.3
        match outcome.verdict:                                                  # 43a ·
            case "GREEN":
                pass
            case "GREEN-WITH-EXCEPTIONS":
                save_scouts_and_unclassifiable_failures(outcome)                 # 43b ·
            case _:
                check_budget_and_report_surviving_failures(outcome)             # 43c ·
                raise HaltRequired(unit)

    # On resume, confirm the recorded publication result again before Finalize.
    split = skip_split_for_no_draft()
    if options.draft_pr and prs:                                                # 44 · Step 8.4
        split = split_forced_refactors_and_apply_outcome_or_halt(unit)
    new_commits = unit_has_new_commits(unit)
    if route != "by-hand" and new_commits and not split.moved:                  # 45 ·
        pushed = repush_explicit_refs(unit)                                       # 45a ·
        if not pushed:                                                            # 45b ·
            raise HaltRequired(unit)
    report = write_delivery_report_at_head(unit)                                  # 46 ·
    check_links_and_recapture_stale_proof(report)                                  # 47 ·
    cleanup_and_mark_dead_proof_links(report)                                      # 48 ·
    if prs and (new_commits or split.moved):                                      # 49 ·
        refreshed = refresh_drafts_with_pr_creator(prs)                           # 49a ·
        record_each_successful_pr_in_notes(refreshed)
        if refreshed.failed:                                                    # 49b ·
            raise HaltRequired(refreshed.failure)
    if prs:                                                                        # 50 ·
        call_code_review_guide_in_main(prs, risk_tier)                               # 50a ·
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
    load("evidence-standards")
    runs = resolve_merge_ci_and_expected_deployment(delivery)                        # 59 ·
    if runs.succeeded:
        record_proof_for_ready_ai_owned_checks(pending)                              # 60 ·
    else:
        report_runs_and_keep_checks_open(runs)                                       # 59a ·
    report_outcomes_and_wait_for_user_decision()                                     # 61 ·
~~~
