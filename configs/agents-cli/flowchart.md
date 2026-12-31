# AI harness graph

Start at the human action that matches your task. Follow the numbered arrows when a workflow has an execution order. An arrow's source performs the action named on the edge.

## Start with a use case

```mermaid
flowchart LR
    human(("Human")):::start
    human -->|"State the problem and approve the plan"| plan(["Define and plan work"])
    human -->|"Authorize execution and inspect proof"| build(["Implement a plan"])
    human -->|"Supply a PR and inspect pending findings"| review(["Review a pull request"])
    human -->|"Annotate a finding or select a fix"| feedback(["Address feedback"])
    human -->|"Review a draft body or guide"| publish(["Publish evidence"])
    human -->|"Give feedback and approve rule changes"| learn(["Learn from feedback"])
    human -->|"Request an audit or change a harness rule"| maintain(["Maintain the harness"])
    human -->|"Resume tasks or run a standalone operation"| session(["Manage sessions and standalone tools"])
    classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Legend

```mermaid
flowchart LR
    human(("Human")):::start
    useCase(["Use case"])
    skill["Skill"]
    agent[["Agent"]]
    hook{{"Hook program"}}
    artifact[("File or store")]
    system[/"External system or event"/]
    classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

**Glossary**

- **Checkout** is the repository working directory. A linked Git worktree has its own checkout and index.

- **PR** means pull request. A pending PR review holds draft findings until its author submits it.

- **Scratchpad** is storage assigned to a session. A separate review run can own a directory under it. Session artifacts survive compaction. The workflow may leave cleanup unspecified.

- **Scout** is a discovery recorded in the session tasklist.

- **Verdict** is a review report with findings that can be selected for fixes.

Skills send values directly or supply an exact path. The diagrams show the reader or writer pointing at each exchanged file. Section headings below match the overview. [Agent definitions](agents/) · [Skill definitions](skills/)

