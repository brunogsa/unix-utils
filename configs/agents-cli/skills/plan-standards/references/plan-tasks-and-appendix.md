---
# performance-check budget override, not plan-section content.
# Both plan reference files sat one word under the 1024w bundled default, so no rule can be
# added without deleting another. Doubled from that default.
words-budget: 2048
---
# Plan criterion tests and appendix sections

Read alongside `plan-writing.md` when writing criterion tests, Task Breakdown, PR Breakdown, or decision logs.

## Criterion tests

Title each DTAC as one EARS sentence, the same as a spec's UTAC, per [EARS titles](../../spec-standards/SKILL.md).

Use the shared criterion groups defined by [spec-standards](../../spec-standards/SKILL.md) for every plan.

Write and review test titles before coding. Write the bodies during each RED-GREEN cycle.

Follow `test-standards` for titles. Use domain language and omit class, constant and field names because implementation copies titles verbatim.

**Integration tests (outer layer)** cover the stable user-facing contract. Write all titles upfront and group them by scenario class to reveal gaps.

- **Happy cases** - the expected success paths.
- **Corner cases** - boundary/edge inputs handled deliberately (off-by-one, empty, single-vs-many, precision residue, optional field present/absent).
- **Failure scenarios** - every way it fails: guard rejections, downstream errors, partial success, retry-vs-DLQ classification.

Put each test under its criterion's automated-test tree using the plan template's file and task tags.
The criterion identifies the behavior and the task tag identifies who tests it.

The [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py) owns the syntax used by the format and coverage checks.

For prose criteria, record direct-coder diff review as proof. Test any executable behavior the same task delivers.

Plan unit tests for pure helpers only when they are already known, such as a normalizer, parser or validator the design needs.

If a caller first needs a helper during RED-GREEN, design the test at that point, before implementing the helper. Earlier planning would force a premature signature.

## Task Breakdown section

Load `task-breakdown` before writing. It orders tasks with unblockers first and the riskiest PoC next, extracts thin contract tasks, splits sub-steps and saves the breakdown in the scratchpad.

Number tasks in execution order. Use the breakdown's links for `**Depends on**:` and its sub-steps for the title breadcrumb and commit sketch.
Write `none`, a lone `- none` bullet or one `- Task N` bullet per dependency. Never mix `- none` with `- Task N`.

When any task has a real dependency, start with a Mermaid task-dependency DAG validated by `mmdc`. Otherwise write `N/A - no task dependencies`.

Use one entry per task in the appendix, including its details. A single entry keeps dependencies, proof and files together for execution.

Group each TDD task's units by layer in the optional `**Layers (innermost first)**:` field. List the innermost layer first and name each layer's units on one line.
`implement` runs the three-step TDD chain once per layer and treats an ungrouped task as one layer.

For each layer, commit the tests in RED and the code, IaC and docs in GREEN. Include trivial drift in GREEN.
Use separate commits for other drift, refactors, Scout findings and review follow-ups. Create a peer task for a substantial addition. Keep refactors in separate tasks.

**Clarify task**: a question only an external party (another team, a vendor) can answer becomes `### N. [Clarify] <question to settle>`. It shares the no-base-commit exception with `[Gate]` tasks.

- Its entry holds `**Depends on**:`, a `**Brief Description**:` naming who answers, `**Tests (planned)**: N/A - clarify task, no code`, and no commit sketch.

- Its entry lists each question with the link to where it was asked, the premise the plan proceeds on, and what a contrary answer reopens (tasks and reads named).

- Its entry also holds the backtick-wrapped `**Issue**:` field `plan-to-issue-tracker` writes, like a PR's.

- List it under no PR's `**Tasks**:` - `/read-plan-tasks validate-projection` rejects that, since the task has no commit.

- Each dependent lists it as a `- Task N` bullet under `**Depends on**:`; that dependency is satisfied outside the PR graph.

- Its acceptance criterion is "the answer is recorded in the plan's Technical Decisions log". Its Verification is "the tracker issue is closed with the answer".

- The issue tracker enforces the dependency. `implement` treats dependencies outside the current PR as satisfied without checking them.

**Gate task**. A task without code is the other exception to "Each task produces, per layer, a RED commit and then a GREEN commit".
Examples include a Stage proof of concept, a read-only query, a team notice and a prod check.

- [Instruction] Head a gate task `### N. [Gate] <check to run>`, with `**Tests (planned)**: N/A - gate task, no code`.
  - [Why] Only a `[Gate]` or `[Clarify]` heading tag exempts a task from the missing-PR check.

- [Instruction] Name a gate task under the `**Gates**:` of each PR it guards, never under a PR's `**Tasks**:`.
  - [Why] It has no commit, so `/read-plan-tasks validate-projection` rejects it under `**Tasks**:`.

Optionally list sub-steps in parentheses after the title, separated by semicolons, as in `### N. Title (sub-step; sub-step)`. Split the task beyond ~4 items.

Write `**Brief Description**:` as a paragraph of up to four sentences or a list with one sentence per bullet.

Use `` `<repo>` - `type(scope): subject` `` for the repo path and Conventional Commits subject.
Add a second line only when the task naturally produces two commits, such as "introduce helper" and "replace callers".

Field placement, the `**Tests (planned)**` opt-outs and the `Commits (sketch, minimum)` floor live in [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md).

## PR Breakdown section

Split a plan into multiple PRs if the work exceeds one review session. Before coding, estimate by judgment without predicting an exact line count.
SmartBear/Cisco and Google suggest defect detection drops sharply past ~400 diff lines and further above ~600. Use those figures as guidance only.

