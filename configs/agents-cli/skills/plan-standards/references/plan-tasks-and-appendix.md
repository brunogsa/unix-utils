---
# performance-check budget override, not plan-section content.
# Both plan reference files sat one word under the 1024w bundled default, so no rule can be
# added without deleting another. Doubled from that default.
words-budget: 2048
---
# Plan criterion tests and appendix sections

For a full plan, follow the [plan writing rules](plan-writing.md). For focused edits, check the [task size limit](plan-writing.md#size-guideline) and [single-PR wording](plan-writing.md#na-escapes) when they apply.

## Criterion tests

Follow [testable-acceptance-criteria](../../testable-acceptance-criteria/SKILL.md) for EARS titles and criterion groups in every plan.

Write and review test titles before coding. Write the bodies during each RED-GREEN cycle.

Follow `test-standards` for titles. Use domain language and omit class, constant and field names because implementers copy titles verbatim.

**Integration tests (outer layer)** check behavior users rely on. Use the `test-standards` checklist and any cases the spec adds. Map each expected outcome to a test. Prefer a property test for a clear invariant. Group the titles by scenario.

- **Happy cases** cover expected success paths.
- **Corner cases** check behavior at input boundaries and across unusual combinations.

- **Failure scenarios** cover each way the operation can fail and what happens next, including retries and dead-letter handling.

List each test in its criterion's `Automated tests` block using the plan template's file and task tags.

The criterion names the behavior. The task tag identifies who tests it.

The format and coverage checks use the syntax in the [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py).

For prose criteria, record direct-coder diff review as proof. Test any executable behavior the same task delivers.

Plan unit tests for pure helpers only when they are already known, such as a normalizer, parser or validator the design needs.

If a caller first needs a helper during RED-GREEN, design its test then, before implementing it. Planning earlier would force you to choose a signature before knowing the caller's needs.

## Task Breakdown section

Load `task-breakdown` before writing. It puts tasks that unblock others first, then the riskiest proof of concept. It separates small contract tasks, splits substeps and saves the breakdown in the scratchpad.

Number tasks in execution order. Use the breakdown's links for `**Depends on**:` and its substeps for the parenthetical list in the title and the commit sketch.

Write `none`, a lone `- none` bullet or one `- Task N` bullet per dependency. Never mix `- none` with `- Task N`.

If any task depends on another, start with a Mermaid diagram of task dependencies. Draw a directed graph without cycles and validate it with `mmdc`. Otherwise write `N/A - no task dependencies`.

Use one entry per task in the appendix, including its details. A single entry keeps dependencies, proof and files together for execution.

Group each TDD task's units by layer in the optional `**Layers (innermost first)**:` field. List the innermost layer first and name each layer's units on one line.

`implement` runs the three-step TDD chain once per layer and treats an ungrouped task as one layer.

For each layer, commit the tests in RED and the code, infrastructure as code and docs in GREEN. Include trivial deviations from the plan in GREEN.

Use separate commits for other deviations, refactors, Scout findings and review follow-ups. Give substantial additions their own tasks at the same level. Keep refactors in separate tasks.

**Clarify task**. Use `### N. [Clarify] <question to settle>` for a question only an external party such as another team or vendor can answer. Like `[Gate]` tasks, it needs no base commit.

- Include `**Depends on**:`, a `**Brief Description**:` naming who answers, and `**Tests (planned)**: N/A - clarify task, no code`. Omit the commit sketch.

- Link each question to where you asked it. State what the plan assumes. List which tasks and readings to revisit if the answer contradicts that assumption.

- Include the backtick-wrapped `**Issue**:` field that `plan-to-issue-tracker` writes, as for a PR.

- Never list it under a PR's `**Tasks**:`. `/read-plan-tasks validate-projection` rejects it there because it has no commit.

- In each task that depends on the answer, list the Clarify task as a `- Task N` bullet under `**Depends on**:`. The issue tracker handles this dependency outside the PR graph.

- Its acceptance criterion is "the answer is recorded in the plan's Technical Decisions log". Its Verification is "the tracker issue is closed with the answer".

- The issue tracker enforces the dependency. `implement` treats dependencies outside the current PR as satisfied without checking them.

**Gate task**. A task without code is the other exception to "Each task produces, per layer, a RED commit and then a GREEN commit".

Examples include a Stage proof of concept, a read-only query, a team notice and a production check.

- [Instruction] Head a gate task `### N. [Gate] <check to run>`, with `**Tests (planned)**: N/A - gate task, no code`.
  - [Why] Only a `[Gate]` or `[Clarify]` heading tag exempts a task from the missing-PR check.

- [Instruction] Name a gate task under the `**Gates**:` of each PR it guards, never under a PR's `**Tasks**:`.
  - [Why] It has no commit, so `/read-plan-tasks validate-projection` rejects it under `**Tasks**:`.

Optionally list sub-steps in parentheses after the title, separated by semicolons, as in `### N. Title (sub-step; sub-step)`. Split the task beyond ~4 items.

Write `**Brief Description**:` as a paragraph of up to four sentences or a list with one sentence per bullet.

Use `` `<repo>` - `type(scope): subject` `` for the repo path and Conventional Commits subject.

Add a second line only when the task naturally produces two commits, such as "introduce helper" and "replace callers".

See [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) for field placement, `**Tests (planned)**` opt-outs and the minimum for `Commits (sketch, minimum)`.

## PR Breakdown section

Split a plan across PRs when the work exceeds one review session. Estimate the scope before coding without predicting an exact line count.

SmartBear/Cisco and Google suggest defect detection drops sharply past ~400 diff lines and further above ~600. Use those figures as guidance only.

Use these rules when splitting a plan.
- Keep each PR's tests, code, docs and infrastructure together. Never split as "PR-1 = tests, PR-2 = code."
- Follow `task-breakdown` priorities. Start with tasks that unblock others, then the riskiest proof of concept.
- Avoid creating many tiny PRs. Use ~50 lines as a lower bound when splitting an oversized PR.

On 2026-11-06, the user replaced the earlier rules about preferring independent PRs and allowing dependent PRs to be reviewed and merged in sequence. `plan-reviewer` checks each rule below.

- [Instruction] Give each PR one deliverable the author can explain to their team in one paragraph. Describe what changes for the team or systems without listing code changes.
  - [Why] One PR mixed five deliverables. Regrouping yielded 13 PRs of equal or smaller size.

- [Instruction] Include code such as a constant, type or schema in the first PR that calls it. Never add it solely for a later PR.
  - [Why] PR-1 shipped constants and an OpenAPI schema before a caller existed to demonstrate their behavior.

  - [Example] Avoid adding a constant and an OpenAPI schema in PR-1 when PR-3 first calls them. Add the constant, the schema and the call together in PR-3.

- [Instruction] Make each PR independently deployable to production after its gate runs. Merge it into the main branch. Never use long-lived feature branches that ship every PR together.
  - [Why] A single release branch makes all seven PRs wait when any one PR blocks.

- [Instruction] Only declare dependencies on PRs whose code this PR calls. Never chain PRs just to enforce order.
  - [Why] A PDP decision blocked every PR above PR-2. Regrouping cut the longest chain from eight to four.

- [Instruction] When refactors exceed 2 files or 64 lines (insertions plus deletions), give them a separate PR before the behavior PR. Otherwise isolate them in commits within the behavior PR.
  - [Why] Separating changes keeps the behavior visible and lets reviewers check the refactor against "existing tests pass".

  - [Example] SmartBear's Cisco study suggests 200-400 lines per review, about 400 at most (https://smartbear.com/learn/code-review/best-practices-for-peer-code-review/).

  - [Example] Google's "Small CLs" says 100 lines is usually reasonable and refactorings get their own CL (https://google.github.io/eng-practices/review/developer/small-cls.html).

  - [Example] No code exists yet, so estimate from the files and functions the task names.

Retune both thresholds with `split-forced-refactors.py`.

- [Instruction] Name the split PRs' branches `<pr-branch>a` for the refactors and `<pr-branch>b` for the behavior, continuing with `c`, `d` when a part splits again.
  - [Why] The shared stem and letter order show which PR each part came from and the order they land in.

- [Instruction] Treat a task with no code as a gate on the PR whose behavior it guards, never as a member of a PR.
  - [Why] Production gates on the last PR left the earliest changes unguarded.

  - [Example] Tasks without code include a Stage proof of concept, a read-only query, a question to another team, a team notice and a production check.

- [Instruction] Run each gate before the PR it guards merges or deploys.
  - [Why] A gate that runs after the merge can no longer stop the behavior it was meant to check.

`plan-reviewer` also checks the revert and flag rules below.

- [Instruction] In every PR's `**Revert steps**:` field, explain how to undo the merged PR. Include any steps the revert commit cannot perform, such as a data migration.
  - [Why] Without these steps, reviewers first learn how hard the change is to undo during PR review.

- [Instruction] In every PR's `**Flag or smaller first step**:` field, name the release flag, describe a smaller first step or explain why neither fits.
  - [Why] Reviewers ask this for Medium and High PRs. Recording the answer early saves a review round.

- [Instruction] Accept a PR that needs a later PR to become usable only if it defines a contract between teams that lets each team develop against mocks.
  - [Why] The contract lets teams start immediately. Waiting for a consumer would force them to work in sequence.

- [Instruction] Accept a PR that ships foundation code with no caller yet only when 2 or more other deliverables use that code.
  - [Why] Two consumers justify a shared PR. Putting it in the first consumer makes later users wait for that review.

- [Instruction] Record each accepted exception and its reason on an `**Exception**:` line in the PR entry.
  - [Why] Review flags each PR with a missing or inapplicable exception.

Use one `### PR-N.` heading per PR under PR Breakdown. Use `### N.` for tasks under Task Breakdown.

Leave these two inline fields absent until the orchestrating agent writes them.
- At batch end, add `[<status>]` (`[Doing]`/`[Done]`/`[Blocked]`/`[Deferred]`/`[Dropped]`) after `PR-N.`.
- After pushing that PR's batch, add `**Branch**:` with the branch name in backticks. `/read-plan-tasks pr-breakdown` reads the name between backticks.

Only `plan-to-issue-tracker` writes `**Issue**:` at export. Wrap the URL in backticks like `**Branch**:`.

Backticks distinguish the full URL from surrounding punctuation.

Plans exported before 2026-12-19 carry `**Linear**:` instead. Readers accept it as the same field until 2027-03-19.

Put each field on its own line. Parsers read the first occurrence per PR. Reviewers can read any prose that follows.

Use shortcut links like `[Task 1]` and `[Task 2]` in `**Tasks**:` to link directly to each shipped task's appendix entry. Write `none` or PR numbers (`PR-1, PR-2`) in `**Depends on**:`.

List the criteria the PR delivers in `**Covers**:`. In the adjacent `**Tests**:` field, list the `T<k>` test tags of the PR's tasks.

In `**Gates**:`, list the no-code `[Gate]` task numbers and pre-merge or pre-deploy checks this PR requires (`3`). Write `none` if there are no gates.

If any PR depends on another, put a Mermaid dependency diagram before the PR headings. Validate the directed, acyclic graph with `mmdc`. Otherwise write `N/A - no PR dependencies`.

## Decision logs

Read [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) when writing or editing a decision log.
