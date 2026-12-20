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

Test titles designed before implementation - bodies come during each RED-GREEN cycle. Review before coding starts.

Titles follow `test-standards`' title rules - domain language, no class, constant or field names - since implementation copies them verbatim.

**Integration tests (outer layer)** - the stable user-facing contract. Design all titles upfront, grouped by scenario class so a thin class is a visible gap:

- **Happy cases** - the expected success paths.
- **Corner cases** - boundary/edge inputs handled deliberately (off-by-one, empty, single-vs-many, precision residue, optional field present/absent).
- **Failure scenarios** - every way it fails: guard rejections, downstream errors, partial success, retry-vs-DLQ classification.

Put each test under its criterion's automated-test tree, using the plan template's file and task tags. The enclosing criterion and task tag tell reviewers what behavior the test proves and who owns it.

The [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py) owns the syntax used by the format and coverage checks.

For prose criteria, record direct-coder diff review as proof. Test any executable behavior the same task delivers.

Plan unit tests for pure helpers only when they are already known, such as a normalizer, parser or validator the design needs.

Tests for helpers pulled on demand during RED-GREEN are designed at the moment the caller first needs them (test-first at the point of pull) - designing them eagerly would force premature signatures.

## Task Breakdown section

Load `task-breakdown` before authoring: it orders tasks (unblockers first, riskiest PoC next), extracts thin contract tasks, splits sub-steps, emits a scratchpad artifact.

Populate from it: order becomes the numbering (execution order), links become each `**Depends on**:` (`none`, a lone `- none` bullet, or one `- Task N` bullet per dependency; never `- none` mixed with `- Task N`), sub-steps become the title breadcrumb and commit sketch.

Lead with a task-dependency DAG (mermaid, `mmdc`-validated) when a task names a real dependency; else `N/A - no task dependencies`.

Use one entry per task in the appendix, including its details. A single entry keeps dependencies, proof and files together for execution.

Group each TDD task's units by layer, innermost first, in the entry's optional `**Layers (innermost first)**:` field, one line per layer naming its units. `implement` runs each layer through the three-step TDD chain, so a task with no grouping runs as one layer.

Each task produces, per layer, a RED commit holding the tests and then a GREEN commit holding the code and its IaC/docs. At execution, trivial drift belongs in the GREEN commit; other drift, refactor, Scout and review follow-ups get their own commits; a substantial addition becomes a new peer task. Refactors stay isolated tasks.

**Clarify task**: a question only an external party (another team, a vendor) can answer becomes `### N. [Clarify] <question to settle>`. It shares the no-base-commit exception with `[Gate]` tasks.

- Its entry holds `**Depends on**:`, a `**Brief Description**:` naming who answers, `**Tests (planned)**: N/A - clarify task, no code`, and no commit sketch.

- Its entry lists each question with the link to where it was asked, the premise the plan proceeds on, and what a contrary answer reopens (tasks and reads named).

- Its entry also holds the backtick-wrapped `**Issue**:` field `plan-to-issue-tracker` writes, like a PR's.

- List it under no PR's `**Tasks**:` - `/read-plan-tasks validate-projection` rejects that, since the task has no commit.

- Each dependent lists it as a `- Task N` bullet under `**Depends on**:`; that dependency is satisfied outside the PR graph.

- Its acceptance criterion is "the answer is recorded in the plan's Technical Decisions log". Its Verification is "the tracker issue is closed with the answer".

- The block is enforced in the issue tracker, not locally: `implement` treats a dependency outside the current PR as satisfied and never checks it.

**Gate task**: a task with no code - a Stage proof of concept, a read-only query, a team notice, a prod check - is the other exception to "Each task produces, per layer, a RED commit and then a GREEN commit".

- [Instruction] Head a gate task `### N. [Gate] <check to run>`, with `**Tests (planned)**: N/A - gate task, no code`.
  - [Why] Only a `[Gate]` or `[Clarify]` heading tag exempts a task from the missing-PR check.

- [Instruction] Name a gate task under the `**Gates**:` of each PR it guards, never under a PR's `**Tasks**:`.
  - [Why] It has no commit, so `/read-plan-tasks validate-projection` rejects it under `**Tasks**:`.

