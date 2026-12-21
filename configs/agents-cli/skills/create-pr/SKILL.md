---
name: create-pr
description: "Create or update a GitHub PR and its description. Auto-detects spec_[slug].md/plan_[slug].md for context. Optional parent arg stacks it on another PR (base = parent's branch)."
---

# Create Pull Request

## Usage

`/create-pr [<parent>] [--risk-tier-file <path>]`

Pass a PR number or branch as `<parent>` to stack this PR on it. Step 1 resolves the parent.

Use `--risk-tier-file` to supply the risk assessment for [the risk section](references/risk-and-evidence-rendering.md).

## PR body budget rules

Read [`references/pr-page-budget.md`](references/pr-page-budget.md) before drafting or reviewing a PR body. It sets the one-page limit and explains what to cut first.

Load `proof-standards` before choosing evidence sources. Use `pr-proof-section` for the shared section. Apply [the evidence rendering rules](references/risk-and-evidence-rendering.md#verification-evidence) in every draft, even when the agent only drafts.

## Process

**Before step 1, use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` for each of steps 1 through 4.**

- Skip the reminder for step 5. That step runs only under specific conditions, so its reminder would usually remain open.

### 1. Gather context

**CRITICAL: In steps 1 through 4, ask the user questions only during this interview.** Complete the remaining work without waiting for chat replies.

If evidence is missing or a rule leaves room for doubt, choose the most conservative interpretation. Leave the box unchecked or record a caveat, then continue.

**CRITICAL: Start `changes-gatherer` as soon as you know the final base ref.** Gather the remaining information below while it runs.

- Use the default base unless the caller supplies a `<parent>` override.

  - Never use the default base for a stacked PR. The digest would include the parent's commits.

- The gatherer needs only the branch and base for the diff. It can start before the user chooses a spec, plan or `PR-N`.


- Search the top level of the current directory with the globs `spec_*.md plan_*.md`.
  - Use each unique match automatically. If either glob has multiple matches, number its candidates and ask **(A) Spec/plan choice**.

  - If neither matches, use only the changes digest without asking.

- **Find evidence in the current working directory.** Request the manual proof file list from [proof-standards](../proof-standards/SKILL.md). Look for delivery reports separately with the top-level glob `delivery-report_*.md`.
  - Use all manual evidence files for this change. For ambiguous candidates, list them under **(C) Evidence artifacts** and accept multiple selections. Zero means "none".

  - Choose the delivery report separately. Use the only report if there is one. If there are several, ask **(E) Delivery report**.
  - Follow [`references/risk-and-evidence-rendering.md`](references/risk-and-evidence-rendering.md) to present the evidence and handle missing reports.

- **Resolve `<slug>` and `<N>` for the output filename in step 2.** Take `<slug>` from the selected spec or plan filenames. Use their shared slug when both resolve.
  - If neither resolves, use the current branch name and replace each `/` with `-`.
  - If the plan covers a single PR or no plan resolves, omit `_pr<N>` without asking.
  - Count the lines from `/read-plan-tasks pr-breakdown <plan>`, one per `PR-N`. If there are at least two, ask **(B) Which PR-N** and set `<N>` to the answer.

- **Identify the base ref and GitHub base branch.** Get the default ref from `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.
  - For a shortened ref, run `git rev-parse --symbolic-full-name --verify "<base-ref>"` and strip `refs/remotes/origin/` or `refs/heads/` to get the GitHub branch name.

  - If you cannot identify the comparison base, stop before collecting the digest and ask for the intended base ref.

- **Resolve the Jira/Linear ticket ID** for the PR title prefix and `## Jira link` bullet. Follow [`references/ticket-id.md`](references/ticket-id.md) for the rule and question **(D) Ticket ID**.
  - If the caller supplies an ID or "none", never ask again.

- **Accept the caller's answers without asking again.** This includes the ticket ID and approval to update an existing PR body. If approved, skip step 5's confirmation.
  - A dispatched agent cannot ask the user, so the caller answers in its prompt instead.

- **Stack a PR only when the caller supplies `<parent>`.** Use the parent's head branch as the base.
  - Follow [`references/parent-arg.md`](references/parent-arg.md) to identify the parent, limit the digest to this PR and tell the writer about the parent.

- Dispatch `agent(subAgent=changes-gatherer, title=Gather PR changes digest)` in the background as soon as the base is final. Continue the interview while it runs.
  - Give it the base ref, the branch name on origin, and an absolute artifact path (`<scratchpad>/pr-changes.txt`).

  - It writes the full commit log and diff there and returns only the **changes digest** (`references/changes-digest.md`).

  - Step 2 uses the digest. Keep the raw diff out of the main session.

- **Ask (A) through (E) as separate questions in one call.** Use the [client question tool](../personal-environment/SKILL.md).
  - Omit questions already answered. Skip the call if all answers are known.
  - Each question requires its own answer. Combining them forces the user to give one answer for several decisions.

- Once answered, create `./pr_<slug>_pr<N>.ideal.md` with an HTML comment logging each answer.
  - Record spec/plan, PR-N, base, all selected evidence paths, delivery report and ticket in that hidden comment.

  - The comment keeps the answers available after the conversation is compacted. Use it instead of a separate scratchpad.

- **Derive the appendix's section list and use scripts to extract content from the spec and plan.** Read [`references/appendix-derivation.md`](references/appendix-derivation.md) before step 2.

- Finish by collecting the `changes-gatherer` digest. Wait for it before starting step 2.

### 2. Compose the ideal description - density, page fit, and evidence

**CRITICAL: The main session coordinates the work. Only the agent writes the prose and returns the finished file.**

- Dispatch `agent(subAgent=pr-writer, title=Compose ideal PR description)` in the background. Wait for its file before starting step 3.
  - Pass the digest, spec/plan paths, selected evidence paths, delivery report, ticket, appendix sections, output path and any `<parent>`. Use "none" for absent inputs.

  - Tell it to read the resolved proof sources and apply [the rendering rules](references/risk-and-evidence-rendering.md#verification-evidence), including when manual evidence is "none".

  - Give the writer the exact base and head commits, selected proof sources and risk-tier file. It uses the shared workflow in render-only mode.

  - The agent knows how to load its sources, run the extractors and perform the checks. Leave those instructions out of the prompt.

**The agent runs all four checks.** Never repeat them here, edit its prose by hand or file a `[Scout]` for lines it says it cannot split.

**CRITICAL: Use this skill's format for the IDEAL description.** Ignore the repository template until step 3.
- `check-pr-page-fit.py` can enforce a section's budget only if it recognizes the section.

Preserve the file from step 1 and its comment with the resolved answers.

If the digest lacks details for a section, read only the relevant file's diff with `git diff <base> -- <path>`. Never read the full diff.

#### Revert steps and stack position

Include revert steps and stack position in every description. Use the plan entry when available. Otherwise derive them from the diff and open PRs.

Each time `pr-writer` runs, it reads [`references/revert-and-stack.md`](references/revert-and-stack.md) for the rules, including how to handle unknown positions and disagreements with the plan.

#### Default Template

See `references/pr-template.md` for the full template.

See [`references/pr-description-example.md`](references/pr-description-example.md) for a complete example with the appendix derived in step 1.

#### Writing Style

**Give reviewers the context they need.**

Assume reviewers haven't read the spec, plan, ticket or commits. Briefly explain each reference or link to it.

Keep descriptions short for small PRs. Treat this as a guideline.

Read [`references/writing-style.md`](references/writing-style.md) before drafting any section. It covers content, evidence and formatting. `pr-writer` loads it on every dispatch.

### 3. Compose the repo description - density, body size and mermaid

**Never pause for user review here.** Continue as soon as the agent returns the checked file.

**Check `.github/` for a PR template** (`pull_request_template.md`, `PULL_REQUEST_TEMPLATE.md`).

Dispatch `agent(subAgent=pr-finalizer, title=Compose repo PR description)` in the background whether or not a template exists. Wait for its output before step 4.

- Use a fresh agent so it can merge the ideal body and template independently. If a step 4 check fails, rerun only this agent.

- Pass the step 2 file `pr_<slug>_pr<N>.ideal.md`, the repository template path and the output path `./pr_<slug>_pr<N>.final.md`. Include the ticket ID and resolved risk tier.

- If there is no template, tell the agent. It copies the ideal description verbatim into the final body.

- **Never copy the file yourself.** A direct `cp` would bypass the finalizer's checks on `.final.md`.

- The finalizer also returns the PR title. It prefixes the title with `[<ID>] ` when a ticket resolves.
  - Pass that line to step 4 as `--title`. Pass only the title and the body file.

Follow [`references/template-merge.md`](references/template-merge.md) to fill the repository template from the ideal description and place content with no matching section.

**Never apply the one-page check to the final body.** See [`references/pr-page-budget.md`](references/pr-page-budget.md) for the reason.

### 4. Create the draft PR

- Apply the [GitHub Markdown submission checks](../gh-cli-usage/SKILL.md) to the final body before the push, comparing against the untouched repo template when present.

- Before pushing, confirm `pr_<slug>_pr<N>.final.md` exists and contains text. Require the finalizer to report that all required checks passed.

  - If the file is missing or empty, dispatch the step 3 agent again. Never compose a replacement here.

- **With a spec and a plan, run `scripts/check-pr-criteria.py check-body pr_<slug>_pr<N>.final.md <spec> <plan> <PR-N>` before pushing.** On exit 1, redispatch step 3's agent with every reported issue.
  - It fails if Evidências omits or misquotes this PR's criteria or lists another PR's. It also checks for missing stack position or out-of-scope sections.
  - No other gate compares the body with the plan.

- **With a repo template, run `scripts/check-pr-template-headings.py pr_<slug>_pr<N>.final.md <template>` before pushing.** On exit 1, redispatch step 3's agent with every missing or misplaced heading.
  - Exit 2 means the checker failed. Report the error and stop before publishing.
  - The checker inspects the exact body GitHub receives, so it catches template sections lost during the merge.

- **Push the branch here, never earlier, unless the caller says it already pushed the branch.** Use the [feature-branch push form](../commit-standards/SKILL.md), with `-u` when it has no upstream. Never force-push.

  - Pushing publishes the branch and starts CI. An earlier push would leave a remote branch behind if drafting or checks failed.

  - If the caller already pushed, as `implement` does at batch end, leave the push to that caller.

- **Create a draft without pausing for chat approval.** Run `gh pr create --draft --title "<title>" --body-file pr_<slug>_pr<N>.final.md --base <base-branch>`.

  - Use the title the step 3 agent returned for `<title>`. Never write a replacement or omit the flag.
    - Without the flag, `gh` prompts for a title and this session has no interactive terminal.

  - `<base-branch>` is the GitHub branch name from step 1. Omit the flag when empty.
    - For a `<parent>` run, pass the parent's head branch verbatim, including any `origin/` in its name.

  - The user reviews the rendered body on GitHub. Chat approval would cover a different rendering.

  - If `gh pr create` reports an existing open PR for this branch, use its number and continue to step 5.
    - This preserves the work of both drafting agents on a rerun.

- Return the PR URL. The authored description already contains the guide.

### 5. Apply post-push changes

Run step 5 if the user requests a change after the push, step 4 finds an open PR, or a later change affects scope or a documented decision.

Read [`references/post-push-changes.md`](references/post-push-changes.md) for the editing rules, which file to change and how to avoid losing edits on GitHub.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
