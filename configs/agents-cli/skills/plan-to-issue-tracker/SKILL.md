---
name: plan-to-issue-tracker
description: "Export a plan_[slug].md to Linear, Jira or GitHub, one issue per plan PR. USE for 'export the plan to Jira/Linear', 'create issues from the plan', 'sdd-to-linear', or to-plan's offer. Writes issues, links and comments; records URLs in the plan."
---

# Plan To Issue Tracker

Export one issue per PR in `plan_<slug>.md` using the user's taxonomy and content.

Export only from the plan to the tracker. Never reconstruct the plan from the tracker.
The plan preserves the decision log, dependency graph and planned tests that the tracker cannot represent.

Make every tracker call through the [issue-tracker](../issue-tracker/SKILL.md) skill's operations, naming the tracker each time. Never call a tracker's tools directly, and never delegate to `core:to-issue` or `sdd:export-linear`.

The issue-tracker skill defines the calls for each tracker. Both other skills replace the plan's task structure with their own longer issue bodies.

A container can be a Linear initiative or project, a Jira project or epic, or a GitHub repo or Projects v2 project.

## Usage

Run `/plan-to-issue-tracker [path] [--auto]` with the path to `plan_<slug>.md`.
If the path is missing, use the plan `to-plan` just wrote. Ask for the path if neither is available.

With `--auto`, the invocation counts as export approval. Ask no questions.
If the tracker or container is missing, stop with an error naming the input (`tracker` or `container`).
An AI judge settles every other choice as described below.

## Process

### 1. Pre-flight: resolve the tracker and check access

Read the tracker from the plan's document-level `Issues:` line, `Issues: <tracker> \`<container URL>\``, where the tracker is `linear`, `jira` or `github`.

A legacy `Linear: \`<URL>\`` line means tracker `linear` with that container. Accept it until 2027-03-19.

Check the tracker's access before any other tracker call:

- `linear`: run `~/unix-utils/configs/agents-cli/scripts/get-enabled-modules.py` through the `~/.claude` symlink and read its `linear=` line. Never edit the symlink target to change the result.

- `jira` or `github`: run issue-tracker's Check access. It returns `ok` or the missing prerequisite.

If access fails, name the missing prerequisite and stop. Do not ask about exporting or make any tracker calls.

The user cannot export to a tracker this machine cannot reach.

If the plan names a tracker and access succeeds, ask once whether to export to it. Use the glossary's "ask me" tool.
Put the recommended answer first and include a free-text "something else" option. `--auto` skips this question.

If the plan names no tracker, request the tracker, container and team in one ask-me call. Include "do not export" in place of a separate export question.
Accept a URL or name for the container and team because reading the taxonomy requires a known tracker. Then check access to the selected tracker.

Under `--auto`, a plan with no tracker stops the run with an error naming `tracker`.

A declined answer means no tracker call anywhere in the run.

### 2. Read the plan and count its PRs

Request the PR breakdown from [read-plan-tasks](../read-plan-tasks/SKILL.md) using the approved plan path.
Use the returned task IDs and branches to select the corresponding plan text and its `**Issue**:` fields, or legacy `**Linear**:` fields until 2027-03-19.
Stop on a parser error before any tracker write.

If the PR Breakdown lists zero PRs, report zero tracker writes and stop. Never invent a catch-all issue.

A catch-all issue would break the one-to-one mapping between issues and PRs.

### 3. Read the live taxonomy

Before writing, use issue-tracker's Read taxonomy to get the teams, containers, labels and milestones for the chosen container.

Skip anything the tracker marks `unsupported`, such as teams on Jira and GitHub. Never ask about it.

Get candidate label values from Read taxonomy. Never hardcode them.

The tracker can change label values without warning.

Unless the plan's `Issues:` line or step 1's answer names the container, ask for the container and team in one ask-me call. Put the recommended answer first.
Match container or team names against the taxonomy. Ask again only if a name has zero or multiple matches.

Under `--auto`, a missing container stops the run with an error naming `container`.

### 4. Resolve each PR's labels

Apply this step only when the tracker's live labels include the `Application` and `Issue Type` groups.
Jira and GitHub use flat labels. Leave the PR unlabeled there and report why.

Choose exactly one value per issue for each single-select group.

- `Application`.

- `Issue Type`.

Derive each value from the PR's tasks.

Never set `Issue Origin`. Acme's own plugins and skills own that field.

Set a milestone only for feature PRs on trackers that support milestones. Leave it empty for other PRs.

**Ask per ambiguous PR.** Ask when the PR's tasks span two or more `Application` values, or no `Issue Type` value clearly applies.

- List the candidates you derived, recommended one first, and ask which single value to use. Under `--auto`, use the recommended one and name it in the report.

- Write that PR's issue only once answered.

- Continue with other PRs while waiting so the run still exports those with clear labels.

- Never question a PR whose labels resolve unambiguously.