Sub-step breadcrumb: optional, semicolon-separated parenthetical after the title - `### N. Title (sub-step; sub-step)`; keep ~4 items, else split the task.

**Brief Description**: a short paragraph of at most 4 sentences, or a bullet list of one sentence per bullet - never a longer prose block.

Commit sketch line: `` `<repo>` - `type(scope): subject` `` - repo path, Conventional Commits subject. Add a second line only when the task naturally produces two commits (e.g. "introduce helper" + "replace callers"), else omit.

Field placement, the `**Tests (planned)**` opt-outs and the `Commits (sketch, minimum)` floor live in [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md).

## PR Breakdown section

Split past one-plan-one-PR when the work is too large to review well in one sitting. Felt size (guide, not gate): defect-detection drops sharply past ~400 diff lines, falls off above ~600 (SmartBear/Cisco, Google). No code exists yet - estimate by feel, never a line number.

Splitting rules:
- Vertical, never horizontal - each PR ships its own tests+code+docs+infra; never "PR-1 = tests, PR-2 = code."
- Sequence by `task-breakdown`'s priorities - unblockers and riskiest PoC first.
- Don't over-split (~50-line floor) - catch one giant PR, not many tiny ones.

PR slicing (set by the user on 2026-11-06; replaces the earlier "prefer independent PRs; a dependent sequence is fine" and "each PR independently reviewable/mergeable, in order if dependent" bullets). `plan-reviewer` checks each:

- [Instruction] Make each PR one deliverable the author can explain to their team in one paragraph, stated as what changes for the team or the systems, not as code.
  - [Why] One PR mixed five deliverables. Regrouping yielded 13 PRs of equal or smaller size.

- [Instruction] Add no code that has no caller until a later PR; ship a constant, type, or schema in the PR that first uses it.
  - [Why] PR-1 shipped constants and an OpenAPI schema before a caller existed to demonstrate their behavior.

  - [Example] Bad: PR-1 adds a constant and an OpenAPI schema, and PR-3 first calls them. Good: PR-3 adds the constant, the schema, and the call.

- [Instruction] Make each PR deployable to prod by itself once its gate has run, and merge it into the main branch, never into a long-lived feature branch that ships at once.
  - [Why] A single release branch makes all seven PRs wait when any one PR blocks.

- [Instruction] Make a PR depend only on PRs whose code it calls; never chain PRs in sequence for ordering alone.
  - [Why] A PDP decision blocked every PR above PR-2. Regrouping cut the longest chain from eight to four.

- [Instruction] If a PR's refactors total over 2 files or 64 lines (insertions plus deletions), give them their own PR ahead of the behavior PR; else they stay isolated commits there.
  - [Why] A refactor inside a behavior PR hides the behavior change; a refactor-only PR reviews as "existing tests pass".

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
  - [Why] Review poses this question for a Medium or High PR, so the answer written at planning time spares a finding later.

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

Only `plan-to-issue-tracker` writes `**Issue**:`, at export time, its issue URL wrapped in backticks like `**Branch**:`. The awk parser's `field()` ends a value at the first period, so a bare `https://linear.app/...` truncates at `https://linear`.

Plans exported before 2026-12-19 carry `**Linear**:` instead. Readers accept it as the same field until 2027-03-19.

Each field is its own line; parsers read the first found per PR. Free prose after is for the reviewer.

`**Tasks**:` shortcut links to the shipped tasks, such as `[Task 1]` and `[Task 2]`, so a reader can reach the appendix entries directly. `**Depends on**:` `none` or the PR numbers (`PR-1, PR-2`).

List the criteria delivered in the `**Covers**:` field from the template, and the `T<k>` test tags of the PR's listed tasks in the `**Tests**:` field beside it.

`**Gates**:` the no-code `[Gate]` task numbers and the pre-merge or pre-deploy checks this PR waits on (`3`), else `none`.

Lead the PR headings with a PR-dependency DAG (mermaid, `mmdc`-validated) when any PR names a real dependency; else `N/A - no PR dependencies`.

## Decision logs

The decision-log conventions live in [`plan-task-details-and-decisions.md`](plan-task-details-and-decisions.md); read it when writing or editing a log.
