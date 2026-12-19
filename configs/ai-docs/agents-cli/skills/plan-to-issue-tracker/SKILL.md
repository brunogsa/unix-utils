---
name: plan-to-issue-tracker
description: "Export an approved plan_[slug].md to Linear, Jira or GitHub, one issue per plan PR. USE when the user says 'export the plan to Linear/Jira/GitHub', 'create issues from the plan' or 'sdd-to-linear', or to-plan offers it. Writes issues, blocked-by links, decision comments and the container description, and records issue URLs in the plan."
---

# Plan To Issue Tracker

Export `plan_<slug>.md` to an issue tracker as one issue per plan PR, filled with the user's own taxonomy and content.

The direction is plan to tracker only. Nothing re-derives the plan from the tracker, because the plan stays the source of truth for what a tracker cannot carry: decision log, dependency graph, planned tests.

Make every tracker call through the [issue-tracker](../issue-tracker/SKILL.md) skill's operations, naming the tracker each time. Never call a tracker's tools directly, and never delegate to `core:to-issue` or `sdd:export-linear`.

Why: issue-tracker owns each tracker's exact calls, and both refused skills impose a verbose body and their own structure where the user wants the plan's task content carried across unchanged.

A container is where the issues land: a Linear initiative or project, a Jira project or epic, a GitHub repo or Projects v2 project.

## Usage

`/plan-to-issue-tracker [path] [--auto]` - the path to `plan_<slug>.md`. With none given, use the plan `to-plan` just wrote, else ask for the path.

`--auto` takes the invocation as the export approval and asks nothing. A missing tracker or container stops the run with an error naming the input (`tracker` or `container`). An AI judge settles every other choice, per each step below.

## Process

### 1. Pre-flight: resolve the tracker and check access

Read the tracker from the plan's document-level `Issues:` line, `Issues: <tracker> \`<container URL>\``, where the tracker is `linear`, `jira` or `github`.

A legacy `Linear: \`<URL>\`` line means tracker `linear` with that container. Accept it until 2027-03-19, when plans written before the rename have all been exported.

Check the tracker's access before any other tracker call:

- `linear`: run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-enabled-modules.py` through the `~/.claude` symlink and read its `linear=` line. Never edit the symlink target to change the result.

- `jira` or `github`: run issue-tracker's Check access. It returns `ok` or the missing prerequisite: the jira-cli skill's environment, or a `gh auth status` login.

A tracker without access gets no question about exporting at all. Say which prerequisite is missing and stop, with zero tracker calls.

Why ask only when present: a question about a tracker the machine cannot reach offers a choice that cannot be taken.

With access to a tracker the plan named, ask once in an ask-me call (the glossary's "ask me"), recommended answer first, whether to export the plan to that tracker. Keep a free-text "something else" option open. `--auto` skips this question.

When the plan names no tracker, ask once in one ask-me call for the tracker, the container and the team, with a "do not export" option that replaces the export question. Take container and team as a URL or name, since the taxonomy cannot be read before the tracker is known. Then run the access check on the answered tracker.

Under `--auto`, a plan with no tracker stops the run with an error naming `tracker`.

A declined answer means no tracker call anywhere in the run.

### 2. Read the plan and count its PRs

Request the PR breakdown from [read-plan-tasks](../read-plan-tasks/SKILL.md) using the approved plan path. Use the returned task IDs and branches to select the corresponding plan text and its `**Issue**:` fields, or legacy `**Linear**:` fields until 2027-03-19. Stop on a parser error before any tracker write.

A PR Breakdown holding zero PRs produces zero tracker writes. Say so and stop, never inventing a catch-all issue.

Why: an invented issue maps to no PR, so the one-issue-per-PR link the reader relies on breaks.

### 3. Read the live taxonomy

Read the tracker with issue-tracker's Read taxonomy before any write: teams, containers, labels, and milestones for the chosen container.

A kind the tracker returns `unsupported` for, such as teams on Jira and GitHub, is skipped and never asked about.

Never hardcode a label value. Derive the candidate values from what Read taxonomy returns.

Why: label values change in the tracker, and a value this file named would go stale silently.

Ask the user once, in one ask-me call with a recommended answer first, for the container and the team, unless the plan's `Issues:` line or step 1's answer already names the container. Resolve a container or team answered as a name against the taxonomy, and ask again only when it matches none or several.

Under `--auto`, a missing container stops the run with an error naming `container`.

### 4. Resolve each PR's labels

Apply this step only when the tracker's live labels hold the `Application` and `Issue Type` groups. Jira and GitHub labels are flat, so there a PR gets no label rather than a guessed one, and the report says so.

Each group is single-select, so exactly one value of each lands per issue:

- `Application`.

- `Issue Type`.

Derive each PR's value from the tasks that roll into it.

Never set `Issue Origin`. Acme's own plugins and skills own that field.

Milestone: set one only where the PR is a feature and the tracker has milestones. Leave it empty for a non-feature PR.

**Ask per ambiguous PR.** Ask when the PR's tasks span two or more `Application` values, or no `Issue Type` value clearly applies.

- List the candidates you derived, recommended one first, and ask which single value to use. Under `--auto`, use the recommended one and name it in the report.

- Write that PR's issue only once answered.

- Keep going with the other PRs meanwhile, so the unambiguous ones still land in the same run.

- Never question a PR whose labels resolve unambiguously.

Why: writing both values would violate the single-select group, and aborting the run would block PRs that had no ambiguity.

### 5. Write one issue per PR

Read [`references/issue-write-rules.md`](references/issue-write-rules.md) before the first write. It holds the body shape, the idempotent re-run match, and the status check.

Create exactly one issue per PR, in the plan's order, through issue-tracker's Create issue or Update fields. Never collapse several PRs into one issue and never add an extra one, with one exception: a `[Clarify]` task gets its own issue besides the PRs'.

Why: a clarify task sits in no PR, so without its own issue nothing in the tracker could block the PRs that wait on the answer.

Export a clarify issue by these rules:

- Title is the heading text after `### N. `, keeping the `[Clarify]` tag, so a re-run's title search finds the title it wrote. Body is the task's body entry.

