# Plan criterion tests and appendix sections

For a full plan, follow the [plan writing rules](plan-writing.md). For focused edits, check the [task size limit](plan-writing.md#size-guideline) and [single-PR wording](plan-writing.md#na-escapes) when they apply.

## Criterion tests

Follow [testable acceptance criteria](../../tac.md) for EARS titles and criterion groups in every plan.

Use domain language and omit class, constant and field names because implementers copy titles verbatim.

**Integration tests (outer layer)** check behavior users rely on. Include common edge cases, failures and any cases the spec adds. Map each expected outcome to a test. Prefer a property test for a clear invariant. Group the titles by scenario.

- **Happy cases** cover expected success paths.
- **Corner cases** check behavior at input boundaries and across unusual combinations.

- **Failure scenarios** cover each way the operation can fail and what happens next, including retries and dead-letter handling.

List each test in its criterion's `Automated tests` block using the plan template's file and task tags.

The criterion names the behavior. The task tag identifies who tests it.

The format and coverage checks use the syntax in the [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py).

For prose criteria, record review of the diff as proof. Test any executable behavior the same task delivers.

Plan unit tests for pure helpers only when they are already known, such as a normalizer, parser or validator the design needs.

## Task Breakdown section

Extend the [base task entry](../../task.md) with the fields below. The template shows an implementation task. For exceptions, see [Clarify](#clarify-task) and [Gate](#gate-task).

Number tasks in execution order. Use the breakdown's links for `**Depends on**:` and its substeps for the parenthetical list in the title and the commit sketch.

Write `none`, a lone `- none` bullet or one `- Task N` bullet per dependency. Never mix `- none` with `- Task N`.

If any task depends on another, start with a Mermaid diagram of task dependencies. Draw a directed graph without cycles. Otherwise write `N/A - no task dependencies`.

Use one entry per task in the appendix, including its details. A single entry keeps dependencies, proof and files together for execution.

Group each TDD task's units by layer in the optional `**Layers (innermost first)**:` field. List the innermost layer first and name each layer's units on one line.

An ungrouped task has one layer. Each layer’s commit sketch separates RED tests from GREEN code, infrastructure and docs. Trivial deviations fit in GREEN. Substantial additions and refactors have separate tasks.

### Clarify task

Use `### N. [Clarify] <question to settle>` for a question only an external party such as another team or vendor can answer. Like `[Gate]` tasks, it needs no base commit.

- Include `**Depends on**:`, a `**Brief Description**:` naming who answers, and `**Tests (planned)**: N/A - clarify task, no code`. Omit the commit sketch.

- Link each question to where you asked it. State what the plan assumes. List which tasks and readings to revisit if the answer contradicts that assumption.

- Include the backtick-wrapped `**Issue**:` field on export, as for a PR.

- Never list it under a PR's `**Tasks**:`. It has no commit.

- In each task that depends on the answer, list the Clarify task as a `- Task N` bullet under `**Depends on**:`. The issue tracker handles this dependency outside the PR graph.

- Its acceptance criterion is "the answer is recorded in the plan's Technical Decisions log". Its Verification is "the tracker issue is closed with the answer".

### Gate task

A task without code is the other exception to "Each task produces, per layer, a RED commit and then a GREEN commit".

Examples include a Stage proof of concept, a read-only query, a team notice and a production check.

Head a gate task `### N. [Gate] <check to run>`, with `**Tests (planned)**: N/A - gate task, no code`.

Only a `[Gate]` or `[Clarify]` heading tag exempts a task from the missing-PR check.

Name a gate task under the `**Gates**:` of each PR it guards, never under a PR's `**Tasks**:`.

### Task titles, descriptions and commit sketches

Optionally list sub-steps in parentheses after the title, separated by semicolons, as in `### N. Title (sub-step; sub-step)`. Split the task beyond ~4 items.

Write `**Brief Description**:` as a paragraph of up to four sentences or a list with one sentence per bullet.

Use `` `<repo>` - `type(scope): subject` `` for the repo path and Conventional Commits subject.

Add a second line only when the task naturally produces two commits, such as "introduce helper" and "replace callers".

See [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) for field placement, `**Tests (planned)**` opt-outs and the minimum for `Commits (sketch, minimum)`.

## PR Breakdown section

Keep each PR’s tests, code, documentation and infrastructure together. List PRs in task dependency order.

Name the split PRs' branches `<pr-branch>a` for the refactors and `<pr-branch>b` for the behavior, continuing with `c`, `d` when a part splits again.

The shared stem and letter order show which PR each part came from and the order they land in.

In every PR's `**Revert steps**:` field, explain how to undo the merged PR. Include any steps the revert commit cannot perform, such as a data migration.

Without these steps, reviewers first learn how hard the change is to undo during PR review.

In every PR's `**Flag or smaller first step**:` field, name the release flag, describe a smaller first step or explain why neither fits.

Reviewers ask this for Medium and High PRs. Recording the answer early saves a review round.

Record each accepted exception and its reason on an `**Exception**:` line in the PR entry.

Use one `### PR-N.` heading per PR under PR Breakdown. Use `### N.` for tasks under Task Breakdown.

Initial drafts omit these fields.

- At batch end, `PR-N.` takes a status of `[Doing]`, `[Done]`, `[Blocked]`, `[Deferred]` or `[Dropped]`.
- After a push, `**Branch**:` holds the branch name in backticks.
- On export, `**Issue**:` holds the tracker URL in backticks.

Plans exported before 2026-12-19 carry `**Linear**:` instead. Readers accept it as the same field until 2027-03-19.

Put each field on its own line. Parsers read the first occurrence per PR. Reviewers can read any prose that follows.

Use shortcut links like `[Task 1]` and `[Task 2]` in `**Tasks**:` to link directly to each shipped task's appendix entry. Write `none` or PR numbers (`PR-1, PR-2`) in `**Depends on**:`.

Each link definition includes the full heading slug. For `### 1. First task`, use `[Task 1]: #1-first-task`.

List the criteria the PR delivers in `**Covers**:`. In the adjacent `**Tests**:` field, list the `T<k>` test tags of the PR's tasks.

In `**Gates**:`, list the no-code `[Gate]` task numbers and pre-merge or pre-deploy checks this PR requires (`3`). Write `none` if there are no gates.

If any PR depends on another, put a Mermaid dependency diagram before the PR headings. The graph must be directed and acyclic. Otherwise write `N/A - no PR dependencies`.

## Decision logs

Read [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) when writing or editing a decision log.