- [Define and plan work](#define-and-plan-work)

- [Implement a plan](#implement-a-plan)

- [Review a pull request](#review-a-pull-request)

- [Address feedback](#address-feedback)

- [Publish evidence](#publish-evidence)

- [Learn from feedback](#learn-from-feedback)

- [Maintain the harness](#maintain-the-harness)

- [Manage sessions and standalone tools](#manage-sessions-and-standalone-tools)

## Define and plan work

### Approval starts implementation

A spec lives in the checkout as `spec_<slug>.md`. A plan lives there as `plan_<slug>.md`. Specifications carry acceptance criteria and plans carry numbered task headings and test designs. Both can carry open questions and an appendix. The human reviews these working documents in place. An approved plan can also exist only in chat. [Spec authoring](formats/spec/FORMAT.md) · [Plan authoring](formats/plan/FORMAT.md)

The Codex live tasklist is `tasklist.md` under the current session scratchpad, normally `/tmp/agent-cli/codex/<session-id>/scratchpad`. Entries have IDs, categories, status, and dependencies. Claude uses its live task tools. The worktree does not own the live tasklist. Reboot carries pending work into the next session. [Task tracking](skills/tasklist/SKILL.md) · [Reboot](skills/reboot-session/SKILL.md)

```mermaid
flowchart TB
    human(("Human")):::start
    toSpec["to-spec"]
    toPlan["to-plan"]
    specWriter[["spec-writer"]]
    planWriter[["plan-writer"]]
    spec[("spec_#lt;slug#gt;.md")]
    plan[("plan_#lt;slug#gt;.md")]
    implement["implement"]
    tracker["tasklist"]
    tasks[("Live tasklist")]
    human -->|"1. Supplies objective and resolves spec questions"| toSpec
    toSpec -->|"2. Dispatches the approved brief"| specWriter
    specWriter -->|"3. Writes the specification in the checkout"| spec
    human -->|"4. Requests the plan and resolves open questions"| toPlan
    toPlan -->|"5. Dispatches the implementation objective"| planWriter
    planWriter -->|"6. Reads the supplied spec when present"| spec
    planWriter -->|"7. Writes the plan in the checkout"| plan
    human -->|"8. Approves execution with the plan path or chat plan"| implement
    implement -->|"9. Reads the plan when supplied as a file"| plan
    implement -->|"10. Passes approved tasks in dependency order"| tracker
    tracker -->|"11. Writes and updates task state"| tasks
    human -->|"12. Inspects progress and resolves blocked decisions"| tasks
    classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Discovery hands decisions to spec and plan authoring

```mermaid
flowchart TB
    n1["brainstorm-why"]
    n2["interview-for-decisions"]
    n3["brainstorm-how"]
    n4["proof-standards"]
    n5["to-spec"]
    n6["check-spec-and-plan"]
    n7["to-plan"]
    n8["plan-to-issue-tracker"]
    n9["read-plan-tasks"]
    n1 -->|"Interview for the problem and acceptance criteria"| n2
    n3 -->|"Interview for solution trade-offs"| n2
    n1 -->|"Make acceptance criteria verifiable"| n4
    n3 -->|"Define a check for each proposed outcome"| n4
    n5 -->|"Self-review the draft specification"| n6
    n7 -->|"Self-review the draft implementation plan"| n6
    n5 -->|"Define proof for each acceptance criterion"| n4
    n7 -->|"Carry proof into planned checks"| n4
    n8 -->|"Validate dependencies and PR groupings before export"| n9
    n1 -->|"Hand the agreed problem brief to spec drafting when selected"| n5
    n3 -->|"Hand the agreed design decisions to plan drafting when selected"| n7
```

### Design guides explain contracts and required proof

```mermaid
flowchart TB
    n1["design-docs"]
    n2["plan format"]
    n3["doc-sections-standards"]
    n4["task-breakdown"]
    n5["check-spec-and-plan"]
    n6["mermaid-diagrams"]
    n7["test-driven-development"]
    n8["proof-standards"]
    n9["task-status-markers"]
    n10["tech-doc-review"]
    n11["doc-standards"]
    n12["test-standards"]
    n13["correctness-review"]
    n14["check-doc-format"]
    n15["dispatch-and-verify-agent"]
    n16["spec format"]
    n1 -->|"Use the plan template and writing conventions"| n2
    n1 -->|"Define the terms needed to read the design"| n3
    n2 -->|"Prioritize tasks before plan authoring"| n4
    n5 -->|"Show design boundaries and flows under shared diagram rules"| n6
    n5 -->|"Define the terms needed to read planning diagrams"| n3
    n5 -->|"Use the test-first procedure for implementation"| n7
    n5 -->|"Trace checks to scope and acceptance criteria"| n8
    n2 -->|"Use shared living-plan status markers"| n9
    n10 -->|"Define technical terms in the executive summary"| n3
    n1 -->|"Validate design diagrams before sharing"| n6
    n5 -->|"Use ownership and detail-level rules for the draft"| n1
    n5 -->|"Apply prose rules while authoring and reviewing"| n11
    n2 -->|"Keep planned test titles in domain language"| n12
    n5 -->|"Select reliability checks for changes to state and retries"| n13
    n5 -->|"Check prose shape and line lengths before handoff"| n14
    n5 -->|"Route prose work outside the test-first lane"| n15
    n8 -->|"Define executable proof at the caller boundary"| n12
    n1 -->|"Use the template and writing conventions"| n16
```

```mermaid
flowchart TB
    n1["to-spec"]
    n2["check-spec-and-plan"]
    n3["to-plan"]
    n1 -->|"Collect answers and carry open questions"| n2
    n3 -->|"Collect answers and carry open questions"| n2
```

### Specification agents

```mermaid
flowchart TB
    n1["to-spec"]
    n2[["spec-writer"]]
    n3[["spec-editor"]]
    n4[["spec-reviewer"]]
    n5["check-spec-and-plan"]
    n6["spec format"]
    n7["design-docs"]
    n8["doc-sections-standards"]
    n9["proof-standards"]
    n10["code-standards"]
    n11["test-standards"]
    n12["check-doc-format"]
    n1 -->|"Dispatches to draft a specification"| n2
    n1 -->|"Dispatches to revise a specification"| n3
    n1 -->|"Dispatches to judge scope and behavior"| n4
    n5 -->|"Dispatches an independent spec gate"| n4
    n2 -->|"Uses the spec template and authoring rules"| n6
    n2 -->|"Consults a worked example when a section is unclear"| n1
    n2 -->|"Loads document scope and ownership rules"| n7
    n2 -->|"Uses shared glossary conventions"| n8
    n2 -->|"Loads proof criteria when specifying verification"| n9
    n2 -->|"Loads rules for named code shapes"| n10
    n2 -->|"Loads rules for acceptance tests"| n11
    n2 -->|"Checks prose density and structure"| n12
    n3 -->|"Reads naming and editing conventions"| n6
    n3 -->|"Loads length and section rules when relevant"| n7
    n3 -->|"Uses shared glossary conventions"| n8
    n3 -->|"Loads criteria when editing verification"| n9
    n3 -->|"Checks the revised spec"| n12
    n4 -->|"Loads rules when judging code shapes"| n10
    n4 -->|"Loads rules when judging proposed tests"| n11
```

### Planning agents

```mermaid
flowchart TB
    n1["to-plan"]
    n2[["plan-writer"]]
    n3[["plan-editor"]]
    n4[["plan-reviewer"]]
    n5["check-spec-and-plan"]
    n6["plan format"]
    n7["code-standards"]
    n8["test-standards"]
    n9["design-docs"]
    n10["doc-sections-standards"]
    n11["proof-standards"]
    n12["task-breakdown"]
    n13["check-doc-format"]
    n1 -->|"Dispatches to draft a task plan"| n2
    n1 -->|"Dispatches to apply specific revisions"| n3
    n1 -->|"Dispatches to judge traceability and test coverage"| n4
    n5 -->|"Dispatches an independent plan gate"| n4
    n2 -->|"Uses the plan template and authoring rules"| n6
    n2 -->|"Consults a worked example when a section is unclear"| n1
    n2 -->|"Loads rules for proposed code"| n7
    n2 -->|"Loads rules for proposed tests"| n8
    n2 -->|"Loads document scope and ownership rules"| n9
    n2 -->|"Uses shared glossary conventions"| n10
    n2 -->|"Loads criteria when planning proof"| n11
    n2 -->|"Uses ordered and sized task boundaries"| n12
    n2 -->|"Checks the finished plan"| n13
    n3 -->|"Reads rules when editing a plan without a spec"| n6
    n3 -->|"Loads rules when changing document structure"| n9
    n3 -->|"Uses shared glossary conventions"| n10
    n3 -->|"Loads criteria when editing proof"| n11
    n3 -->|"Checks the revised plan"| n13
    n4 -->|"Loads rules when judging proposed code"| n7
    n4 -->|"Loads rules when judging planned tests"| n8
    n4 -->|"Applies PR slicing requirements when judging the plan"| n6
```

## Implement a plan

### Execution leaves commits and inspectable proof

The worktree runner receives eligible tasks, paths, a base commit, and a run identifier directly. A worker receives the task, branch, and worktree path. The runner retains caller-owned worktrees and those with unresolved work, cleanup failures, or outstanding proof files, including proof outside `proofs/`. [Worktree runner](skills/git-worktrees/SKILL.md)

A `proof_<slug>.md` in the checkout records commands, expected and observed behavior, and outcomes. Keep raw receipts in `proofs/` when needed. The delivery report `delivery-report_<slug>.md` gives the human a summary and links the proof after implementation. [Evidence contract](skills/proof-standards/SKILL.md) · [Implementation](skills/implement/SKILL.md)

Before cleanup or retry, `implement` copies returned `proof_<slug>.md` or a legacy `evidence_<slug>.md` or `manual-tests-evidences.md` and its linked proof to the delivery checkout. It rewrites the links for that checkout, reuses identical copies, and assigns `proof_<unit>-<task>-<attempt>.md` to legacy or colliding reports.

If any source or link cannot be verified, the worker checkout stays available and the delivery report records the gap. Downstream evidence validation reads the relevant reports together and preserves the execution commit, date, and outcome of each. [Delivery evidence](skills/implement/SKILL.md#delivery-evidence)

```mermaid
flowchart TB
    implement["implement"]
    planner["read-plan-tasks"]
    runner["git-worktrees"]
    worker[["TDD chain or direct-coder, per task lane"]]
    evidence[("Worker evidence report and linked proof")]
    local[("Delivery checkout copies")]
    report[("delivery-report_#lt;slug#gt;.md")]
    repo[/"Git checkout"/]
    human(("Human"))
    implement -->|"Passes the plan path and receives task dependencies"| planner
    implement -->|"Passes ready tasks, paths, base commit and run identifier"| runner
    runner -->|"Assigns the branch and worktree path for eligible batches"| worker
    worker -->|"Commits each verified task"| repo
    worker -->|"Returns the relative paths of manual verification"| evidence
    implement -->|"Reads reported evidence on every return"| evidence
    implement -->|"Copies proof before cleanup and preserves execution metadata"| local
    implement -->|"Validates the relevant reports together"| local
    implement -->|"Writes the delivery report after verification"| report
    human -->|"Reads the result and evidence locations"| report
```

### Implementation reads task dependencies and coordinates delivery

```mermaid
flowchart TB
    n1["implement"]
    n2["tasklist"]
    n3["read-plan-tasks"]
    n4["proof-standards"]
    n5["watch-pr"]
    n6["create-pr"]
    n7["quality-gate"]
    n8["git-worktrees"]
    n9["task-status-markers"]
    n10["commit-standards"]
    n11["measure-code-changes"]
    n12["metrics-review"]
    n13["debug-standards"]
    n14["gh-cli-usage"]
    n1 -->|"Seed and track plan tasks in execution order"| n2
    n1 -->|"Verify task and PR graphs and route planned tests"| n3
    n1 -->|"Collect proof for the delivery report"| n4
    n1 -->|"Monitor the last pushed PR after the batch"| n5
    n1 -->|"Resolve the ticket and reuse the PR body contract"| n6
    n1 -->|"Run the batch-end review"| n7
    n1 -->|"Run independent eligible tasks in isolation"| n8
    n1 -->|"Write task and PR progress in the plan"| n9
    n1 -->|"Commit and push using the shared Git rules"| n10
    n1 -->|"Prepare the local metrics tools for coder tasks"| n11
    n1 -->|"Give the review leg any claimed exceptions"| n12
    n1 -->|"Diagnose failed work before retrying"| n13
    n1 -->|"Update an existing PR body and verify the write"| n14
```

### Implementation agents

The `refactor` agent also names a `refactor` skill. Its corresponding skill entrypoint is absent from the [versioned skills](skills/).

```mermaid
flowchart TB
    n1["implement"]
    n2[["tdd-green-coder"]]
    n3[["direct-coder"]]
    n4[["repo-green-runner"]]
    n5["address-pr-comments"]
    n6["dispatch-and-verify-agent"]
    n14["swarm"]
    n7["address-verdicts"]
    n8[["refactor"]]
    n9["quality-gate"]
    n10["debug-standards"]
    n11["commit-standards"]
    n12[["tdd-test-writer"]]
    n13[["tdd-red-verifier"]]
    n1 -->|"Starts the TDD chain for tasks with planned tests"| n12
    n1 -->|"Dispatches prose and nonbehavioral changes"| n3
    n1 -->|"Dispatches baseline and end-of-batch suite checks"| n4
    n5 -->|"Dispatches optional suite verification"| n4
    n1 -->|"Coordinates workers on independent tasks"| n14
    n14 -->|"Dispatches and verifies each assignment"| n6
    n6 -->|"Routes testable tasklist changes to the TDD chain"| n12
    n6 -->|"Routes documentation and nonbehavioral changes"| n3
    n7 -->|"Starts the TDD chain for selected behavior fixes"| n12
    n7 -->|"Dispatches selected prose fixes"| n3
    n7 -->|"Dispatches behavior-preserving fixes"| n8
    n9 -->|"Starts the TDD chain for planned-test and executable harness fixes"| n12
    n12 -->|"Caller then dispatches the RED proof and RED commit"| n13
    n13 -->|"Caller then dispatches the GREEN step after the RED commit"| n2
    n9 -->|"Dispatches prose-only harness fixes"| n3
    n4 -->|"Loads failure diagnosis before fixing suite regressions"| n10
    n8 -->|"Loads rules for committing verified refactors"| n11
```

### Implementation standards

```mermaid
flowchart TB
    n1[["tdd-green-coder"]]
    n2["test-driven-development"]
    n3["test-standards"]
    n4["code-standards"]
    n5["doc-standards"]
    n6["commit-standards"]
    n7["debug-standards"]
    n8[["Explore"]]
    n9[["direct-coder"]]
    n10[["comment-gatekeeper"]]
    n11["code-comment-standards"]
    n12["logging-standards"]
    n1 -->|"Claude preloads the test-first workflow"| n2
    n1 -->|"Loads before writing the first test"| n3
    n1 -->|"Loads before editing production code"| n4
    n1 -->|"Loads before editing Markdown"| n5
    n1 -->|"Loads before editing comments or docstrings"| n11
    n1 -->|"Loads before editing logs"| n12
    n1 -->|"Loads at the commit phase"| n6
    n1 -->|"Loads for an unexpected test failure"| n7
    n1 -->|"Can dispatch read-only searches"| n8
    n9 -->|"Loads before editing Markdown"| n5
    n9 -->|"Loads before editing comments or docstrings"| n11
    n9 -->|"Loads before editing logs"| n12
    n9 -->|"Loads before changing executable code"| n4
    n9 -->|"Loads before the first commit"| n6
    n1 -->|"Gates a staged diff that adds comments before committing"| n10
    n9 -->|"Gates a staged diff that adds comments before committing"| n10
    n10 -->|"Reads the eight allowed comment kinds"| n11
```

Before a commit that adds a code comment or docstring, each coder dispatches `comment-gatekeeper`. The read-only agent checks `git diff --cached` against the [code-comment-standards](skills/code-comment-standards/SKILL.md) keep-list.

It returns `BLOCK` if it cannot complete the check or any addition fails. Otherwise it returns `ALLOW`. `implement` dispatches nothing here. [Comment gate](skills/implement/references/comment-gate.md)

### Claude stop checks

Both clients check whether a verified standalone run qualifies for one continuation. Native goals keep control. The tmux hook still signals when Codex needs attention.

[Claude](settings.json) runs the coverage hook through `run-session-stop-checks.py` on Stop. In [Codex](codex/hooks.json), run [the same coverage check](scripts/check-spec-and-plan.py) from `configs/agents-cli`.

```sh
scripts/check-spec-and-plan.py coverage <plan> [<spec>]
```

```mermaid
flowchart TB
    n1[/"Claude UserPromptSubmit"/]
    n2{{"build-implement-invocation-marker.py"}}
    n3{{"check-unfinished-implement-units.py"}}
    n4[/"Claude Stop"/]
    n5{{"run-session-stop-checks.py"}}
    n6{{"check-agent-contracts-before-stop.py"}}
    n7["agent-standards"]
    n8["implement"]
    n9{{"check-spec-and-plan-coverage.py"}}
    n10["check-spec-and-plan"]
    n11{{"check-script-references-before-stop.py"}}
    n12{{"check-rename-references.py"}}
    n13{{"post-tmux-attention-notification.py"}}
    n1 -->|"Records user intent to start an implementation batch"| n2
    n2 -->|"Lets the stop gate identify an active batch"| n3
    n4 -->|"Runs gates in sequence before the done notification"| n5
    n5 -->|"Checks changed agent definitions at handoff"| n6
    n6 -->|"Validates definitions against the agent contract"| n7
    n5 -->|"Checks for unfinished implementation work"| n3
    n3 -->|"Reads task and review eligibility"| n8
    n5 -->|"Rechecks authority before continuing"| n14{{"supervise-execution.py"}}
    n5 -->|"Checks spec and plan coverage at handoff"| n9
    n9 -->|"Invokes coverage with the plan and optional spec"| n10
    n5 -->|"Blocks handoff when a script move left a broken reference"| n11
    n11 -->|"Checks script paths for dangling references"| n12
    n5 -->|"Notifies after gates pass and implementation and background work are idle"| n13
```

### One continuation for verified work

```mermaid
flowchart TB
    n1[/"Claude Stop after the other checks"/]
    n2[/"Codex Stop"/]
    n3{{"supervise-execution.py"}}
    n4{"Approved revision and supervised run?"}
    n5["Leave unrelated work alone"]
    n6{"Native goal?"}
    n7["Leave recovery to the client"]
    n8{"Verified authority, work and reply channel?"}
    n9["Explain the hold on this operation"]
    n10{"Reserved this step and rechecked authority?"}
    n11["Request one continuation in this session"]
    n1 --> n3
    n2 --> n3
    n3 --> n4
    n4 -->|"No"| n5
    n4 -->|"Yes"| n6
    n6 -->|"Yes"| n7
    n6 -->|"No"| n8
    n8 -->|"Unknown or no"| n9
    n8 -->|"Yes"| n10
    n10 -->|"No"| n9
    n10 -->|"Yes"| n11
```

## Review a pull request

### Pinned review input becomes a pending GitHub review

The review context directory belongs to the run. `prepare-review-context` publishes `context.json` after writing the pinned diff and changed-path inputs. The JSON records the repository, base, start and reviewed commit, and artifact paths.

Reviewers receive the directory path and read it after publication. `quality-gate` places leg outputs under the run directory and assembles a `review_quality-gate_<branch>_<timestamp>.md` in the checkout. Standalone callers can supply a different verdict path. [Context contract](internal-skills/prepare-review-context/SKILL.md) · [Quality gate](skills/quality-gate/SKILL.md)

```mermaid
flowchart TB
    human(("Human")):::start
    review["pr-review"]
    gate["quality-gate"]
    prep["prepare-review-context"]
    ctx[("Run context directory")]
    judge[["reviewer"]]
    legs[("Review-leg verdict files")]
    merged[("review_quality-gate_#lt;branch#gt;_#lt;timestamp#gt;.md")]
    stage["pending-pr-review"]
    draft[("Pending GitHub review")]
    gh[/"GitHub"/]
    human -->|"1. Supplies the PR URL"| review
    review -->|"2. Passes the pinned comparison and review mode"| gate
    gate -->|"3. Passes the comparison, supplied inputs and context path"| prep
    prep -->|"4. Writes reusable inputs once"| ctx
    judge -->|"5. Reads the passed context path"| ctx
    judge -->|"6. Writes the assigned verdict path"| legs
    gate -->|"7. Reads and deduplicates review findings"| legs
    gate -->|"8. Writes the merged verdict in the checkout"| merged
    review -->|"9. Reads selected findings and maps them to anchors"| merged
    review -->|"10. Passes the selected findings and review identity"| stage
    stage -->|"11. Stages draft findings"| draft
    human -->|"12. Reads and annotates the pending findings"| draft
    human -->|"13. Submits the ready review"| gh
    classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### PR review prepares intent and stages the checked findings

`collect-review-intent` receives the caller's manifest and a fresh intent directory. It writes `pr.md`, `parent-<n>.md`, `ticket-<KEY>.md` and source receipts there. Review passes can reuse this directory without refetching. [Intent collection](internal-skills/collect-review-intent/SKILL.md)

```mermaid
flowchart TB
    n1["pr-review"]
    n2["collect-review-intent"]
    n3["rate-change-risk"]
    n4["code-review-guide"]
    n5["quality-gate"]
    n6["pending-pr-review"]
    n7["proof-review"]
    n8["pr-proof-section"]
    n9["doc-sections-standards"]
    n10["create-pr"]
    n1 -->|"Fetch the PR, parent and ticket intent"| n2
    n1 -->|"Rate the pinned diff before choosing proof and reading depth"| n3
    n1 -->|"Render the guide from the pinned evidence"| n4
    n1 -->|"Review the pinned range in report-only mode"| n5
    n1 -->|"Stage findings and verify the pending review"| n6
    n1 -->|"Fill eligible evidence gaps locally"| n7
    n4 -->|"Render the evidence section consistently"| n8
    n4 -->|"Fetch intent when running standalone"| n2
    n4 -->|"Explain acronyms the reader needs"| n9
    n4 -->|"Set the size of the reading list"| n3
    n4 -->|"Use the proof sources already resolved for the authored PR"| n10
    n4 -->|"Reuse the PR lock for a standalone publication"| n1
```

### Quality gate shares one evidence bundle across review legs

```mermaid
flowchart TB
    n1["quality-gate"]
    n2["prepare-review-context"]
    n3["collect-review-intent"]
    n4["rate-change-risk"]
    n5["proof-review"]
    n6["pr-review"]
    n7["measure-code-changes"]
    n8["scout-review"]
    n9["check-doc-format"]
    n10["task-standards"]
    n11["parse-ai-markers"]
    n12["address-verdicts"]
    n13["gh-cli-usage"]
    n1 -->|"Pin the range, diff and shared inputs"| n2
    n1 -->|"Fetch PR and ticket text when absent"| n3
    n1 -->|"Select proof depth and run count from the pinned diff"| n4
    n1 -->|"Collect baseline and final receipts once"| n5
    n1 -->|"Reuse PR checkpoint and local fallback rules"| n6
    n1 -->|"Share source and coupling measurements"| n7
    n1 -->|"Snapshot and settle pending Scout discoveries"| n8
    n1 -->|"Check the merged findings for formatting violations"| n9
    n1 -->|"Assign severity and record newly discovered Scouts"| n10
    n1 -->|"Write actionable marks using the shared grammar"| n11
    n1 -->|"Apply the marked findings and required planned tests"| n12
    n1 -->|"Refresh the PR body through the verified REST write"| n13
```

### Quality gate routes findings to independent review legs

```mermaid
flowchart TB
    n1["quality-gate"]
    n2["correctness-review"]
    n3["testing-review"]
    n4["security-review"]
    n5["docs-review"]
    n6["refactor-check"]
    n7["metrics-review"]
    n8["agents-md-review"]
    n9["compare-plan-and-tests"]
    n10["record-learning"]
    n11["code-standards"]
    n12["test-standards"]
    n13["review-fix-diff"]
    n14["validate-review-report"]
    n1 -->|"Check logic against the pinned behavior and intent"| n2
    n1 -->|"Find coverage and assertion gaps"| n3
    n1 -->|"Check changed trust boundaries"| n4
    n1 -->|"Check docs and logs against behavior"| n5
    n1 -->|"Find behavior-preserving simplifications"| n6
    n1 -->|"Review metrics and proposed exceptions"| n7
    n1 -->|"Check repository instruction changes and compliance"| n8
    n1 -->|"Find missing and unplanned tests for a resolved plan"| n9
    n1 -->|"Save learning from applied findings"| n10
    n1 -->|"Judge proposed code fixes against the applicable standards"| n11
    n1 -->|"Judge proposed test fixes against the applicable standards"| n12
    n1 -->|"Use the common report-only reviewer boundary"| n13
    n1 -->|"Passes merged findings to check format"| n14
```

### Review legs reuse pinned context and the verdict contract

```mermaid
flowchart TB
    n1["correctness-review"]
    n2["prepare-review-context"]
    n3["code-standards"]
    n4["security-review"]
    n5["testing-review"]
    n6["test-standards"]
    n7["docs-review"]
    n8["doc-standards"]
    n9["compare-plan-and-tests"]
    n10["read-plan-tasks"]
    n11["scout-review"]
    n12["agents-md-review"]
    n13["write-review-report"]
    n14["agents-md-standards"]
    n15["dispatch-and-verify-agent"]
    n16["tasklist"]
    n1 -->|"Review the same pinned diff and evidence"| n2
    n1 -->|"Apply the relevant code rules to logic findings"| n3
    n4 -->|"Apply code rules for changed trust boundaries"| n3
    n5 -->|"Apply code rules to test source"| n3
    n5 -->|"Judge behavioral coverage and assertions"| n6
    n7 -->|"Check proposed code changes against coding rules"| n3
    n7 -->|"Apply prose rules to changed documentation"| n8
    n5 -->|"Review the tests in the pinned comparison"| n2
    n4 -->|"Review the trust boundaries in the pinned comparison"| n2
    n7 -->|"Review docs and logs against the pinned code"| n2
    n9 -->|"Pin the diff when called standalone"| n2
    n9 -->|"Read test declarations for the selected tasks"| n10
    n11 -->|"Review pending discoveries against the pinned diff"| n2
    n12 -->|"Pin the reviewed diff and instruction inputs"| n2
    n12 -->|"Write findings in the common verdict format"| n13
    n12 -->|"Audit changed instructions against the authoring rubric"| n14
    n9 -->|"Use a fresh reviewer to avoid self-review bias"| n15
    n11 -->|"Find the live tasklist when reviewing standalone"| n16
    n11 -->|"Write findings in the common verdict format"| n13
```

```mermaid
flowchart TB
    n1["correctness-review"]
    n2["validate-review-report"]
    n3["docs-review"]
    n4["security-review"]
    n5["testing-review"]
    n6["agents-md-review"]
    n1 -->|"Passes the written verdict for diagnostics"| n2
    n3 -->|"Passes the written verdict for diagnostics"| n2
    n4 -->|"Passes the written verdict for diagnostics"| n2
    n5 -->|"Passes the written verdict for diagnostics"| n2
    n6 -->|"Passes the written verdict for diagnostics"| n2
```

### Proof and metrics review share measurements and verdict preparation

```mermaid
flowchart TB
    n1["refactor-check"]
    n2["prepare-review-context"]
    n3["write-review-report"]
    n4["measure-code-changes"]
    n5["metrics-review"]
    n6["proof-review"]
    n7["rate-change-risk"]
    n8["proof-standards"]
    n9["check-doc-format"]
    n10["doc-sections-standards"]
    n11["doc-standards"]
    n1 -->|"Explain simplifications against a pinned diff"| n2
    n1 -->|"Write the supported simplifications as a verdict"| n3
    n1 -->|"Use measurements to target complex code"| n4
    n5 -->|"Share metrics receipts, or collect them standalone"| n4
    n5 -->|"Record supported findings in the common format"| n3
    n6 -->|"Bind evidence to the compared commit"| n2
    n6 -->|"Set the proof requirements from the risk tier"| n7
    n6 -->|"Judge the claimed proof against the shared rules"| n8
    n2 -->|"Prepare comment format results once for reviewers"| n9
    n2 -->|"Share pinned inputs for verdict preparation"| n3
    n3 -->|"Define terms needed to read the findings"| n10
    n3 -->|"Write concise, usable findings"| n11
```

### Context and proof use the PR review fallback for missing evidence

```mermaid
flowchart TB
    n1["prepare-review-context"]
    n2["proof-review"]
    n3["pr-review"]
    n4["write-review-report"]
    n5["docs-review"]
    n6["quality-gate"]
    n7["measure-code-changes"]
    n8["metrics-review"]
    n9["address-verdicts"]
    n10["refactor-check"]
    n11["code-comment-standards"]
    n12["logging-standards"]
    n1 -->|"Collect baselines before dispatching review legs"| n2
    n1 -->|"Limit local PR checks to the fallback route"| n3
    n4 -->|"Report formatting defects in comments retained by the review"| n5
    n4 -->|"Identify comments outside the keep-list"| n11
    n5 -->|"Check changed comments and docstrings against the keep-list"| n11
    n5 -->|"Check the diagnostic value of changed logs"| n12
    n2 -->|"Use its resource and concurrency limits on shared checks"| n6
    n2 -->|"Pass remaining proof gaps to targeted local checks"| n3
    n7 -->|"Leave repository validation to the shared proof run"| n2
    n8 -->|"Apply selected findings through the shared verdict route"| n9
    n10 -->|"Apply selected simplifications through the shared verdict route"| n9
```

### Review agents

```mermaid
flowchart TB
    n1["quality-gate"]
    n2[["reviewer"]]
    n3[["test-reviewer"]]
    n4["compare-plan-and-tests"]
    n5["metrics-review"]
    n6["refactor-check"]
    n7["scout-review"]
    n8["address-pr-comments"]
    n9["address-verdicts"]
    n10["prepare-review-context"]
    n11["write-review-report"]
    n12["measure-code-changes"]
    n13[["Explore"]]
    n1 -->|"Dispatches independent review and merge judgments"| n2
    n1 -->|"Dispatches a planned-test presence check"| n3
    n4 -->|"Dispatches a focused plan-to-suite comparison"| n3
    n5 -->|"Dispatches to judge branch metrics"| n2
    n6 -->|"Dispatches to judge simplification candidates"| n2
    n7 -->|"Dispatches to judge pending discoveries"| n2
    n8 -->|"Dispatches to judge threads, fixes and replies"| n2
    n9 -->|"Dispatches to verify selected fixes"| n2
    n2 -->|"Uses the supplied pinned comparison"| n10
    n2 -->|"Uses the shared verdict format"| n11
    n12 -->|"Dispatches to identify undocumented measuring tools"| n13
```

### Standalone review skills dispatch a fresh reviewer

Standalone `agents-md-review` checks the pinned comparison and writes its verdict in the invoking session. [Repository instruction review](skills/agents-md-review/SKILL.md)

```mermaid
flowchart TB
    n1["correctness-review"]
    n2[["reviewer"]]
    n3["testing-review"]
    n4["security-review"]
    n5["docs-review"]
    n6["proof-review"]
    n1 -->|"Dispatches to judge runtime behavior against intent"| n2
    n3 -->|"Dispatches to judge test coverage and assertions"| n2
    n4 -->|"Dispatches to inspect trust boundaries and authorization"| n2
    n5 -->|"Dispatches to judge accuracy and diagnostic value"| n2
    n6 -->|"Dispatches to judge the prepared proof against risk"| n2
```

### Agent-local checks

The three fixer permissions use inline commands in their agent definitions. The reviewer write gate restricts outputs to verdicts, inferred layer maps, and scratch files. [Agent definitions](agents/)

```mermaid
flowchart TB
    n1[["reviewer"]]
    n2{{"check-reviewer-writes.py"}}
    n3[["plan-reviewer"]]
    n4[["spec-reviewer"]]
    n5[["test-reviewer"]]
    n6[["performance-check-auditor"]]
    n12[["mermaid-fixer"]]
    n13["mmdc"]
    n14[["markdown-standards-fixer"]]
    n15["doc-standards"]
    n16[["comment-format-fixer"]]
    n17["code-comment-standards"]
    n1 -->|"Gates Write, Edit and Bash at PreToolUse"| n2
    n3 -->|"Gates Write, Edit and Bash at PreToolUse"| n2
    n4 -->|"Gates Write, Edit and Bash at PreToolUse"| n2
    n5 -->|"Gates Write, Edit and Bash at PreToolUse"| n2
    n6 -->|"Gates Write, Edit and Bash at PreToolUse"| n2
    n12 -->|"Claude Bash PreToolUse allows rendering"| n13
    n14 -->|"Claude Bash PreToolUse allows the Markdown format checkers"| n15
    n16 -->|"Claude Bash PreToolUse allows the comment checker"| n17
```

The TDD chain's commit gate runs for both agents that commit: `tdd-red-verifier` makes the RED commit and `tdd-green-coder` the GREEN commit. `tdd-test-writer` commits nothing and declares no hooks.

```mermaid
flowchart TB
    n7[["tdd-green-coder"]]
    n8{{"run-committed-hook.py"}}
    n17[["tdd-red-verifier"]]
    n9[/"Codex Bash PreToolUse"/]
    n10{{"check-tdd-green-coder-commit-evidence.py"}}
    n11{{"check-tdd-green-coder-report-files.py"}}
    n7 -->|"Claude Bash PreToolUse and Stop run committed checks"| n8
    n17 -->|"Claude Bash PreToolUse runs the committed commit gate"| n8
    n9 -->|"Runs the commit gate scoped to tdd-green-coder"| n8
    n8 -->|"Uses the committed gate to verify test-cycle stamps at commit"| n10
    n8 -->|"On Claude Stop, verifies evidence file placement and reporting"| n11
```

## Address feedback

### Pending marks become verified edits and learning receipts

The [marker parser](skills/parse-ai-markers/SKILL.md) reads [AI markers](formats/ai-marker.md). Only an explicit removal request authorizes deletion.

The [pending marker workflow](skills/address-ai-comments/references/pending-review.md) uses the original staged body and comment ID to separate human annotations from instructions already present in the review.

The persistent local learning store keeps `draft-feedback/<digest>.json` before the GitHub write. Completed records go to dated `YYYY-MM-DD.jsonl` files under `skills/improve-from-user/learning-store/`. The record includes the PR, review and comment identity, reviewed commit, original finding, exact human words, and intended result.

Completion is a separate, verified outcome and allows the learning reader to retrieve the resolution. A retry reconciles the stored preimage and intended result with the live draft. [Outcome contract](skills/record-learning/SKILL.md)

```mermaid
flowchart TB
    human(("Human")):::start
    draft[("Pending GitHub finding")]
    addr["address-ai-comments"]
    parse["parse-ai-markers"]
    capture["record-learning"]
    receipt[("Persistent learning store")]
    edit["pending-pr-review"]
    gh[/"GitHub"/]
    human -->|"1. Adds a note, question or explicit action"| draft
    human -->|"2. Passes the PR URL to process marks"| addr
    addr -->|"3. Reads draft and staged baseline by identity"| draft
    addr -->|"4. Passes marked text and provenance, receives parsed markers"| parse
    addr -->|"5. Passes intended edit and exact human feedback before mutation"| capture
    capture -->|"6. Writes pending capture and returns receipt"| receipt
    addr -->|"7. Passes guarded edit or explicit removal with expected body"| edit
    edit -->|"8. Updates the draft and verifies the result by readback"| draft
    addr -->|"9. Passes verified result to complete the receipt"| capture
    human -->|"10. Submits the updated review"| gh
    classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Selected verdict findings become verified fixes

Review verdict files default to `review_<skill>_<branch>_<timestamp>.md` in the checkout. Caller-owned paths can also point into a scratch directory. Standard findings use a numbered heading with rank and location plus a priority tag, summary, suggestion, and trade-off.

Posted threads carry provenance, source links, and quoted history. Planned-test findings carry their own test details. The applicable mark, pending verification evidence, and final outcome can be added in place. [Report writer](skills/write-review-report/SKILL.md) · [Report validator](skills/validate-review-report/SKILL.md) · [Address findings](skills/address-verdicts/SKILL.md)

A fresh LLM judge always checks the findings and fixes, even when the user declines every optional review. For posted threads, `address-pr-comments` sends selected findings to `address-verdicts` and owns the joint check of fixes and replies.

At preflight, the user can choose [optional reviews](internal-skills/review-fix-diff/SKILL.md#review-choices) of behavior, tests and code structure independently. Each defaults to No. Reviewers report findings only. The user can select additional fixes separately.

```mermaid
flowchart TB
    human(("Human")):::start
    threads["address-pr-comments"]
    verdict[("review_*.md")]
    apply["address-verdicts"]
    judge[["reviewer"]]
    batch["review-fix-diff"]
    outcomes["record-learning"]
    git[/"Git checkout"/]
    human -->|"1. Adds selection with an AI marker"| verdict
    threads -->|"2. Writes posted history outside local selection syntax"| verdict
    threads -->|"3. Passes the exact verdict path and selected IDs"| apply
    human -->|"4. Invokes with the verdict path or marked selection"| apply
    apply -->|"5. Reads findings and updates verification and outcome"| verdict
    apply -->|"6a. In standalone runs, sends the original finding, commit and proof"| judge
    threads -->|"6b. For posted threads, sends all fixes and draft replies together"| judge
    judge -->|"7. Checks the fixes against the original findings"| git
    threads -->|"8a. After pushing, passes the range for selected reviews only"| batch
    apply -->|"8b. In standalone runs, passes the range for selected reviews only"| batch
    batch -->|"9. Writes report-only findings for selection"| verdict
    apply -->|"10. Passes finalized finding and proof for learning"| outcomes
    classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Review markers feed local edits, draft changes and durable learning

`select-review-threads` saves the full paginated GraphQL response in `gql.json` and writes `eligible.json` with filtered, ordered histories. `address-pr-comments` reads the selection from the same run directory. A changed PR head requires a fresh selection. [Thread selection](skills/select-review-threads/SKILL.md)

```mermaid
flowchart TB
    n1["address-ai-comments"]
    n2["parse-ai-markers"]
    n3["pending-pr-review"]
    n4["record-learning"]
    n5["review-fix-diff"]
    n6["address-pr-comments"]
    n7["select-review-threads"]
    n8["prepare-review-context"]
    n9["address-verdicts"]
    n10["gh-cli-usage"]
    n11["commit-standards"]
    n12["task-status-markers"]
    n13["validate-review-report"]
    n14["tasklist"]
    n15["task-standards"]
    n16["watch-pr"]
    n1 -->|"Read notes, questions and instructions"| n2
    n1 -->|"Read or edit only the pending review"| n3
    n1 -->|"Save human feedback before editing the draft"| n4
    n1 -->|"Run only the selected reviews of local changes"| n5
    n6 -->|"Select eligible threads with their full history"| n7
    n6 -->|"Pin the comparison before judging findings"| n8
    n6 -->|"Read the marks that choose the fixes"| n2
    n6 -->|"Save findings and their outcomes for learning"| n4
    n6 -->|"Apply the selected fixes"| n9
    n6 -->|"Run only the selected reviews after pushing fixes"| n5
    n6 -->|"Use the verified GitHub thread operations"| n10
    n6 -->|"Commit and push the fixes using the shared rules"| n11
    n9 -->|"Select marked findings using the shared grammar"| n2
    n9 -->|"Save applied and skipped outcomes for learning"| n4
    n9 -->|"Mark finding progress using the shared Done convention"| n12
    n9 -->|"Commit each applied fix using the shared rules"| n11
    n9 -->|"Run only the selected reviews of standalone fixes"| n5
    n3 -->|"Validate the finding structure before staging"| n13
    n9 -->|"Updates selected task work"| n14
    n9 -->|"Routes discoveries to session tasks"| n15
    n16 -->|"Passes snapshot and trust inputs for eligibility"| n7
    n6 -->|"Reuses selected histories and provenance for the pinned head"| n7
    n6 -->|"Resolves marker decisions without writing"| n4
    n1 -->|"Resolves marker decisions without writing"| n4
```

### Selected reviewers report findings about the fixes

```mermaid
flowchart TB
    n1["review-fix-diff"]
    n2["prepare-review-context"]
    n3["correctness-review"]
    n4["testing-review"]
    n5["refactor-check"]
    n6[("Review reports")]
    n7["watch-pr"]
    n8["select-review-threads"]
    n9["address-pr-comments"]
    n10["commit-standards"]
    n11["address-verdicts"]
    n12["implement"]
    n13["pr-review"]
    n1 -->|"Pin the comparison that contains the fixes"| n2
    n1 -->|"If selected, check for bugs and regressions"| n3
    n1 -->|"If selected, check coverage and assertions"| n4
    n1 -->|"If selected, find ways to simplify the code"| n5
    n1 -->|"Read the selected reviewers' reports and merge duplicate findings"| n6
    n7 -->|"Identify eligible threads while polling a PR"| n8
    n7 -->|"Hand off eligible threads for auto-solve"| n9
    n7 -->|"Push check fixes with the prescribed Git route"| n10
    n11 -->|"Read findings the user selects for a separate fix run"| n6
    n9 -->|"Resume monitoring after the last push when requested"| n7
    n7 -->|"Pass the verified deployment run to the after-deploy workflow"| n12
    n8 -->|"Recognize the staged review signature"| n13
```

### Outcome records preserve developer intent for later learning

```mermaid
flowchart TB
    n1["record-learning"]
    n2["parse-ai-markers"]
    n3["improve-from-user"]
    n5["address-verdicts"]
    n6["proof-review"]
    n7["write-review-report"]
    n8["code-standards"]
    n9["test-standards"]
    n10["check-spec-and-plan"]
    n1 -->|"Interpret the developer mark consistently"| n2
    n3 -->|"Sync completed reviews before reading the batch learning window"| n1
    n5 -->|"Collect validation receipts against the applied fix"| n6
    n3 -->|"Send reviewer-missed defects to the verdict authoring rules"| n7
    n3 -->|"Route approved code patterns to coding standards"| n8
    n3 -->|"Route approved testing strategies to test standards"| n9
    n3 -->|"Route approved spec and plan workflow lessons to the shared procedure"| n10
```

## Publish evidence

### One evidence fragment feeds both GitHub publishers

`pr-proof-section` accepts the pinned diff, risk, proof, and output path. It writes the PT-BR `Evidências` Markdown fragment and reports validation results. The caller chooses the local fragment path and owns its cleanup. The published PR description or review guide owns the remote copy. [Evidence renderer](skills/pr-proof-section/SKILL.md) · [PR body](skills/create-pr/SKILL.md) · [Review guide](skills/code-review-guide/SKILL.md)

```mermaid
flowchart TB
    proof[("proof_#lt;slug#gt;.md")]
    formatter["pr-proof-section"]
    fragment[("Evidências Markdown fragment")]
    create["create-pr"]
    guide["code-review-guide"]
    gate["quality-gate"]
    github[/"GitHub"/]
    human(("Human"))
    formatter -->|"Reads the supplied manual proof"| proof
    create -->|"Passes pinned comparison, proof, risk and output path"| formatter
    guide -->|"Passes pinned comparison, proof, risk and output path"| formatter
    gate -->|"Passes pinned inputs for an evidence-only refresh"| formatter
    formatter -->|"Writes the verified fragment to the caller path"| fragment
    create -->|"Reads the verified fragment for the PR body"| fragment
    guide -->|"Reads the verified fragment for the guide"| fragment
    create -->|"Publishes the PR description when authorized"| github
    guide -->|"Publishes the reading guide when authorized"| github
    human -->|"Reviews the draft or published text"| github
```

### PR publishing shares proof, risk and GitHub operations

```mermaid
flowchart TB
    n1["create-pr"]
    n2["pr-proof-section"]
    n3["gh-cli-usage"]
    n4["rate-change-risk"]
    n5["read-plan-tasks"]
    n6["proof-standards"]
    n7["commit-standards"]
    n8["quality-gate"]
    n9["write-review-report"]
    n1 -->|"Use the shared PR evidence section"| n2
    n1 -->|"Update the body through the verified GitHub route"| n3
    n1 -->|"Size the reading and proof sections from the diff"| n4
    n1 -->|"Read the plan scope relevant to the PR"| n5
    n1 -->|"Show evidence that establishes the change worked"| n6
    n1 -->|"Apply the shared Git conventions before publishing"| n7
    n2 -->|"Use the shared proof content and success rules"| n6
    n2 -->|"Render the supplied rating with the evidence"| n4
    n1 -->|"Render the verified review stamp"| n8
    n2 -->|"Read the Human attention findings for the file guide"| n9
```

### Document and diagram tooling shares presentation rules

```mermaid
flowchart TB
    n1["render-reader-artifact"]
    n2["markdown-to-google-docs"]
    n3["check-doc-format"]
    n4["doc-standards"]
    n5["mermaid-diagrams"]
    n6["doc-sections-standards"]
    n7["docs-review"]
    n8["design-docs"]
    n9["code-comment-standards"]
    n10["logging-standards"]
    n11["code-standards"]
    n1 -->|"Publish Markdown when the chosen format is Google Docs"| n2
    n1 -->|"Check the density of converted HTML"| n3
    n1 -->|"Apply authoring constraints to the output"| n4
    n1 -->|"Split dense diagrams into smaller charts"| n5
    n4 -->|"Select and order terms for reader-facing docs"| n6
    n4 -->|"Measure Markdown formatting violations"| n3
    n4 -->|"Apply the keep-list to comments and docstrings"| n9
    n4 -->|"Use logging rules for logs and progress reports"| n10
    n11 -->|"Apply the keep-list to comments and docstrings"| n9
    n11 -->|"Choose logging, tracing and progress details"| n10
    n9 -->|"Explain unfamiliar terms and cite sources"| n4
    n10 -->|"Explain project terms"| n4
    n10 -->|"Apply runtime message rules"| n11
    n9 -->|"Check changed comments at batch end"| n7
    n8 -->|"Apply comment rules to code examples"| n9
    n5 -->|"Define the terms needed to read the charts"| n6
    n4 -->|"Select the template and ownership rules for a full design document"| n8
```

### Pull request agents

```mermaid
flowchart TB
    n1["implement"]
    n2[["pr-creator"]]
    n3["create-pr"]
    n4[["changes-gatherer"]]
    n5[["pr-writer"]]
    n6[["pr-finalizer"]]
    n7["doc-standards"]
    n8["pr-proof-section"]
    n9["rate-change-risk"]
    n10[["mermaid-fixer"]]
    n1 -->|"Request the checked draft once"| n2
    n1 -->|"Record intent before the first authorized write"| n3
    n1 -->|"Check each repeat, including resume"| n11{{"reconcile-publication.py"}}
    n11 -->|"Publish only the reserved action"| n3
    n11 -->|"Exact match"| n12["Record the existing PR"]
    n11 -->|"Conflict or unknown"| n13["Hold this operation"]
    n3 -->|"Dispatches to summarize the compared revisions"| n4
    n3 -->|"Dispatches to draft the description"| n5
    n3 -->|"Dispatches to fit and validate the template"| n6
    n2 -->|"Loads PR structure and evidence conventions"| n3
    n2 -->|"Dispatches to gather changes for composition"| n4
    n2 -->|"Dispatches to author the description"| n5
    n2 -->|"Dispatches to fit the repository template"| n6
    n4 -->|"Reads the default change digest format"| n3
    n5 -->|"Loads the section order, writing style and shared composer gates"| n3
    n5 -->|"Loads prose and density rules"| n7
    n5 -->|"Renders the evidence section"| n8
    n5 -->|"Reads the stored risk tier for proof requirements"| n9
    n5 -->|"Dispatches if a diagram fails to render"| n10
    n6 -->|"Reads the template merge contract and shared composer gates"| n3
    n6 -->|"Loads density rules for the final description"| n7
    n6 -->|"Dispatches if the merged diagram fails"| n10
```

## Learn from feedback

### Human approval turns stored feedback into harness changes

Session feedback and review outcomes feed `improve-from-user`. Review capture can refresh the available evidence first. The workflow proposes changes to the rules that own the behavior and applies changes the human approves. [Learning workflow](skills/improve-from-user/SKILL.md) · [Learning recorder](skills/record-learning/SKILL.md)

```mermaid
flowchart TB
    human(("Human"))
    transcript[("Session transcript")]
    record["record-learning"]
    store[("Persistent learning store")]
    learn["improve-from-user"]
    changes[("Harness rules and skill Markdown")]
    human -->|"Supplies corrections and workflow feedback"| transcript
    record -->|"Writes finding outcomes and syncs completed reviews"| store
    learn -->|"Reads captured human feedback and verified outcomes"| store
    learn -->|"Reads feedback from the selected session"| transcript
    human -->|"Reviews proposals and approves specific changes"| learn
    learn -->|"Edits the owning rules after approval"| changes
```

### Human feedback can change what authors and reviewers check

The user approves each change before the learning workflow updates an agent. [Spec and plan learning targets](skills/improve-from-user/references/spec-plan-lesson-targets.md)

```mermaid
flowchart TB
    n1["improve-from-user"]
    n2[["spec-writer"]]
    n3[["plan-writer"]]
    n4[["spec-reviewer"]]
    n5[["plan-reviewer"]]
    n1 -->|"Update how specifications express acceptance criteria"| n2
    n1 -->|"Update which task kinds the plan must include"| n3
    n1 -->|"Record what a specification review should catch"| n4
    n1 -->|"Record what a plan review should catch"| n5
```

## Maintain the harness

### Authoring standards share instruction, formatting and verification rules

```mermaid
flowchart TB
    n1["agent-standards"]
    n2["skill-standards"]
    n3["dispatch-and-verify-agent"]
    n4["harness-perf-check"]
    n5["personal-environment"]
    n6["check-doc-format"]
    n7["harness-consistency-check"]
    n8["test-driven-development"]
    n9["code-standards"]
    n10["test-standards"]
    n11["debug-standards"]
    n12["commit-standards"]
    n13["code-comment-standards"]
    n14["agents-md-standards"]
    n15["instruct-why-pairs"]
    n16["logging-standards"]
    n1 -->|"Use the shared description-writing rules"| n2
    n2 -->|"Write marker pairs in a *-standards skill"| n15
    n14 -->|"Write marker pairs in a personal instruction file"| n15
    n1 -->|"Dispatch and verify one assignment"| n3
    n2 -->|"Dispatch and verify one assignment"| n3
    n2 -->|"Apply the shared budget override contract"| n4
    n2 -->|"Edit the versioned source behind the installed skill"| n5
    n4 -->|"Apply skill budget rules and pressure-test exceptions"| n2
    n4 -->|"Measure document density and hard wrap"| n6
    n7 -->|"Audit instruction and skill coherence against shared rules"| n2
    n8 -->|"Apply implementation conventions during GREEN and refactor"| n9
    n8 -->|"Use the shared test design and naming rules"| n10
    n8 -->|"Diagnose failures that do not prove the intended behavior"| n11
    n8 -->|"Commit the tested change using the shared rules"| n12
    n8 -->|"Check new comments and docstrings"| n13
    n8 -->|"Apply logging rules to new log statements"| n16
```

### Skill and agent checks use shared authoring and diagram rules

```mermaid
flowchart TB
    n1["skill-standards"]
    n2["doc-sections-standards"]
    n3["check-doc-format"]
    n4["mermaid-diagrams"]
    n5["harness-perf-check"]
    n6["agent-standards"]
    n7["test-driven-development"]
    n8["dispatch-and-verify-agent"]
    n9["swarm"]
    n1 -->|"Coordinate multiple workers"| n9
    n6 -->|"Coordinate multiple workers"| n9
    n1 -->|"Define terms required in skill flowcharts"| n2
    n1 -->|"Measure density in skill prose"| n3
    n1 -->|"Author and validate the skill flowchart"| n4
    n5 -->|"Apply the canonical agent-authoring contract"| n6
    n7 -->|"Exclude non-code artifacts from the test-first lane"| n8
```

### Audit and research agents

```mermaid
flowchart TB
    n1["audit-session"]
    n2[["session-auditor"]]
    n3["usage-audit"]
    n4[["general-purpose"]]
    n5["improve-from-user"]
    n6["tech-doc-review"]
    n7["address-ai-comments"]
    n8["skill-standards"]
    n9["harness-consistency-check"]
    n10[["consistency-shard-orchestrator"]]
    n11[["consistency-ensemble-child"]]
    n12["harness-perf-check"]
    n13[["performance-check-auditor"]]
    n1 -->|"Dispatches transcript analysis and report assembly"| n2
    n2 -->|"Uses the timeline extractor and report renderer"| n1
    n2 -->|"Obtains a cost snapshot for the audited session"| n3
    n2 -->|"Dispatches four analysis shards then one synthesis shard"| n4
    n5 -->|"Dispatches session feedback extraction"| n4
    n6 -->|"Dispatches fresh-context review of the draft"| n4
    n7 -->|"Can dispatch marker discovery and classification"| n4
    n8 -->|"Dispatches isolated skill evaluations"| n4
    n9 -->|"Dispatches one orchestrator per shard"| n10
    n10 -->|"Dispatches three samples and unions their findings"| n11
    n10 -->|"Reads the union merge procedure"| n9
    n11 -->|"Loads heuristics unless the caller supplies them inline"| n9
    n12 -->|"Dispatches to rank cuts for over-budget instructions"| n13
    n13 -->|"Claude preloads the budget audit"| n12
    n13 -->|"Loads marker rules before proposing cuts"| n8
```

### Shell command guards

The Claude and Codex registrations call the Python guards directly. No `.sh` entrypoint remains, so a session started before the Python port must restart to run them.

[Git guard](hooks/check-git-commands.py) · [Claude registrations](settings.json) · [Codex registrations](codex/hooks.json)

```mermaid
flowchart TB
    n1[/"Claude and Codex Bash PreToolUse"/]
    n2{{"check-git-commands.py"}}
    n3{{"check-production-terraform-apply.py"}}
    n4["commit-standards"]
    n6[/"Codex Bash PreToolUse"/]
    n7{{"check-shell-secret-paths.py"}}
    n8[/"Claude Bash PreToolUse"/]
    n9{{"check-file-removal-recoverability.py"}}
    n10{{"check-shell-scan-commands.py"}}
    n11{{"check-shell-file-writes.py"}}
    n12{{"check-prose-after-shell-changes.py"}}
    n13[/"Claude Bash PostToolUse and PostToolUseFailure"/]
    n14{{"check-prose-after-edit.py"}}
    n15[/"scripts/check-prose-file.py"/]
    n16[/"hooks/lib/shell_commands.py"/]
    n1 -->|"Enforces approved Git command forms"| n2
    n1 -->|"Gates Terraform apply commands"| n3
    n2 -->|"Enforces command and commit policy"| n4
    n6 -->|"Enforces the Claude secret path deny list for shell reads"| n7
    n8 -->|"Blocks forbidden removal commands"| n9
    n8 -->|"Prevents scans likely to hang"| n10
    n8 -->|"Prevents shell writes that bypass the edit tools"| n11
    n8 -->|"Snapshots scratch prose before Bash runs"| n12
    n13 -->|"Finds unchecked prose writes even after a command fails"| n12
    n12 -->|"Checks changed scratch files with candidate mode"| n15
    n14 -->|"Checks changed checkout lines with worktree mode"| n15
    n2 -->|"Parses Bash command boundaries"| n16
    n3 -->|"Parses Bash command boundaries"| n16
```

### Edit and publication checks

```mermaid
flowchart TB
    n1[/"Claude Write or Edit and Codex apply_patch"/]
    n2{{"check-edited-mermaid-diagrams.py"}}
    n3[/"scripts/check-mermaid.py"/]
    n4[/"Claude document edit tools and Codex apply_patch PreToolUse"/]
    n5{{"check-new-en-and-em-dashes.py"}}
    n6[/"Claude Slack and Linear write PreToolUse"/]
    n7{{"check-subagent-scratchpad-writes.py"}}
    n8{{"check-new-typescript-casts.py"}}
    n9[/"Claude Write and Edit PostToolUse"/]
    n10{{"check-prose-after-edit.py"}}
    n11["doc-standards"]
    n12[/"Claude Edit, MultiEdit and Write PostToolUse"/]
    n13{{"check-lint-suppressions.py"}}
    n14[/"Codex apply_patch PostToolUse"/]
    n15{{"render-codex-agents-on-edit-or-start.py"}}
    n16[/"Codex agent definitions"/]
    n1 -->|"Checks Mermaid edits before and after the tool call"| n2
    n2 -->|"Extracts candidate blocks and checks changes"| n3
    n4 -->|"Checks the configured dash rule"| n5
    n6 -->|"Checks the configured dash rule"| n5
    n4 -->|"Restricts writes to subagent notes"| n7
    n4 -->|"Checks TypeScript casts"| n8
    n9 -->|"Checks the edited prose"| n10
    n10 -->|"Enforces density, hard wrap and bullet rules"| n11
    n12 -->|"Checks lint suppression directives"| n13
    n14 -->|"Watches Markdown and Codex-only TOML agent sources"| n15
    n15 -->|"Refreshes the installed TOML agent definitions"| n16
```

### Dispatch and search checks

```mermaid
flowchart TB
    n1[/"Claude Agent and Codex spawn_agent PreToolUse"/]
    n2{{"check-subagent-dispatch-policy.py"}}
    n3[("Agent definitions")]
    n4[["custom-advisor"]]
    n16[/"scripts/advisor_policy.py"/]
    n2 -->|"Checks whether advisor consultation is enabled"| n16
    n5[/"Claude Agent or Workflow PreToolUse"/]
    n6{{"check-subagent-tool-permissions.py"}}
    n7[/"Claude Grep or Glob PreToolUse"/]
    n8{{"check-repeated-main-session-searches.py"}}
    n9[["Explore"]]
    n10[/"Claude Agent PostToolUse"/]
    n11[/"Claude SubagentStop"/]
    n12{{"render-subagent-compaction-count.py"}}
    n13{{"check-uncollected-background-output.py"}}
    n14[/"Claude PostToolUse or UserPromptSubmit"/]
    n15{{"check-stale-subagents.py"}}
    n16[/"Claude SessionStart outside compact"/]
    n1 -->|"Enforces the target agent model policy"| n2
    n2 -->|"Reads pins and permitted model overrides"| n3
    n2 -->|"Checks whether consultation is enabled and prevents recursive advice"| n4
    n5 -->|"Checks who may dispatch agents"| n6
    n7 -->|"Routes repeated exploration to the Explore agent"| n8
    n8 -->|"Requests an Explore dispatch when the search budget runs out"| n9
    n10 -->|"Resets the search budget after delegation"| n8
    n11 -->|"Reconciles subagent compaction with the owning session title"| n12
    n11 -->|"Flags results the parent still needs to collect"| n13
    n14 -->|"Looks for stalled subagents during work"| n15
    n16 -->|"Initializes stale-subagent tracking"| n15
```

### Read-only advice

Ten Claude source definitions explicitly allow `custom-advisor` in `allowedSubagents`. In both clients the shared policy requires the advisor switch to be on and a user request, an unresolved blocker, or a decision with costly consequences. [Shared instructions](CLAUDE.md) · [Dispatch guard](hooks/check-subagent-dispatch-policy.py)

```mermaid
flowchart TB
    n1[["tdd-green-coder"]]
    n2[["custom-advisor"]]
    n3[["direct-coder"]]
    n4[["repo-green-runner"]]
    n5[["reviewer"]]
    n6[["consistency-ensemble-child"]]
    n7[["comment-format-fixer"]]
    n8[["markdown-standards-fixer"]]
    n9[["mermaid-fixer"]]
    n10[["tasklist-sweeper"]]
    n11[["tdd-test-writer"]]
    n1 -->|"Can request a second opinion under the shared advisor policy"| n2
    n3 -->|"Can request a second opinion under the shared advisor policy"| n2
    n4 -->|"Can request a second opinion under the shared advisor policy"| n2
    n5 -->|"Can request a second opinion under the shared advisor policy"| n2
    n6 -->|"Can request a second opinion under the shared advisor policy"| n2
    n7 -->|"Can request a second opinion under the shared advisor policy"| n2
    n8 -->|"Can request a second opinion under the shared advisor policy"| n2
    n9 -->|"Can request a second opinion under the shared advisor policy"| n2
    n10 -->|"Can request a second opinion under the shared advisor policy"| n2
    n11 -->|"Can request a second opinion under the shared advisor policy"| n2
```

### Codex grants consultation in rendered worker instructions

The permission applies to all generated workers, including those without a Claude advisor allowlist. Codex replaces the generated advisor definition with a hand-authored TOML that uses its own model pin and inherits the session's effort. [Codex advisor definition](codex/agents/custom-advisor.toml)

## How hooks enforce the harness

A hook is a command a client runs on an event. PreToolUse runs before a tool call and PostToolUse runs after a successful call. Agent-local hooks are declared in the agent definition.

The clients register their shared hooks in [Claude settings](settings.json) and [Codex hooks](codex/hooks.json). The executable hook entrypoints live in [hooks/](hooks/).

```mermaid
flowchart TB
    Claude["Claude Code"] -->|"Runs before and after Bash"| Shell["Shell command guards"]
    Codex["Codex CLI"] -->|"Runs before Bash"| Shell
    Claude -->|"Runs around editing and publishing"| Edits["Edit and publication checks"]
    Codex -->|"Runs around apply_patch"| Edits
    Claude -->|"Runs around Agent and search tools"| Dispatch["Dispatch and search checks"]
    Codex -->|"Runs before spawn_agent"| Dispatch
    Claude -->|"Runs hooks scoped to the caller"| Scoped["Agent-local checks"]
    Codex -->|"Emulates a caller-scoped Bash check"| Scoped
    Claude -->|"Prepares and restores context"| Startup["Session start and compaction"]
    Codex -->|"Prepares and restores context"| Startup
    Claude -->|"Runs checks before notifying on stop"| Stop["Claude stop checks"]
    Claude -->|"Updates attention and titles"| Tmux["tmux attention and titles"]
    Codex -->|"Updates attention and titles"| Tmux
```

```mermaid
flowchart TB
    n1[/"render-codex-agents.py"/]
    n2[("Generated Codex worker definitions")]
    n3[["custom-advisor"]]
    n4[("codex/agents/custom-advisor.toml")]
    n1 -->|"Adds advisor permission to each generated worker"| n2
    n2 -->|"Can consult in a fresh context when the shared switch is on"| n3
    n4 -->|"Defines the advisor role separately and forbids spawning"| n3
```

## Manage sessions and standalone tools

### The tasklist and session audit preserve handoffs and evidence

For a Claude audit, the worker writes structured cost, timeline, and narrative JSON under `/tmp/audit-session-<sid>/`. The renderer reads them and writes `audit_session-<sid>.html` in the requesting checkout for the human to open. [Audit workflow](skills/audit-session/SKILL.md) · [Claude audit outputs](skills/audit-session/assets/subagent-prompt.md)

```mermaid
flowchart TB
    n1["reboot-session"]
    n2["offload-tasklist"]
    n3["import-tasklist"]
    n4["tasklist"]
    n5["open-in-tmux"]
    n6["task-standards"]
    n7["lateral-session"]
    n8["usage-audit"]
    n9["record-learning"]
    n10["audit-session"]
    n11["scratchpad"]
    n12["personal-environment"]
    n1 -->|"Persist unfinished tasks before restarting"| n2
    n1 -->|"Restore retained tasks in the new session"| n3
    n1 -->|"Reuse tasklist and scratchpad rules"| n4
    n4 -->|"Show the full tasklist in a pane on request"| n5
    n6 -->|"Route a side item to a new session only when asked"| n7
    n3 -->|"Restore task state into the live tasklist"| n4
    n8 -->|"Capture finished reviews for usage and learning snapshots"| n9
    n10 -->|"Read the shared usage and skill-cost measures"| n8
    n1 -->|"Retrieves working notes from the current scratchpad"| n11
```

### Independent tools act on their own domain inputs

`task-breakdown` takes the work directly from the caller and writes ordered tasks and dependencies to `task-breakdown_<slug>.md` in its scratchpad or to a caller-named path. `brag` writes dated entries into the persistent `~/brag/brag.md` for the human to review. [Task breakdown](skills/task-breakdown/SKILL.md) · [Brag log](skills/brag/SKILL.md)

```mermaid
flowchart TB
    n1["set-issue-priority"]
    n2["issue-tracker"]
    n3["brag"]
    n4["slack-standards"]
    n1 -->|"Read and update Jira issues"| n2
    n3 -->|"Fetch ticket context for the achievements"| n2
```

### Tasklists and formatting agents

```mermaid
flowchart TB
    n1["offload-tasklist"]
    n2[["tasklist-sweeper"]]
    n3["import-tasklist"]
    n4["code-comment-standards"]
    n5[["comment-format-fixer"]]
    n6[["markdown-standards-fixer"]]
    n7["doc-standards"]
    n8["code-review-guide"]
    n9[["mermaid-fixer"]]
    n10["skill-standards"]
    n11["check-spec-and-plan"]
    n1 -->|"Dispatches to deduplicate and renumber saved work"| n2
    n3 -->|"Dispatches to remove imported entries"| n2
    n5 -->|"Reads formatting rules for retained comments"| n4
    n6 -->|"Reads safe prose rewrite rules"| n7
    n7 -->|"Dispatches to verify and retarget rule citations"| n6
    n8 -->|"Dispatches to repair a failed review-guide diagram"| n9
    n10 -->|"Dispatches to repair a failed skill flowchart"| n9
    n11 -->|"Dispatches to repair a failed spec or plan diagram"| n9
```

### Session start and compaction

```mermaid
flowchart TB
    n1[/"Claude SessionStart outside compact"/]
    n2{{"check-review-capture-freshness.py"}}
    n3["record-learning"]
    n4{{"post-nested-session-vendor-question.py"}}
    n5[/"Codex SessionStart"/]
    n6{{"check-codex-session-policy.py"}}
    n7{{"render-codex-agents-on-edit-or-start.py"}}
    n8[/"Codex SessionStart outside compact"/]
    n9{{"codex_scratchpad.py"}}
    n10["tasklist"]
    n11[/"Claude and Codex SessionStart compact"/]
    n12{{"post-implement-progress-reminder.py"}}
    n13["implement"]
    n14[/"Claude SessionStart compact"/]
    n15{{"post-skill-reload-reminder.py"}}
    n16["brainstorm-why"]
    n1 -->|"Warns if a review learning source is stale"| n2
    n2 -->|"Reads review capture results used by the learning pipeline"| n3
    n1 -->|"Asks which client owns an ambiguous nested session"| n4
    n5 -->|"Asks which client owns an ambiguous nested session"| n4
    n5 -->|"Writes the session-start marker and warns when workspace policy can block hooks"| n6
    n5 -->|"Refreshes Codex agents from source definitions"| n7
    n8 -->|"Provides the session scratchpad path"| n9
    n9 -->|"Locates the live tasklist"| n10
    n11 -->|"Restores unfinished implementation steps"| n12
    n12 -->|"Reminds the session which batch step remains"| n13
    n14 -->|"Recovers recorded Skill invocations"| n15
    n15 -->|"Prioritizes reloading this workflow if still needed"| n16
    n15 -->|"Prioritizes reloading this workflow if still needed"| n13
```

### Reporting interrupted work on open or resume

```mermaid
flowchart TB
    n1[/"Claude and Codex open or resume"/]
    n2{{"report-execution-state.py"}}
    n3{"Approved revision?"}
    n4{"Can we verify the matching run?"}
    n5["Report missing evidence without restarting"]
    n6{"Delivery of this warning confirmed?"}
    n7["Show the last verified step, recoveries and outstanding needs"]
    n8["Leave unrelated work alone"]
    n9["Suppress only the matching warning"]
    n10{"Child startup or new chat without a supervised run?"}
    n11{"Known pause, cancellation or completion?"}
    n12["Use the known state"]
    n13{"Unfinished work and matching abnormal exit?"}
    n14["Identify the confirmed crash"]
    n15["Keep the cause unconfirmed"]
    n1 --> n2 --> n3
    n3 -->|"No"| n8
    n3 -->|"Yes"| n10
    n10 -->|"Yes"| n8
    n10 -->|"No"| n4
    n4 -->|"No"| n5
    n4 -->|"Yes"| n11
    n11 -->|"Yes"| n12 --> n6
    n11 -->|"No"| n13
    n13 -->|"Yes"| n14 --> n6
    n13 -->|"No"| n15 --> n6
    n6 -->|"No or unknown"| n7
    n6 -->|"Yes"| n9
```

### tmux attention and titles

```mermaid
flowchart TB
    n1[/"Claude and Codex SessionStart outside compact"/]
    n2{{"post-tmux-title-reminder.py"}}
    n3{{"tmux-window-title.py"}}
    n4[/"Claude and Codex SessionEnd"/]
    n5[/"Claude SessionStart compact"/]
    n6{{"post-tmux-retitle-reminder-after-compaction.py"}}
    n7[/"Codex PostCompact"/]
    n8{{"render-codex-tmux-compaction-count.py"}}
    n9[/"Codex PermissionRequest, Stop, and question tool hooks"/]
    n10{{"post-codex-tmux-attention-state.py"}}
    n11[/"Claude Notification"/]
    n12{{"post-tmux-attention-notification.py"}}
    n1 -->|"Prompts the session to name its tmux window"| n2
    n1 -->|"Resets the title compaction counter"| n3
    n4 -->|"Releases window title ownership"| n3
    n5 -->|"Prompts for the root title after compaction"| n6
    n5 -->|"Bumps the title compaction counter"| n3
    n7 -->|"Routes manual and automatic compaction events"| n8
    n8 -->|"Bumps the title compaction counter"| n3
    n9 -->|"Signals attention or idle state"| n10
    n11 -->|"Signals that user attention is needed"| n12
```

### Live state and handoff files have different owners

`notes.md` is the running scratchpad record. It groups terse entries under Findings, Decisions, Rejected, Open questions, and Artifacts. Link to the active [interview brief](formats/interview-brief.md) in `notes.md`. The interviewer saves each reply before continuing. The session reads notes again after compaction and moves actionable findings into the live tasklist. [Notes contract](skills/scratchpad/SKILL.md) · [Interview handoff](skills/interview-for-decisions/SKILL.md)

[Offload](skills/offload-tasklist/SKILL.md) exports unfinished tasks as [backlog entries](formats/backlog.md) in the checkout's `tasklist.md` by default.

The sweeper removes duplicates and renumbers entries. [Import](skills/import-tasklist/SKILL.md) reads the chosen file and moves tasks back to the live list.

```mermaid
flowchart TB
    human(("Human"))
    notes["scratchpad"]
    tasks["tasklist"]
    interview["interview-for-decisions"]
    listener["to-plan"]
    scratch[("Scratchpad notes.md")]
    brief[("Scratchpad skill brief")]
    live[("Live tasklist")]
    offload["offload-tasklist"]
    saved[("Checkout tasklist.md")]
    restore["import-tasklist"]
    human -->|"Answers questions and approves handoff"| interview
    interview -->|"Provides settled answers and rationale"| notes
    notes -->|"Writes or updates working notes"| scratch
    interview -->|"Updates the brief each round"| brief
    listener -->|"Reads the supplied handoff path"| brief
    tasks -->|"Updates actionable work"| live
    human -->|"Chooses to offload unfinished tasks"| offload
    offload -->|"Reads pending entries"| live
    offload -->|"Writes the chosen checkout file"| saved
    restore -->|"Reads the chosen checkout file"| saved
    restore -->|"Moves imported tasks into the session"| live
```
