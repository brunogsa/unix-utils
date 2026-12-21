---
name: plan-to-issue-tracker
description: "Export a plan_[slug].md to Linear, Jira or GitHub, one issue per plan PR. USE for 'export the plan to Jira/Linear', 'create issues from the plan', 'sdd-to-linear', or to-plan's offer. Writes issues, links and comments; records URLs in the plan."
---

# Plan To Issue Tracker

Export one issue per PR in `plan_<slug>.md` using the user's content and the way they organize issues in the tracker.

Export only from the plan to the tracker. Never reconstruct the plan from the tracker.

The plan preserves the decision log, dependency graph and planned tests that the tracker cannot represent.

Make every tracker call through the [issue-tracker](../issue-tracker/SKILL.md) skill's operations, naming the tracker each time. Never call a tracker's tools directly, and never delegate to `core:to-issue` or `sdd:export-linear`.

The issue-tracker skill defines the calls for each tracker. Both other skills replace the plan's task structure with their own longer issue bodies.

A container can be a Linear initiative or project, a Jira project or epic, or a GitHub repo or Projects v2 project.

## Usage

Run `/plan-to-issue-tracker [path] [--auto]` with the path to `plan_<slug>.md`.

If the path is missing, use the plan `to-plan` just wrote. Ask for the path if neither is available.

Running with `--auto` approves the export. Ask no questions.

If the tracker or container is missing, stop with an error naming the input (`tracker` or `container`).

An AI judge settles every other choice as described below.

## Process

### 1. Pre-flight: resolve the tracker and check access

Read the tracker from the plan's document-level `Issues:` line, `Issues: <tracker> \`<container URL>\``, where the tracker is `linear`, `jira` or `github`.

A legacy `Linear: \`<URL>\`` line means tracker `linear` with that container. Accept it until 2027-03-19.

Check access before making any other call to the tracker.

- `linear`: run `~/unix-utils/configs/agents-cli/scripts/get-enabled-modules.py` through the `~/.claude` symlink and read its `linear=` line. Never edit the symlink target to change the result.

- `jira` or `github`: run issue-tracker's Check access. It returns `ok` or the missing prerequisite.

If access fails, name the missing prerequisite and stop. Do not ask about exporting or make any tracker calls.

The user cannot export to a tracker this machine cannot reach.

If the plan names a tracker and access succeeds, ask once whether to export to it. Use the [client question tool](../personal-environment/SKILL.md).

Put the recommended answer first and include a free-text "something else" option. `--auto` skips this question.

If the plan names no tracker, ask for the tracker, container and team together in one ask-me call. Include "do not export" so the user can decline in the same call.

Accept a URL or name for the container and team. You can only list the options once you know which tracker to use. Then check access to the selected tracker.

Under `--auto`, a plan with no tracker stops the run with an error naming `tracker`.

If the user declines, make no tracker calls during the run.

### 2. Read the plan and count its PRs

Request the PR breakdown from [read-plan-tasks](../read-plan-tasks/SKILL.md) using the approved plan path.

Use the returned task IDs and branches to select the corresponding plan text and its `**Issue**:` fields, or legacy `**Linear**:` fields until 2027-03-19.

If the parser reports an error, stop before writing anything to the tracker.

If the PR Breakdown lists zero PRs, report zero tracker writes and stop. Never invent a catch-all issue.

A catch-all issue would break the one-to-one mapping between issues and PRs.

### 3. Read the live taxonomy

Before writing, use issue-tracker's Read taxonomy to get the teams, containers, labels and milestones for the chosen container.

Skip anything the tracker marks `unsupported`, such as teams on Jira and GitHub. Never ask about it.

Use Read taxonomy to find the available labels. Never hardcode them.

The tracker can change label values without warning.

Unless the plan's `Issues:` line or step 1's answer names the container, ask for the container and team in one ask-me call. Put the recommended answer first.

Match container or team names against the taxonomy. Ask again only if a name has zero or multiple matches.

Under `--auto`, a missing container stops the run with an error naming `container`.

### 4. Resolve each PR's labels

Apply this step only when the tracker's live labels include the `Application` and `Issue Type` groups.

Jira and GitHub have no label groups. Leave the PR unlabeled there and report why.

Choose exactly one value per issue for each single-select group.

- `Application`.

- `Issue Type`.

Derive each value from the PR's tasks.

Never set `Issue Origin`. Acme's plugins and skills manage that field.

Set a milestone only for feature PRs on trackers that support milestones. Leave it empty for other PRs.

**Ask separately for each PR with unclear labels.** Ask when the tasks span two or more `Application` values or no `Issue Type` value clearly applies.

- List the candidates you derived, recommended one first, and ask which single value to use. Under `--auto`, use the recommended one and name it in the report.

- Wait for the answer before writing that PR's issue.

- Continue with other PRs while waiting so the run still exports those with clear labels.

- Never ask about a PR if its labels are clear.

Each group accepts one value. Other PRs can proceed while the user resolves an ambiguous label.

### 5. Write one issue per PR

#### Match each issue before writing

Translate titles into PT-BR before lookup. Use the same title for creation. Check each PR in this order.

- **The PR has an `**Issue**:` field, or a legacy `**Linear**:` field until 2027-03-19.** Read that issue by the URL and treat it as the match. Never create a second one.

- **The field is absent.** Search by title within the chosen container, through issue-tracker's List or search issues, before creating anything.

- **The search finds one issue.** Treat it as the match and write its URL into the field.

- **The search finds none.** Create the issue.

- **The search finds several.** List each issue with its status and ask the user which one belongs to this PR.

- **Several matches under `--auto`.** Report the candidates and write nothing for that PR. Choosing the wrong match would overwrite another issue.