- Derive `Application` and `Issue Type` from the live taxonomy like a PR's, and ask per ambiguous case as in step 4. Never invent a value.

- Set no milestone.

- After create, write its URL into the task's own `**Issue**:` field, wrapped in backticks.

Set the container, the team where the tracker has teams, the labels from step 4, and the milestone where the PR is a feature.

The body carries the tasks that roll into that PR, in the user's own content shape, never Acme's suggested body.

Write every issue in PT-BR. For a non-PT-BR plan entry, settle the translated title and body before export and use that same title for lookup and creation. Preserve tags, identifiers and task structure.

After each successful create, write that issue's URL into the plan's `**Issue**:` field for that PR, wrapped in backticks. Where the entry still holds a legacy `**Linear**:` field, rename it to `**Issue**:` in the same write.

Why backticks: the plan parser's field reader ends a value at the first period, so a bare `https://linear.app/...` truncates at `https://linear`.

After the run's first issue lands, write the plan's document-level line as `Issues: <tracker> \`<container URL>\``, replacing a legacy `Linear:` line.

A run that writes zero issues writes no `Issues:` line, matching the zero-PR rule.

Once every issue this run creates exists, mirror the plan's dependency graph: for writable targets only, write each PR's `Depends on` through issue-tracker's Link blocked-by on that PR's issue.

Also, on each writable PR issue holding at least 1 task whose `**Depends on**:` lists a clarify task, link it blocked by that clarify task's issue.

Write relations only after all the issues exist, because a relation needs both endpoints.

Read each relation back with issue-tracker's Read blocked-by to verify it landed.

Use the validate operation of [read-plan-tasks](../read-plan-tasks/SKILL.md) before export. Its success confirms the plan's PR graph, task graph and projection agree.

Why: trackers document no cycle detection and no depth limit on blocked-by links, so rejecting cyclic or inconsistent graphs locally keeps an uncheckable cycle out of the tracker.

Once the issues exist, skip handed-back issues and write each writable PR's decisions as one issue-tracker Comment on that PR's issue.

The comment carries the decisions recorded in the tasks that roll into that PR, and the alternatives each one discarded.

Pass a mermaid block inside a decision through unchanged. Linear and GitHub render a `mermaid` fenced block, and elsewhere it stays readable as code.

A PR whose tasks record no decision gets no comment at all, never an empty or placeholder one.

Then set the container description from `spec_<slug>.md` when it sits beside the plan, through issue-tracker's Read container description and Update container description.

Take its `## Background / Context` and `## Functional Decisions` sections.

Read the current description first. Where it is non-empty and no previous run of this export wrote it, hand it back to the user with the container URL and write nothing, the same rule as an in-flight issue.

Where no spec exists, the export still runs and the description stays as the user set it, never overwritten with plan-derived filler. Where the tracker returns `unsupported`, skip the description and report it.

Why: a colleague opening any one issue reaches the reasoning behind the whole project without the plan file.

Write the comments and the container description in PT-BR, the same rule as the issues.

### 6. Handle failure

**A failed issue create or update stops the export.**

- Report which PRs got issues and which did not.

- Write the `**Issue**:` field for issues successfully created or uniquely verified as existing matches.

- Never retry silently. Offer the retry to the user instead.

- Apply the same rule to a blocked-by link whose blocking PR or clarify task has no issue, because the export stopped early or that PR was skipped.

- Name that specific relation, finish the rest of the export, and never report a clean export over a partial one.

- Record a rejected comment or container-description write and continue the remaining eligible operations.

- Name the specific comment, by its PR, or the description that did not land, and finish the rest of the export.

**A tracker failure degrades, never aborts.** This covers a disconnected tool, a call that times out or never responds, a 5xx, and an auth or permission rejection.

A failure on a call that would have written, an issue create or update, is a write failure first, so the stop-and-report rule above wins. Degrade only when no write was ever possible: the tracker is unreachable, or it rejected the run before its first write.

- Degrade to the user's own path without a tracker: the plan file alone, which is complete without one.

- Report the degradation loudly, naming the failed call.

- Continue the run. Never abort and never fail closed.

Why: the plan works identically with no tracker at all, so losing it costs a projection, never the work.

### 7. Report the tree

End by reporting every URL the run created as a nested bullet tree in the plan's own order. Put the container at the root and each PR's issue beneath it.

Flag separately each issue handed back for being In Progress, In Review or Done, and each PR that got no issue.

Also list each blocked-by link left unwritten, naming both ends (two PRs, or a PR and a clarify task), so a partial tree is never read as clean.

Name too each rejected comment or container-description write, each step skipped as `unsupported`, and each label choice `--auto` made, for the same reason.

Why: the reader walks from plan to tracker without opening it.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
