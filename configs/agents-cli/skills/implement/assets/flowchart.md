---
words-budget: off
lines-budget: off
---

# Implement workflow

The [implement skill](../SKILL.md) defines the workflow. Its numbered steps take precedence over the diagrams and pseudo-code. Match numbered comments to diagram node IDs to check coverage.

## Glossary

- **Agent dispatch** - The agent definition specifies its model. A background agent runs while the orchestrator continues. ∥ means the agents run at the same time.

- **Agent report statuses** - `done` supplies commits. `blocked` names what must change. `partial` reports incomplete work, and `Needs-TDD` hands it to `tdd-green-coder`.

- **Batch base** - The commit at the start of a unit. The unit saves it as `BATCH_BASE_SHA` for review, tests, and reporting.

- **`by-hand`** - The push route for the default branches `main` and `master`. It skips remote publishing and watches.

- **Dispatch lane** - The procedure to use for a task. Planned tests select `tdd-green-coder`. A task without tests selects `direct-coder`.

- **Three-step TDD chain** - Each layer, innermost first, runs `tdd-test-writer`, `tdd-red-verifier`, then `tdd-green-coder`.

- **Full-suite gate** - Runs repository-wide lint and tests against a preflight baseline. The local full-suite policy controls eligibility.

- **Full-suite verdicts** - `GREEN` passes. `GREEN-WITH-EXCEPTIONS` keeps baseline or unclassifiable findings for the package. `HALT` stops on surviving failures or missing input.

- **Loop verdicts** - `retry` repeats a task, `stuck` blocks it and its dependents, and `halt-budget` stops dispatch. The post-attempt verdict picks the next task, chunk, wait, gate, or halt.

- **`NOT PROVEN`** - A required check has insufficient current evidence. After-deploy verification stays pending until the expected merge and deploy are verified.

- **Plan ID leak** - An internal task ID or PR label in a commit message whose readers lack the plan context.

- **Quality-gate publication hold** - An unresolved fix judgment or a missing or failed required check on the final commit. It stops branch splitting, re-push, and opening the pull request.

- **Stack mode**. Only merge mode permits concurrent PRs, including siblings. Native stacks and `--stacked-by-task` run sequentially.

- **Stacked delivery** - Each task in a unit opens a PR based on the previous task. For PR-label runs, a separate plan setting controls stacking across units.

- **State phases** - `tasks`, `gates`, and `tails` keep the Stop hook closed. `watching`, `presented`, and `halted` allow it to release.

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
  unit["Check readiness across units"]
  schedule["Admit isolated assignments"]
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
  unit -->|"Ready assignments in plan order or confirmed layer order"| schedule
  unit -->|"Only pending events or capacity retries"| unit
  unit -->|"Blocked with no independent work"| halt
  schedule -->|"One or more eligible assignments"| dispatch
  schedule -->|"Queued or held"| unit
  dispatch -->|"Each completion, including failures"| advance
  dispatch -->|"Capacity changes during work"| unit
  advance -->|"Retry, wait, next task or chunk"| unit
  advance -->|"Unit ready for gates"| push
  advance -->|"Cannot proceed"| halt
  push -->|"Branch state recorded"| gates
  push -->|"Push fails"| halt
  gates -->|"Checks pass or are disabled"| package
  gates -->|"Required check cannot clear"| halt
  package -->|"Proof written"| draft
  package -->|"Split, revalidation or push fails"| halt
  draft -->|"Other units unfinished"| unit
  draft -->|"Pull request dispatch fails"| halt
  draft -->|"Final delivery, with CI watch if enabled"| finished
  halt -->|"Local hold with unrelated work"| unit
  halt -->|"Global hold or nothing else ready"| finished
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

Use a plan without a spec when the plan resolves on its own. Default to one PR per unit. Keep an extra developer checkout only on request. Each worker still needs a separate index.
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
  n9["9. Ask to accept the layer order, reorder it, or confirm forced fallback"]:::gate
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
  n12{"12. Extra developer checkout requested?"}
  n12a["12a. Load worktree setup"]:::skill
  n12b["12b. Track the worktree setup in the tasklist when it takes time"]:::state
  n12c["12c. Step 1.4 · Use /git-worktrees to provision requested inputs. Require authorization for secrets"]:::state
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

Honor an approved merge override even on a linear projection. Otherwise preserve the recorded mode on resume. For new stacks, select native only with a linear chain and the extension.