A clarify issue matches in the same order, using the task's own `**Issue**:` field first, then a title search.

A tracker title can change. The URL in the plan still identifies the issue.

#### Check whether you can update the match

Check the matched issue's status before making any changes.

- **Backlog, Todo, or another status before work starts.** Update it from the plan, or skip it when the plan's content already matches.

- **In Progress, In Review, Done, or a tracker's equivalent such as a closed GitHub issue.** Never assume and never overwrite.

- **Handing it back.** Flag the issue to the user with its URL and status, and write nothing to it.

Updating an issue from the plan can erase work that someone added in the tracker.

If you do not recognize the status, treat the issue as work in progress. Give the user its URL and status and leave it unchanged.

#### Issue titles and bodies

Work through PRs in plan order. Use issue-tracker's Create issue or Update fields so each PR has exactly one issue.

Never combine PRs. The only extra issues are for `[Clarify]` tasks, one per task.

A clarify task belongs to no PR. It needs its own issue to block the PRs waiting for an answer.

Use the following rules for each clarify issue.

- Use the heading text after `### N. ` as the title. Keep `[Clarify]` so later title searches match. Use the task's body entry as the issue body.

- Choose `Application` and `Issue Type` from the tracker's current labels as you would for a PR. Follow step 4 for unclear cases. Never invent a value.

- Set no milestone.

- After creating the issue, write its URL in backticks in the task's own `**Issue**:` field.

Set the container, the team where the tracker has teams, the labels from step 4, and the milestone where the PR is a feature.

Use the PR title from the plan. Copy the full plan entry for each task listed under `**Tasks**:`, preserving its structure. Never substitute Acme's suggested body.

Keep the decision log, dependency graph and appendix out of the issue body.

Write every issue in PT-BR. For a plan entry in another language, finalize the translated title and body before export.

Preserve tags, identifiers and task structure.

After creating each issue, write its URL in backticks in the PR's `**Issue**:` field in the plan.

If the entry still uses `**Linear**:`, rename it to `**Issue**:` in the same write.

Without backticks, the parser stops at the first period and reads `https://linear.app/...` as `https://linear`.

After writing the first issue, set the plan's document-level line to `Issues: <tracker> \`<container URL>\``, replacing a legacy `Linear:` line.

Leave `Issues:` untouched if the run writes no issues.

#### Dependencies and decisions

Once all issues exist, use issue-tracker's Link blocked-by to copy each PR's `Depends on` relations to its issue. Add links only to issues you may update.

For each PR issue you may update, check every task's `**Depends on**:` field. If it lists a clarify task, mark the PR issue as blocked by that clarify issue too.

Wait until all issues exist before adding links. Each link needs both the blocked issue and the issue blocking it.

Verify each relation with issue-tracker's Read blocked-by.

Use the validate operation of [read-plan-tasks](../read-plan-tasks/SKILL.md) before export. A successful check confirms that the dependencies between PRs match the dependencies between their tasks.

Trackers do not say whether they detect circular dependencies or limit the length of dependency chains. Local validation catches cycles and inconsistent dependencies before export.

Once the issues exist, skip those you returned to the user unchanged. For each PR issue you may update, post the PR's decisions in one issue-tracker Comment.

Include the decisions recorded in the PR's tasks and the alternatives each decision ruled out.

Copy any Mermaid diagram in a decision unchanged. Linear and GitHub render a `mermaid` fenced block.

If the tasks record no decision, post no comment at all. Never post an empty comment or a placeholder.

Then set the container description from `spec_<slug>.md` when it sits beside the plan, through issue-tracker's Read container description and Update container description.

Take its `## Background / Context` and `## Functional Decisions` sections.

Read the current description first. If it contains text that no previous export wrote, return it to the user with the container URL.

Leave that description unchanged, just as you would an issue where work has already started.

If there is no spec, continue the export without changing the description. If the tracker returns `unsupported`, skip the description and report it.

The description lets colleagues read the project's rationale from any issue without opening the plan.

Write the comments and the container description in PT-BR, the same rule as the issues.

### 6. Handle failure

**Stop the export if the tracker fails to create or update an issue.**

- Report which PRs got issues and which did not.

- Fill in `**Issue**:` for each issue you created or verified as the only existing match.

- Never retry silently. Offer the retry to the user instead.

- If the blocker has no issue, name the blocked-by link you could not create and finish the rest of the export.

- Never report a partial export as complete.

- If the tracker rejects a comment or container description, record the PR or description that failed. Continue with the remaining eligible operations.

**If the tracker is unavailable before any write is possible, continue with the plan alone.**

This includes a disconnected tool, a timeout, no response, a 5xx error, failed authentication or denied permission.

If creating or updating an issue fails, the rule above still takes precedence. Stop and report the failure.

Continue without a tracker only if it was unreachable or rejected the run before the first write was possible.

- Use the plan file alone.

- Tell the user which call failed and that the run will continue without the tracker.

- Continue the run. Never stop or block the remaining work because the tracker is unavailable.

The plan contains all the work even when the tracker cannot display it.

### 7. Report the tree

End by reporting every URL the run created as a nested bullet tree in the plan's own order. Put the container at the root and each PR's issue beneath it.

Flag each issue you left unchanged because it was In Progress, In Review or Done. Separately flag each PR that got no issue.

List every missing blocked-by link so readers can spot incomplete exports. Name both ends of each link (two PRs, or a PR and a clarify task).

List each rejected comment or container description, each step skipped as `unsupported`, and each label choice `--auto` made.

The reader can check the export against the plan without opening the tracker.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it. Follow the steps above and regenerate the diagram whenever the flow changes.