Why: writing both values would violate the single-select group, and aborting the run would block PRs that had no ambiguity.

### 5. Write one issue per PR

Before the first write, read [`references/issue-write-rules.md`](references/issue-write-rules.md) for the issue format, how to match existing issues on repeat runs, and which statuses allow updates.

Create exactly one issue per PR in plan order through issue-tracker's Create issue or Update fields.
Never combine PRs. The only extra issues are for `[Clarify]` tasks, one per task.

A clarify task belongs to no PR. It needs its own issue to block the PRs waiting for an answer.

Export a clarify issue by these rules:

- Use the heading text after `### N. ` as the title. Keep `[Clarify]` so later title searches match. Use the task's body entry as the issue body.

- Derive `Application` and `Issue Type` from the live taxonomy like a PR's, and ask per ambiguous case as in step 4. Never invent a value.

- Set no milestone.

- After creating the issue, write its URL in backticks in the task's own `**Issue**:` field.

Set the container, the team where the tracker has teams, the labels from step 4, and the milestone where the PR is a feature.

Use the PR's tasks in the user's format for the body. Never substitute Acme's suggested body.

Write every issue in PT-BR. For a plan entry in another language, finalize the translated title and body before export.
Use the same translated title for lookup and creation. Preserve tags, identifiers and task structure.

After creating each issue, write its URL in backticks in the PR's `**Issue**:` field in the plan.
If the entry still uses `**Linear**:`, rename it to `**Issue**:` in the same write.

Without backticks, the parser stops at the first period and reads `https://linear.app/...` as `https://linear`.

After writing the first issue, set the plan's document-level line to `Issues: <tracker> \`<container URL>\``, replacing a legacy `Linear:` line.

A run that writes zero issues writes no `Issues:` line, matching the zero-PR rule.

Once all issues exist, use issue-tracker's Link blocked-by to copy each PR's `Depends on` relations to its issue. Write only to writable targets.

If any task in a writable PR issue lists a clarify task in `**Depends on**:`, also mark the PR issue as blocked by that clarify issue.

Write relations only after all the issues exist, because a relation needs both endpoints.

Verify each relation with issue-tracker's Read blocked-by.

Use the validate operation of [read-plan-tasks](../read-plan-tasks/SKILL.md) before export. Its success confirms the plan's PR graph, task graph and projection agree.

Trackers document neither cycle detection nor depth limits for blocked-by links. Local validation catches cycles and inconsistent graphs before export.

Once the issues exist, skip handed-back issues and write each writable PR's decisions as one issue-tracker Comment on that PR's issue.

Include the decisions recorded in the PR's tasks and the alternatives each decision ruled out.

Pass a mermaid block inside a decision through unchanged. Linear and GitHub render a `mermaid` fenced block.

A PR whose tasks record no decision gets no comment at all, never an empty or placeholder one.

Then set the container description from `spec_<slug>.md` when it sits beside the plan, through issue-tracker's Read container description and Update container description.

Take its `## Background / Context` and `## Functional Decisions` sections.

Read the current description first. If it contains text that no previous export wrote, return it to the user with the container URL.
Leave it unchanged, as you would an in-flight issue.

If there is no spec, continue the export without changing the description. If the tracker returns `unsupported`, skip the description and report it.

The description lets colleagues read the project's rationale from any issue without opening the plan.

Write the comments and the container description in PT-BR, the same rule as the issues.

### 6. Handle failure

**A failed issue create or update stops the export.**

- Report which PRs got issues and which did not.

- Write the `**Issue**:` field for issues successfully created or uniquely verified as existing matches.

- Never retry silently. Offer the retry to the user instead.

- For a blocked-by link whose blocking side has no issue, name that relation and finish the rest of the export.

- Never report a clean export over a partial one.

- If the tracker rejects a comment or container description, record the failure and continue the remaining eligible operations.
  Identify the comment by its PR or name the description that failed.

**If the tracker is unavailable before any write is possible, continue with the plan alone.**
This covers a disconnected tool, a timeout or no response, a 5xx, and an authentication or permission rejection.

If an issue create or update fails, the stop-and-report rule above takes precedence.
Continue without a tracker only if it was unreachable or rejected the run before the first write was possible.

- Use the plan file alone.

- Tell the user which call failed and that the run will continue without the tracker.

- Continue the run. Never abort and never fail closed.

The plan contains all the work even when the tracker cannot display it.

### 7. Report the tree

End by reporting every URL the run created as a nested bullet tree in the plan's own order. Put the container at the root and each PR's issue beneath it.

Flag separately each issue handed back for being In Progress, In Review or Done, and each PR that got no issue.

Also list each blocked-by link left unwritten, naming both ends (two PRs, or a PR and a clarify task), so a partial tree is never read as clean.

List each rejected comment or container description, each step skipped as `unsupported`, and each label choice `--auto` made.

The reader can check the export against the plan without opening the tracker.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it. Follow the steps above and regenerate the diagram whenever the flow changes.
