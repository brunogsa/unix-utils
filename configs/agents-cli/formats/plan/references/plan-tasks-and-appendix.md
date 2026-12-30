# Plan criterion tests and appendix sections

For a full plan, follow the [plan writing rules](plan-writing.md). For focused edits, check the [task size limit](plan-writing.md#size-guideline) and [single-PR wording](plan-writing.md#na-escapes) when they apply.

## Criterion tests

Follow [testable acceptance criteria](../../tac.md) for EARS titles and criterion groups in every plan.

Use domain language and omit class, constant and field names because implementers copy titles verbatim.

**Integration tests** check behavior users rely on. Include common edge cases, failures and any cases the spec adds. Map each expected outcome to a test. Prefer a property test for a clear invariant. Group the titles by scenario.

- **Happy cases** cover expected success paths.
- **Corner cases** check behavior at input boundaries and across unusual combinations.

- **Failure scenarios** cover each way the operation can fail and what happens next, including retries and dead-letter handling.

List each test in its criterion's `Automated tests` block using the plan template's file and task tags.

The criterion names the behavior. The task tag identifies who tests it.

The format and coverage checks use the syntax in the [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py).

For prose criteria, record review of the diff as proof. Test any executable behavior the same task delivers.

Use existing permanent automated tests first. Fill gaps with ordinary tests in the project's test suite. Before planning a new verification tool, name the required outcome those tests cannot prove.

Plan unit tests for pure helpers only when they are already known, such as a normalizer, parser or validator the design needs.

## Task Breakdown section

Extend the [base task entry](../../task.md) with the fields below. The template shows an implementation task. For exceptions, see [Clarify](#clarify-task) and [Gate](#gate-task).

Number tasks in execution order. Use the breakdown's links for `**Dependencies**:` and its substeps for the parenthetical list in the title and the commit sketch.

Write one linked task per bullet or a lone `- none`.

Start with the [task dependency diagram grouped by PR](../FORMAT.md#task-dependency-diagram) or its no-dependencies marker.

Keep one appendix entry per task.

For a test-driven task, sketch one RED commit for all planned cases and one GREEN commit for the implementation. Include supporting infrastructure, docs and trivial deviations in GREEN. Give substantial additions and refactors separate tasks.

### Clarify task

Use `### N. [Clarify] <question to settle>` for a question only an external party such as another team or vendor can answer. Like `[Gate]` tasks, it needs no base commit.

- Include `**Dependencies**:`, a `**Brief Description**:` naming who answers, and `**Tests (planned)**: N/A - clarify task, no code`. Omit the commit sketch.

- Link each question to where you asked it. State what the plan assumes. List which tasks and readings to revisit if the answer contradicts that assumption.

- Include the backtick-wrapped `**Issue**:` field on export, as for a PR.

- Never list it under a PR's `**Tasks**:`. It has no commit.

- In each task that depends on the answer, list the Clarify task as a linked task bullet under `**Dependencies**:`. The issue tracker handles this dependency outside the PR graph.

- Its acceptance criterion is "the answer is recorded in the plan's Technical Decisions log". Its Verification is "the tracker issue is closed with the answer".

### Gate task

A gate task checks an outcome without changing code. It needs no RED or GREEN commit.

Examples include a Stage proof of concept, a read-only query, a team notice and a production check.

Head a gate task `### N. [Gate] <check to run>`, with `**Tests (planned)**: N/A - gate task, no code`.

Only a `[Gate]` or `[Clarify]` heading tag exempts a task from the missing-PR check.

Name a gate task under `**Dependencies**:` of each PR it guards, never under a PR's `**Tasks**:`.

### Task titles, descriptions and commit sketches

Optionally list sub-steps in parentheses after the title, separated by semicolons, as in `### N. Title (sub-step; sub-step)`. Split the task beyond ~4 items.

Write one or two [small paragraphs](../../small-paragraph.md) below `**Brief Description**:`. Use bullets for `**Verification**:`.

Use `` `<repo>` - `type(scope): subject` `` for the repo path and Conventional Commits subject.

Use a second line for two commits.

See [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) for field placement, `**Tests (planned)**` opt-outs and the minimum for `Commits (sketch, minimum)`.

## PR Breakdown section

List PRs in task dependency order. Group work for one outcome.

Name the split PRs' branches `<pr-branch>a` for the refactors and `<pr-branch>b` for the behavior, continuing with `c`, `d` when a part splits again.

In every PR's `**Rollback**:` field, explain how to undo the merged PR. Include any steps the revert commit cannot perform, such as a data migration.

In every PR's `**Launch strategy**:` field, name the release flag, describe a smaller first step or explain why a normal merge is safe.

Record each accepted exception and its reason on an `**Exception**:` line in the PR entry.

Use one `### PR-N.` heading per PR under PR Breakdown. Use `### N.` for tasks under Task Breakdown.

Initial drafts omit these fields.

- At batch end, `PR-N.` takes a status of `[Doing]`, `[Done]`, `[Blocked]`, `[Deferred]` or `[Dropped]`.
- After a push, `**Branch**:` holds the branch name in backticks.
- On export, `**Issue**:` holds the tracker URL in backticks.

Put each body in one closed `<details>` block below its visible heading. Put field labels on their own line with a blank before the field's content. Put a stable anchor immediately before each heading, such as `<a id="pr-1"></a>` or `<a id="task-1"></a>`.

- **Deliverable** states what the PR makes possible when merged.
- **Tasks** links shipped tasks, one per bullet. Use the ID and title as the link text.
- **Dependencies** links prerequisite PRs and gate tasks, one per bullet. Write `- none` when empty.
- **Acceptance criteria** links each TAC using its ID and full EARS title, one per bullet.
- **Tests** and **Proofs** link the applicable criterion sections or task entries. For an approved review-only plan, link Proofs to its review requirement.

Follow the [TAC anchor rules](../../tac.md) for criterion, test and proof links. Keep test and proof content at those destinations.

Start with the [PR dependency diagram grouped by round](../FORMAT.md#pr-dependency-diagram) for every multi-PR plan.

## Decision logs

Read [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) when writing or editing a decision log.