After identifying which units need a baseline, [seed the tasklist and state](#seed-the-tasklist-and-state). Each eligible unit captures its baseline at its own batch base.

### Seed the tasklist and state

~~~mermaid
flowchart TD
  n15["15. Step 2.1 · Declare batches within four layers per chain. Seed all requested tasks"]:::state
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
  n17["17. Step 2.3 · Record one owner and state file per PR, plus scratchpad notes"]:::state

  n15 --> n16 --> n16a
  n16e --> n17

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

For per-task stacks, count open and unpublished layers first. Save the confirmed order, dependencies and queue. Only the next consecutive layers that fit enter batch state. Keep every task pending until dispatch. Create three to five reminders per batch.

One coordinator serializes the queue, plan changes, branch records, PR checkpoints, integration and publication. [Check readiness across units](#check-readiness-across-units) after setup.

### Check readiness across units

~~~mermaid
flowchart TD
  n18["18. Recheck PRs and tasks in plan order on startup, resume, completions and capacity changes"]:::start
  n18 --> n18a{"18a. Step 3.1 · Authority, prerequisites, gates, parent results, branches, pushed tips and draft bases verified?"}:::gate
  n18a -->|"Missing or changed"| n18a1["18a1. Hold the affected PR and descendants until revalidated. Continue unrelated work"]
  n18a -->|"Verified"| n18b{"18b. New PR assignment?"}
  n18b -->|"Yes"| n18c["18c. Confirm destination once or follow need-git-checkout.py under --auto"]:::hook
  n18c --> n18d["18d. Select first open parent as base. Plan other required merges into child only"]
  n18b -->|"Resume or task IDs"| n18e["18e. Verify recorded base, ancestry and draft or use verified task-ID destination"]
  n18d --> n20
  n18e --> n20
  n20["20. Step 3.3 · Require exact IDs and check implement-loop-state.py --eligible-set per unit"]:::hook
  n20 --> n21{"21. Step 5.4 · Native or --stacked-by-task?"}
  n21 -->|"Yes"| n21a["21a. Require the next confirmed layer to be eligible and its predecessor accepted"]
  n21 -->|"No"| n21b["21b. Select disjoint tasks within and across ready PRs without waiting for rounds"]
  n21a --> n21c
  n21b --> n21c{"21c. Within four open layers per chain and free of conflicts with active or proposed work?"}
  n21c -->|"No"| n21c1["21c1. Queue conflicts or excess layers. Hold uncertain ownership. Check independent chains"]
  n21c -->|"Yes"| n22["22. Admit isolated assignments"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Run [check-pr-dependencies-ready.py](../scripts/check-pr-dependencies-ready.py) with `--tasks` on a fresh public plan copy before checkout or dispatch, including on resume. Outside dependencies and linked gates need `[Done]`. Wait for all parents to finish batch end.

Check actual paths, callers, generated outputs and ownership. Derive fresh PR names from the verified feature branch. Start each root on the verified base. Preserve unowned staged changes. Never merge sibling PRs into each other.

### Admit isolated assignments

[Git-worktrees](../../git-worktrees/SKILL.md) reserves and verifies each checkout. [Swarm](../../swarm/SKILL.md) coordinates independent assignments. A capacity change triggers a new readiness check even without a completion.

~~~mermaid
flowchart TD
  n22a["22a. Run check-machine-headroom.py during ramp-up, on capacity changes and before each dispatch"]:::hook
  n22a --> n22b{"22b. Enough CPU, RAM, disk and client slots?"}:::gate
  n22b -->|"No or unknown"| n22b1["22b1. Preserve results and workers. Queue, report and retry readiness with bounded delays and attempts"]
  n22b -->|"Yes"| n22c["22c. Only PR labels with stack.wanted false use schedule-ready-work.py coordinate. Require launch checks"]:::hook
  n22c --> n22d["22d. Use /git-worktrees for each PR and task with peak helpers, including single assignments"]:::skill
  n22d -->|"Cannot fit within 64 repository slots"| n22b1
  n22d -->|"Reserved"| n22e{"22e. After parent merges, verified branch, isolated index, owner and base?"}:::gate
  n22e -->|"No"| n22e1["22e1. Preserve and report. Never use the main checkout"]
  n22e -->|"First admission for unit"| n19["19. Step 3.2 · Save batch base and recap commits once"]:::state
  n19 --> n19a{"19a. Full-suite baseline needed?"}
  n19a -->|"Yes"| n19b["19b. Track baseline capture in tasklist"]:::state
  n19b --> n19c["19c. Step 1.6 · Run repo-green-runner baseline (agent-pinned · background · serial)"]:::dispatch
  n19c --> n23
  n19a -->|"No"| n23
  n22e -->|"Existing unit"| n23["23. Step 3.4 · Record path, branch and active task. Claim eligible issue once"]:::state
  n23 --> n23a["23a. Use /swarm for one worker per checkout. Pass reserved helper slots"]:::skill
  n23a --> n23b["23b. Run cheap checks first. Use heavy to check resources and reserve test environments"]:::hook
  n23b -->|"Capacity refused or unknown"| n22b1
  n23b -->|"Estimate too low"| n23b1["23b1. Pause at a safe checkpoint. Keep edits, release idle resources and revise estimate"]:::state
  n23b1 --> n22b1

  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Create and inspect the isolated checkout before applying parent merges. Run the new branch guard before edits. Resume only a matching assignment. Pass distinct reserved slots to concurrent checks.

Capture a baseline before the first unit dispatch. Save the inventory, log path and failure signatures. Leave those fields empty on failure or timeout. Queue capacity holds without charging a failed attempt. Report unresolved holds when retries run out.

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
  n24e["24e. Step 4.1 · Prepare a TDD chunk of up to three units"]
  n24g["24g. Step 4 · Per layer, innermost first: tdd-test-writer, tdd-red-verifier, tdd-green-coder (agent-pinned · background · serial)"]:::dispatch
  n25c["25c. After 30 minutes, request stop and confirm all descendants stopped"]:::hook
  n25d["25d. Step 4.4 · Preserve masked RED and manual proof outside disposable checkouts"]:::state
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
  n26 -->|"Done"| n26a(["26a. Check the completed report"])

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Check the completed report

Preserve each report’s proof before another dispatch. Integrate in task order inside the owning PR only. Limit any single-base batch wait to that PR. Keep distinct PRs moving independently.

~~~mermaid
flowchart TD
  n27["27. Step 5.1 · Check /dispatch-and-verify-agent evidence, assigned diff and reported commits with git cat-file"]:::skill
  n27 --> n28{"28. Verified result with at least one commit and all commits resolved?"}
  n28 -->|"No"| n28v["28v. Record failure"]
  n28 -->|"Yes"| n28r{"28r. Final chunk?"}
  n28r -->|"No"| n28u["28u. Accept the chunk"]
  n28r -->|"Yes"| n28r1["28r1. In task order, confirm stops with /swarm. Rebase onto current PR integration tip"]:::skill
  n28r1 -->|"Conflict or uncertain stop"| n28r1a["28r1a. Preserve checkout and hold integration"]
  n28r1 -->|"Rebased"| n28r2["28r2. Repeat final checks and required fresh reviews for this exact change"]
  n28r2 -->|"Failed checks or missing review"| n28v
  n28r2 -->|"Personal harness task"| n28s["28s. Fresh harness-reviewer on whole task (agent-pinned · foreground · serial)"]:::dispatch
  n28s --> n28t{"28t. Current verdict covers the entire task?"}
  n28t -->|"Missing or incomplete"| n28w["28w. Record missing-harness-review and keep diff"]:::state --> n28v
  n28t -->|"BLOCK"| n28x["28x. Save findings for coder"]:::state --> n28v
  n28t -->|"PASS"| n28y
  n28r2 -->|"Other task passed"| n28y["28y. Save base and reviewed commit. Exclusively recheck readiness and both tips"]:::state
  n28y -->|"Tip moved"| n28y1["28y1. Invalidate acceptance and reconcile"] --> n28r1
  n28y -->|"Readiness lost"| n28r1a
  n28y -->|"Unchanged and ready"| n28z["28z. Fast-forward from recorded base to reviewed commit. Verify destination contains it"]:::state
  n28z -->|"Verified"| n28u
  n28z -->|"Uncertain"| n28r1a

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Before the first dispatch that needs metrics, load the metrics-check rules and relay the agent's tool requests.

Run each TDD task's three-step chain in breadth-first order, innermost layer first. The orchestrator verifies the commits and obtains the required harness verdict before accepting the task.
`tdd-red-verifier` judges RED and makes the RED commit. `tdd-green-coder` writes only the GREEN code.

Run a task's TDD chunks serially on the same branch and index. Give each chunk its own run label. Give later chunks the base and a summary of landed work.

A timeout, blocked or partial report, or failed commit check goes to **Record failures and advance**. An accepted report enters at the advancement step.

The task agent commits each task. In the TDD lane, `tdd-red-verifier` commits RED and `tdd-green-coder` commits GREEN for each layer.
Commit refactors separately. Wait until the gates for batch-wide reviews.

### Record failures and advance

~~~mermaid
flowchart TD
  n28a["28a. Load failure and halt rules"]:::skill
  n28b["28b. Step 5.2 · Record failure, timeout, blocked or partial attempt with its signature"]:::state
  n28c{"28c. Step 5.2 · What does the state script decide?"}:::hook
  n28d["28d. Step 5.3 · Mark task blocked, complete tasklist entry, and chain-abort dependents"]:::state
  n28e["28e. Step 5.3 · Hold failed PR and descendants. Recheck unrelated PRs in merge mode"]
  n29["29. Step 5.4 · Record pass, mark final task done, and file Scouts"]:::state
  n30{"30. Step 5.4 · What does the state script decide after advancement?"}:::hook

  n28a --> n28b --> n28c
  n28c -->|"Retry missing verdict"| review(["28f. Repeat step 28s on the same diff"])
  n28c -->|"Retry failed work"| coder(["28g. Hold overlapping retries until stops are confirmed, then repeat assignment checks"])
  n28c -->|"Stuck"| n28d
  n28d --> n28e
  n29 -->|"Final chunk integrated once"| n29a["29a. Confirm inactivity and use /git-worktrees for separate task cleanup. Report retained paths, branches and reasons"]:::skill
  n29a --> n30
  n29 -->|"More chunks"| n30
  n30 -->|"Wait in this unit, retry, next task or chunk"| n30a["30a. Recheck readiness across units"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Load the plan-status marker rules before editing markers. Load `debug-standards` before retrying the same task from lane selection.
Return to task selection for a runnable task or lane selection for another chunk. For a halt, follow **Halt or close the invocation**.
Only the script's `gates` verdict starts **Push and record the branches**.

### Push and record the branches

~~~mermaid
flowchart TD
  n31["31. Load batch-end review rules when the unit enters gates"]:::skill
  n31a{"31a. Step 8.1 · Does get-push-route.py return by-hand?"}:::hook
  n32["32. Step 8.1 · Read branch, push explicit refspecs in order, record remote commit"]:::gate
  n33{"33. Did the push succeed?"}
  n33a["33a. Step 8.1 · Check for plan ID leaks, fix and re-push until clean"]:::hook
  n34{"34. PR label with no further layers queued?"}
  n34a["34a. Load pull request branch record rules"]:::skill
  n35["35. Step 8.1 · Record final branch and PR marker. Children still need batch end"]:::state
  n36{"36. Stacked task delivery?"}
  n36a["36a. Record each layer branch beside its task's [Done] marker"]:::state

  n31 --> n31b{"31b. Authority, gates, parent results, recorded branches, pushed tips, draft bases and required reviews current?"}:::gate
  n31b -->|"Yes"| n31a
  n31b -->|"No"| n31b1["31b1. Hold publication and descendants until revalidated"]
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

Repeat the publication check before every push, re-push and draft. Reconcile interrupted publication against the live remote before retrying. If a remote push fails, follow **Halt or close the invocation**. The by-hand route runs the leak check but skips its re-push.
Both delivery modes continue to **Run review and full-suite gates**. Wait until after the gates to open pull requests.

### Run review and full-suite gates

~~~mermaid
flowchart TD
  n40{"40. Quality gate enabled?"}
  n40a["40a. Report that hard metrics were skipped by request"]
  n41["41. Step 8.2 · Rate the branch with /rate-change-risk and pass the file to /quality-gate"]:::skill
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

Pass the spec or `none`, plan, task IDs, batch base and risk tier to `/quality-gate`. Use `--report-only` when auto-fix is off.
Save the returned verdict paths and publication result. Leave unapplied findings in their verdict files.

The runner owns the repository-wide lint, test, and repair loop. Pass the baseline failures, inventory, and log path. Count this dispatch against the run budget.

For a green result, green with exceptions or a disabled suite, continue to **Split refactors, re-push, and write proof**.
For a publication hold, missing baseline, remaining batch failures or timeout, follow **Halt or close the invocation**.

### Split refactors, re-push, and write proof

~~~mermaid
flowchart TD
  n43d{"43d. Any harness edits since the last PASS?"}
  n43e["43e. Recheck affected changes through step 5.1"]:::dispatch
  n43f(["43f. Halt without a current PASS"])
  n44["44. Step 8.4 · Split forced refactors when a pull request is wanted"]:::hook
  n44a(["44a. Pause publication for manual milestone numbering or a failed check"]):::gate
  n44b["44b. Update both breakdown diagrams and revalidate the plan"]:::hook
  n45{"45. New commits to push on the remote route?"}
  n45a["45a. Re-push explicit branch refspecs"]:::gate
  n45b{"45b. Re-push succeeded?"}
  n45c{"45c. Pull request requested on the remote route?"}
  n45d["45d. Check final tier with /rate-change-risk and reconcile after-deploy checks"]:::skill
  n46["46. Write the delivery report at final HEAD"]:::state
  n47["47. Check links and re-capture stale proof"]
  n48["48. After cleanup, reconcile changed PR proof and recheck the report"]:::state

  n43d -->|"No"| n44
  n43d -->|"Yes"| n43e
  n43e -->|"PASS"| n44
  n43e -->|"Failed or missing"| n43f
  n44 -->|"Milestone needs a split"| n44a
  n44 -->|"Split changed the plan"| n44b
  n44b -->|"Failed"| n44a
  n44b -->|"Passed"| n45
  n44 -->|"No plan change"| n45
  n45 -->|"Yes"| n45a
  n45a --> n45b
  n45b -->|"Yes"| n45c
  n45 -->|"No"| n45c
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

After a split, update both diagrams and validate the changed plan before publishing. Push the refactor and behavior branches. Open one pull request per branch in the next phase.

Before resuming this phase, confirm a clear publication result when quality-gate ran. A held or missing result goes to **Halt or close the invocation** before any branch mutation or pull request.

A kept outcome leaves commits on the feature branch. A conflict leaves them in place and adds its finding to the package.
If the run skips PR creation, report the skipped split in the package.

A push failure goes to **Halt or close the invocation** without printing a package. Otherwise continue to **Open pull requests and print the package**.

### Open pull requests and print the package

~~~mermaid
flowchart TD
  n37{"37. Pull request requested on the remote route?"}
  n37a["37a. Load pull request rules"]:::skill
  n37b{"37b. Is the unit stacked?"}
  n37b1["37b1. Open and record pull requests bottom-up via pr-creator (agent-pinned · background · serial)"]:::dispatch
  n37b2a["37b2a. Register the unit's layer stack only after its final layer"]:::hook
  n37b3["37b3. Open and record the unit pull request via pr-creator (agent-pinned · background · serial)"]:::dispatch
  n38{"38. Native cross-unit stack at its final pull request?"}:::skill
  n39["39. Link cross-unit stack, falling back to merge mode if linking fails"]:::hook
  n50a["50a. Verify the authored description has the guide for final HEAD"]:::skill
  n51["51. Step 8.4 · Print review package and complete remaining reminders"]:::state
  n51a["51a. Set watching and call /watch-pr with opened PRs and watch policy"]:::skill
  n52["52. Preserve halted state for queued layers. Otherwise mark presented and remove finalized state"]:::state
  n51b{"51b. Accepted tip matches retained local and published remote branches, and /swarm confirms all writers stopped?"}:::skill
  n51c["51c. Use /git-worktrees for independent PR checkout cleanup. Retain PR branch"]:::skill
  n51d["51d. Preserve and report path, branch and reason"]
  n53{"53. More units pending?"}

  n37 -->|"Yes"| n37a
  n37 -->|"No"| n51
  n37a --> n37b
  n37b -->|"Yes"| n37b1
  n37b1 -->|"Every layer opened"| n37b2a
  n37b2a --> n38
  n37b -->|"No"| n37b3
  n37b3 -->|"Opened"| n38
  n38 -->|"Yes"| n39
  n39 --> n50a
  n38 -->|"No"| n50a
  n50a --> n51
  n51 -->|"Final unit, watch enabled, PRs to watch"| n51a
  n51a --> n51b
  n51 -->|"No watch for this unit"| n51b
  n51b -->|"Yes"| n51c
  n51b -->|"No"| n51d
  n51c -->|"Retained"| n51d
  n51c -->|"Released"| n52
  n51d --> n52
  n52 --> n53

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

Open each admitted layer's draft after both gates. Verify its own head and base. For PR labels without per-task stacks, require a scheduler handoff and confirmation. Hold dependent units until the last layer finishes. Recheck landed changes and remaining bases before resuming the queue.

After each successful create, record its PR number under Artifacts in `notes.md` for the run's final watch.

A failed pull request dispatch goes to **Halt or close the invocation**. Report a failed within-unit link in the package. Recheck [readiness across units](#check-readiness-across-units) as each PR finishes.

Verify the guide in the authored description at the final commit. Set the watch phase before polling.
Pass recorded PR numbers and the watch auto-solve setting to `/watch-pr`, then report its CI outcomes.

### Halt or close the invocation

~~~mermaid
flowchart TD
  n54["54. Read the failure and halt reference"]
  n55["55. Step 5.5 · Record blockers, preserve worktrees, and leave reminders pending"]:::gate
  n55a["55a. Call /watch-pr with already-opened eligible PRs and watch policy"]:::skill
  n56(["56. Invocation ends"])
  n56a["56a. Stop hook blocks release during tasks, gates, or tails"]:::hook

  n54 --> n54a{"54a. Explicit pause, shared risk or uncertain impact at any stage?"}:::gate
  n54a -->|"Yes"| n54b["54b. Freeze launches, acceptance, integration, publication and cleanup. Have /swarm account for every worker and subprocess"]:::skill
  n54b --> n54c["54c. Preserve edits, refs and reservations. Resume only after authorization and same-run reconciliation"]
  n54a -->|"Local"| n55
  n55 -->|"Other verified PRs in merge mode"| n55b["55b. Account for affected workers and continue unrelated work"]
  n55 -->|"No more work, eligible watch"| n55a
  n55a --> n56
  n55 -->|"No more work, no watch"| n56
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
    # Default to no extra developer checkout, no task stack, quality gate and auto-fix on,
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
            provision_requested_inputs_and_only_authorized_secrets(plan, spec)            # 12c · Step 1.4

    if invocation.pr_labels:                                             # 13 ·
        load("pr-awareness")                                              # 13a ·
        with track_if_slow("Prepare requested PR labels"):                 # 13b ·
            units = resolve_every_pr_label(invocation.pr_labels)           # 13c · Step 1.5
        respect_merge_override_or_saved_mode_else_select_by_graph_and_extension(plan, units)                         # 13d · Step 1.5
    else:
        units = [unit_for_task_ids(invocation.task_ids)]
    if options.any_unit_wants_full_suite:                                 # 14 ·
        load("full-suite-baseline")                                       # 14a ·

    for unit in units:
        if unit.stack.wanted:
            declare_next_batch_within_four_and_save_pending_queue(unit)    # 15 · Step 2.1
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
    assign_one_owner_and_state_file_per_pr_or_reconcile_existing_run(units)
    # One coordinator serializes queue, plan, branch, state, integration and publication writes.
    for event in startup_resume_completions_and_capacity_changes():               # 18 ·
        if paused_or_shared_risk_or_uncertain_scope(event):                        # 54a ·
            freeze_actions_and_have_swarm_account_for_all_workers_and_processes()  # 54b ·
            preserve_edits_refs_and_reservations_until_authorized_recovery()        # 54c ·
            return
        if event.resume:
            reconcile_workers_worktrees_refs_results_and_remote_state_once()
        recheck_headroom_on_capacity_changes(event)                               # 22a ·
        for unit in selected_units_in_plan_order(units):                          # 53 ·
            try:
                for task, report in new_reports_in_integration_order(unit, event):
                    process_report_in_task_order(task, report)
                if not unit.state.attempts:
                    propose_eligible_assignments(unit, verdict=None)
                    continue
                verdict = implement_loop_state(unit.state)                        # 30 · Step 5.4
                if verdict.kind == "gates":
                    unit.state.phase = "gates"
                    publish_and_gate(unit)
                elif verdict.kind in ("halted", "halt-budget"):
                    raise HaltRequired(unit)
                elif verdict.kind != "wait":
                    propose_eligible_assignments(unit, verdict)
                # 30a · A wait applies only to this unit. Recheck other units immediately.
            except HaltRequired as blocker:
                hold_pr_and_descendants_preserve_results_and_account_for_workers(blocker)
                if unrelated_verified_merge_work_remains():                        # 55b ·
                    continue
                return halt(blocker, units)
        admit_in_plan_order_without_waiting_for_rounds()
        if all_units_finished_or_held_without_pending_events():
            break
    # 56 · Invocation ends.
    # 56a · Stop hook blocks while phase is tasks, gates, or tails.
    return


def propose_eligible_assignments(unit, verdict):
    if not verified_authority_prerequisites_gates_parents_tips_and_bases(unit):  # 18a · Step 3.1
        return hold_unit_and_descendants_until_revalidated(unit)                  # 18a1 ·
    if unit.new_pr_assignment:                                                   # 18b ·
        choose_destination_once_or_follow_checkout_script(unit)                   # 18c ·
        select_first_open_parent_or_verified_base_and_plan_child_only_merges(unit)  # 18d ·
    else:
        verify_original_base_ancestry_and_draft_or_task_id_destination(unit)       # 18e ·
    tasks = exact_match_and_check_eligible_set_or_named_next_chunk(unit, verdict)  # 20 · Step 3.3
    if native_or_stacked_by_task():                                              # 21 · Step 5.4
        tasks = next_verified_layer_only(tasks)                                  # 21a ·
    else:
        tasks = ready_tasks_without_round_barrier(tasks)                          # 21b ·
    for task in tasks:
        if exceeds_four_layers_or_conflicts_with_active_or_proposed_work(task):   # 21c ·
            queue_conflicts_and_excess_layers_or_hold_unknowns(task)              # 21c1 ·
            continue
        propose_for_admission(task)                                              # 22 ·


def admit_in_plan_order_without_waiting_for_rounds():
    for task in pending_proposals_in_plan_order():
        capacity = recheck_headroom_during_ramp_up_and_before_dispatch(task)       # 22a ·
        if not verified_cpu_memory_disk_and_client_capacity(capacity):            # 22b ·
            queue_report_and_schedule_bounded_rechecks_without_failed_attempts()   # 22b1 ·
            return
        if task.unit.stack.wanted:
            require_verified_layer_destination_and_predecessor(task)               # 22c ·
        elif task.has_pr_label:
            use_new_coordinate_assignment_or_hold(task)        # 22c ·
        tree = obtain_reserved_checkout_and_peak_helper_slots_or_reuse_verified(task)  # 22d ·
        if tree.queued:
            queue_whole_request_and_recheck_on_capacity_change(task)              # 22b1 ·
            continue
        if not verified_assignment_and_base_after_required_parent_merges(tree):   # 22e ·
            preserve_and_hold_without_main_checkout_fallback(task)                # 22e1 ·
            continue
        if task.unit.first_admission:
            record_batch_base_and_recap_commits(task.unit)                        # 19 · Step 3.2
            if task.unit.full_suite:                                             # 19a ·
                with track_baseline_capture():                                   # 19b ·
                    capture_runner_baseline(task.unit, timeout_minutes=30)         # 19c · Step 1.6
        record_task_branch_and_checkout(task, tree)                              # 23 · Step 3.4
        if task.first_dispatch:
            mark_active_with_breadcrumb_and_claim_eligible_issue_if_accessible(task)
        swarm.assign_one_worker_per_checkout(task, tree.helper_slots, run_task)    # 23a ·
        # 23b · Run cheap checks first. Gate each heavy command on its estimate and current capacity.
        # 23b1 · If the estimate changes, keep edits and release idle resources at a safe checkpoint.
        # Requeue only unstarted work with the revised estimate.


def check_report(report):
    if report.status != "done":                                                  # 26 ·
        return failure_from(report)
    if not dispatcher.verify_evidence_and_diff(report):                           # 27 · Step 5.1
        return failure("unverified")
    if not report.commits or not cat_file_for_each_reported_commit(report):       # 28 ·
        return failure("no-commits")
    if not report.final_chunk:                                                    # 28r ·
        return accepted()                                                         # 28u ·
    while True:
        if not confirm_stops_and_rebase_in_task_order_on_current_pr_tip(report):   # 28r1 ·
            return preserve_checkout_and_hold_integration(report)                 # 28r1a ·
        if not final_checks_and_other_required_fresh_reviews_pass(report):         # 28r2 ·
            return failure("checks-or-review")
        if report.task.changes_personal_harness:
            verdict = dispatch_fresh_harness_reviewer(review_inputs(report))       # 28s ·
            if not covers_final_change(verdict, report):                          # 28t ·
                return failure("missing-harness-review")                          # 28w ·
            if verdict.blocked:
                return failure(verdict.signature, verdict.findings)               # 28x ·
        base, tip = record_integration_base_and_reviewed_commit(report)           # 28y ·
        with exclusive_coordination():
            if either_tip_moved(base, tip):
                invalidate_acceptance_and_reconcile(report)                       # 28y1 ·
                continue
            if not readiness_still_verified(report):
                return preserve_checkout_and_hold_integration(report)             # 28r1a ·
            if not fast_forward_exactly_and_verify_destination(base, tip):         # 28z ·
                return preserve_checkout_and_hold_integration(report)             # 28r1a ·
        return accepted()                                                         # 28u ·


def retry_target(result):
    if result.signature == "missing-harness-review":
        return "review"                                                     # 28f
    return "coder"                                                          # 28g


def run_task(task):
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
            swarm.stop_and_check_descendants(report.agent)             # 24d2 ·
    if lane.tdd or report.status == "Needs-TDD":
        # 24d1 · The model and Git guards apply.
        chunk = make_tdd_chunk(task, max_units=3)                      # 24e · Step 4.1
        # 24g · Innermost layer first, breadth-first; RED is judged by the verifier only.
        report = dispatch_writer_then_red_verifier_then_coder_per_layer(chunk, timeout_minutes=30)  # Step 4
        if report.timed_out:
            swarm.stop_and_check_descendants(report.agent)             # 25c ·
        else:
            preserve_red_or_record_missing_proof(report)                 # 25d · Step 4.4

    preserve_manual_proof_and_red_outside_disposable_checkout(report)          # 25d ·
    return report_to_coordinator_without_waiting_for_siblings(report)


def process_report_in_task_order(task, report):
    while True:
        result = check_report(report)                                    # 26a
        if result.on_hold:
            raise HaltRequired(task)
        if result.accepted:
            # 29 · Step 5.4 · Write pass before the next verdict.
            record_pass_and_advance_once(task, report)
            if report.final_chunk:
                confirm_inactivity_then_request_task_cleanup_and_report_holds(task)  # 29a ·
            return
        # 28v · Send missing or failed checks to the failure procedure.
        load("failure-and-halt")                                         # 28a ·
        record_failed_attempt_and_signature(task, result)                # 28b
        match implement_loop_state(state):                               # 28c
            case "retry":
                hold_overlapping_retries_until_stops_confirmed(task)
                load("debug-standards")
                if retry_target(result) == "review":
                    return retry_review_on_unchanged_diff_after_rechecking_tips(report)
                return queue_retry_after_readiness_checks(task, result.feedback)
            case "stuck":
                mark_blocked_and_chain_abort_dependents(task)            # 28d
                hold_pr_and_descendants_preserving_unrelated_work(task)  # 28e ·
                raise HaltRequired(task)
            case "halt-budget":
                raise HaltRequired(task)


def publish_and_gate(unit):
    load("batch-end-review")                                                 # 31 ·
    # Apply this check before every push, re-push and draft change, including on resume.
    if not authorized_with_current_gates_parent_tips_draft_bases_and_review(unit):  # 31b ·
        raise HaltRequired(unit)                                                 # 31b1 ·
    route = get_push_route()                                                 # 31a · Step 8.1
    if route != "by-hand":
        pushed = push_explicit_refs_in_layer_order_and_record_sha(unit)       # 32 · Step 8.1
        if not pushed:                                                       # 33 ·
            raise HaltRequired(unit)
    while plan_id_leaks_remain(state.batch_base_sha):                          # 33a · Step 8.1
        commit_leak_fixes_and_repush_if_remote(route)

    if unit.is_pr and not unit.queued_layers:                                 # 34 ·
        load("batch-end-pr-branch-record")                                     # 34a ·
        record_unit_branch_and_mark_pr_done(unit)                              # 35 · Step 8.1
    if state.stack.wanted:                                                    # 36 ·
        record_each_task_layer_branch(unit)                                    # 36a ·

    # No PR opens before the gates: the PR is written once, from final evidence.
    if options.quality_gate:                                                    # 40 ·
        risk_tier = rate_branch_and_save_file(unit)                               # 41 · Step 8.2
        gate = call_quality_gate(plan, unit.task_ids, spec=spec or "none",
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
    for change in unit.harness_changes_since_review():                             # 43d
        if not recheck_affected_change(change).accepted:                            # 43e
            raise HaltRequired(unit)                                               # 43f
    split = skip_split_for_no_pr()
    wants_pr = options.pr and route != "by-hand"
    if wants_pr:                                                                # 44 · Step 8.4
        split = split_forced_refactors(unit)
        if split.requires_manual_milestone_number:
            raise HaltRequired(unit)                                            # 44a ·
        if split.plan_changed:
            update_both_diagrams_and_revalidate_or_halt(unit)                   # 44b ·
        if split.moved:
            push_split_branches_or_halt(split)
    new_commits = unit_has_new_commits(unit)
    if route != "by-hand" and new_commits and not split.moved:                  # 45 ·
        pushed = repush_explicit_refs(unit)                                       # 45a ·
        if not pushed:                                                            # 45b ·
            raise HaltRequired(unit)
    if wants_pr:                                                                  # 45c ·
        risk_tier = rate_final_head_and_reconcile_after_deploy_checks(unit)        # 45d ·
    report = write_delivery_report_at_head(unit)                                  # 46 ·
    check_links_and_recapture_stale_proof(report)                                  # 47 ·
    cleanup_and_mark_dead_proof_links(report)                                      # 48 ·
    if wants_pr and proof_changed_since_reconciliation(report):
        reconcile_after_deploy_rows_and_recheck(report)

    prs = []
    if wants_pr:                                                                  # 37 ·
        load("batch-end-pr")                                                      # 37a ·
        if state.stack.wanted:                                                     # 37b ·
            prs = create_and_record_layer_prs_serially_bottom_up(unit)              # 37b1 ·
            if not all_layer_prs_opened(prs):
                raise HaltRequired(unit)
            if not unit.queued_layers:
                link_unit_stack_or_note_failure(prs)                                # 37b2a ·
        else:
            # One PR per split branch when the split moved commits.
            prs = dispatch_pr_creator_and_record_unit_prs(unit, split)              # 37b3 ·
            if not all(pr.opened for pr in prs):
                raise HaltRequired(unit)
        if not unit.queued_layers and is_last_label_in_native_mode(unit):            # 38 ·
            link_cross_unit_stack_or_write_merge_mode(prs)                          # 39 ·
    if prs:
        call_code_review_guide_in_main(prs, risk_tier)                               # 50a ·
    print_package_and_complete_reminders(unit)                                     # 51 · Step 8.4
    if unit.is_last and options.watch and opened_prs_for_run():
        state.phase = "watching"                                                   # 51a ·
        report_ci_outcomes(call_watch_pr(opened_prs_for_run(), options.watch_auto_solve))
    if unit.has_disposable_pr_checkout:
        if accepted_local_and_live_remote_tips_match_and_swarm_confirms_stops(unit):  # 51b ·
            request_independent_pr_checkout_cleanup_retaining_branches(unit)          # 51c ·
        if unit.checkout_retained:
            preserve_and_report_path_branch_and_reason(unit)                           # 51d ·
    if unit.queued_layers:
        return preserve_halted_state_and_queue_until_verified_landing(unit)        # 52 ·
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