Splitting rules:
- Split vertically. Each PR ships its own tests, code, docs and infrastructure. Never split as "PR-1 = tests, PR-2 = code."
- Sequence by `task-breakdown`'s priorities - unblockers and riskiest PoC first.
- Avoid creating many tiny PRs. Use ~50 lines as a lower bound when splitting an oversized PR.

PR slicing (set by the user on 2026-11-06; replaces the earlier "prefer independent PRs; a dependent sequence is fine" and "each PR independently reviewable/mergeable, in order if dependent" bullets). `plan-reviewer` checks each:

- [Instruction] Make each PR one deliverable the author can explain to their team in one paragraph, stated as what changes for the team or the systems, not as code.
  - [Why] One PR mixed five deliverables. Regrouping yielded 13 PRs of equal or smaller size.

- [Instruction] Include code such as a constant, type or schema in the first PR that calls it. Never add it solely for a later PR.
  - [Why] PR-1 shipped constants and an OpenAPI schema before a caller existed to demonstrate their behavior.

  - [Example] Bad: PR-1 adds a constant and an OpenAPI schema, and PR-3 first calls them. Good: PR-3 adds the constant, the schema, and the call.

- [Instruction] Make each PR independently deployable to production after its gate runs. Merge it into the main branch. Never use long-lived feature branches that ship every PR together.
  - [Why] A single release branch makes all seven PRs wait when any one PR blocks.

- [Instruction] Only declare dependencies on PRs whose code this PR calls. Never chain PRs just to enforce order.
  - [Why] A PDP decision blocked every PR above PR-2. Regrouping cut the longest chain from eight to four.

- [Instruction] When refactors exceed 2 files or 64 lines (insertions plus deletions), give them a separate PR before the behavior PR. Otherwise isolate them in commits within the behavior PR.
  - [Why] Separating changes keeps the behavior visible and lets reviewers check the refactor against "existing tests pass".

  - [Example] SmartBear's Cisco study: 200-400 lines per review, about 400 at most (https://smartbear.com/learn/code-review/best-practices-for-peer-code-review/).

  - [Example] Google's "Small CLs": 100 lines is usually reasonable; refactorings get their own CL (https://google.github.io/eng-practices/review/developer/small-cls.html).

  - [Example] No code exists yet, so estimate from the files and functions the task names.

Retune both thresholds with `split-forced-refactors.py`.

- [Instruction] Name the split PRs' branches `<pr-branch>a` for the refactors and `<pr-branch>b` for the behavior, continuing with `c`, `d` when a part splits again.
  - [Why] The shared stem and letter order show which PR each part came from and the order they land in.

- [Instruction] Treat a task with no code as a gate on the PR whose behavior it guards, never as a member of a PR.
  - [Why] Production gates on the last PR left the earliest changes unguarded.

  - [Example] No-code tasks: a Stage proof of concept, a read-only query, a question to another team, a team notice, a prod check.

- [Instruction] Run each gate before the PR it guards merges or deploys.
  - [Why] A gate that runs after the merge can no longer stop the behavior it was meant to check.

Revert and flag rules, which `plan-reviewer` also checks:

- [Instruction] Give every PR entry a `**Revert steps**:` field naming how to undo the PR once merged, including any step the revert commit alone cannot do, such as a data migration.
  - [Why] Without a revert path, reviewers first discover rollback risk during PR review.

- [Instruction] Give every PR entry a `**Flag or smaller first step**:` field holding the flag it ships behind, the smaller first step it could ship as, or why neither fits.
  - [Why] Reviewers ask this for Medium and High PRs. Recording the answer early saves a review round.

- [Instruction] Accept a PR that is not usable until a later PR only when it defines an integration contract between teams, so each team can code over mocks.
  - [Why] Each team can start on the contract at once, so holding it back until a consumer exists would serialize the teams.

- [Instruction] Accept a PR that ships foundation code with no caller yet only when 2 or more other deliverables use that code.
  - [Why] Two consumers justify a shared PR. Putting it in the first consumer makes later users wait for that review.

- [Instruction] Name an accepted exception on an `**Exception**:` line in the PR entry, with the reason, so review reads it from the plan.
  - [Why] Review flags each PR with a missing or inapplicable exception.

One `### PR-N.` heading per PR, one level above Task Breakdown's `### N.`.

Only the orchestrating agent writes two inline fields, absent until then:
- `[<status>]` (`[Doing]`/`[Done]`/`[Blocked]`/`[Deferred]`/`[Dropped]`) after `PR-N.`, at batch-end.
- Backtick-wrapped `**Branch**:`, once that PR's batch pushes - `/read-plan-tasks pr-breakdown` reads the branch name between backticks.

Only `plan-to-issue-tracker` writes `**Issue**:` at export. Wrap the URL in backticks like `**Branch**:`.
The awk parser's `field()` stops at the first period, so it truncates a bare `https://linear.app/...` to `https://linear`.

Plans exported before 2026-12-19 carry `**Linear**:` instead. Readers accept it as the same field until 2027-03-19.

Put each field on its own line. Parsers read the first occurrence per PR. Reviewers can read any prose that follows.

`**Tasks**:` shortcut links to the shipped tasks, such as `[Task 1]` and `[Task 2]`, so a reader can reach the appendix entries directly. `**Depends on**:` `none` or the PR numbers (`PR-1, PR-2`).

List the criteria delivered in the `**Covers**:` field from the template, and the `T<k>` test tags of the PR's listed tasks in the `**Tests**:` field beside it.

`**Gates**:` the no-code `[Gate]` task numbers and the pre-merge or pre-deploy checks this PR waits on (`3`), else `none`.

When any PR has a real dependency, put a Mermaid PR-dependency DAG validated by `mmdc` before the PR headings. Otherwise write `N/A - no PR dependencies`.

## Decision logs

Read [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md) when writing or editing a decision log.
