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

Read [`references/pr-page-budget.md`](references/pr-page-budget.md) before drafting or reviewing a PR body. It owns the one-page budget and cut order.

Load `proof-standards` before resolving proof sources. Use `pr-proof-section` for the shared section. Apply [the evidence rendering rules](references/risk-and-evidence-rendering.md#verification-evidence) in every draft, including draft-only agent runs.

## Process

**Before step 1, use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` for each of steps 1 through 4.**

- Skip step 5 because it runs only under specific conditions. Its reminder would usually remain open.

### 1. Gather context

**CRITICAL: In steps 1 through 4, ask the user questions only during this interview.** Complete the remaining work without waiting for chat replies.

If evidence is missing or a rule leaves room for doubt, choose the most conservative interpretation. Leave the box unchecked or record a caveat, then continue.

**CRITICAL: Dispatch `changes-gatherer` the moment the base ref is final, then resolve everything else below while it runs.**

- Use the default base unless the caller supplies a `<parent>` override.

  - Never use the default base for a stacked PR. The digest would include the parent's commits.

- The gatherer needs only the branch and base for the diff. It can start before the user chooses a spec, plan or `PR-N`.


- Search the top level of the current directory with the globs `spec_*.md plan_*.md`.
  - Use each unique match automatically. If either glob has multiple matches, number its candidates and ask **(A) Spec/plan choice**.

  - If neither matches, use only the changes digest without asking.

- **Discover proof sources in CWD.** Request the manual proof file list from [proof-standards](../proof-standards/SKILL.md). Discover delivery reports separately with the top-level glob `delivery-report_*.md`.
  - Use all manual evidence files for this change. For ambiguous candidates, list them under **(C) Evidence artifacts** and accept multiple selections. Zero means "none".

  - Resolve delivery reports independently. Use the single report, or ask **(E) Delivery report** to select one from several.
  - [`references/risk-and-evidence-rendering.md`](references/risk-and-evidence-rendering.md) owns rendering and missing-report handling.

- **Resolve `<slug>` and `<N>` for the output filename in step 2.** Take `<slug>` from the selected spec or plan filenames. Use their shared slug when both resolve.
  - If neither resolves, use the current branch name and replace each `/` with `-`.
  - If the plan covers a single PR or no plan resolves, omit `_pr<N>` without asking.
  - Count the lines from `/read-plan-tasks pr-breakdown <plan>`, one per `PR-N`. If there are at least two, ask **(B) Which PR-N** and set `<N>` to the answer.

- **Resolve the base ref and GitHub base branch.** The default ref comes from `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.
  - For a shortened ref, run `git rev-parse --symbolic-full-name --verify "<base-ref>"` and strip `refs/remotes/origin/` or `refs/heads/` to get the GitHub branch name.

  - If no comparison base resolves, stop before digest collection and request the intended base ref.

- **Resolve the Jira/Linear ticket ID** for the PR title prefix and `## Jira link` bullet. Follow [`references/ticket-id.md`](references/ticket-id.md) for the rule and question **(D) Ticket ID**.
  - If the caller supplies an ID or "none", never ask again.

- **Accept the caller's answers without asking again.** This includes the ticket ID and approval to update an existing PR body. If approved, skip step 5's confirmation.
  - A dispatched agent cannot ask the user, so the caller answers in its prompt instead.

- **Stack a PR only when the caller supplies `<parent>`.** Use the parent's head branch as the base.
  - Resolution, digest-scoping, and hand-off rules: [`references/parent-arg.md`](references/parent-arg.md).

- Dispatch `agent(subAgent=changes-gatherer, title=Gather PR changes digest)` in the background as soon as the base is final. Continue the interview while it runs.
  - Give it the base ref, the branch name on origin, and an absolute artifact path (`<scratchpad>/pr-changes.txt`).

  - It writes the full commit log and diff there and returns only the **changes digest** (`references/changes-digest.md`).

  - Step 2 uses the digest. Keep the raw diff out of the main session.

- **Ask (A) through (E) as separate questions in one call.** Use the [client question tool](../personal-environment/SKILL.md).
  - Omit questions already answered. Skip the call if all answers are known.
  - Each question requires its own answer. Combining them forces the user to give one answer for several decisions.

- Once answered, create `./pr_<slug>_pr<N>.ideal.md` with an HTML comment logging each answer.
  - Record spec/plan, PR-N, base, all selected evidence paths, delivery report and ticket in that hidden comment.

  - The comment preserves the answers across compaction. Use it instead of a separate scratchpad.

- **Derive the appendix's section list and extract spec and plan content by script.** Read [`references/appendix-derivation.md`](references/appendix-derivation.md) before step 2.

- Finish by collecting the `changes-gatherer` digest. Wait for it before starting step 2.

### 2. Compose the ideal description - density, page fit, and evidence

**CRITICAL: The main session coordinates the work. Only the agent writes the prose and returns the finished file.**

- Dispatch `agent(subAgent=pr-writer, title=Compose ideal PR description)` in the background. Wait for its file before starting step 3.
  - Pass the digest, spec/plan paths, selected evidence paths, delivery report, ticket, appendix sections, output path and any `<parent>`. Use "none" for absent inputs.

  - Tell it to read the resolved proof sources and apply [the rendering rules](references/risk-and-evidence-rendering.md#verification-evidence), including when manual evidence is "none".

  - Give it the pinned base and head, the resolved proof sources and the risk-tier file. The writer uses the shared render-only workflow.

  - The agent loads its sources and runs the extractors and gates. Omit those instructions from the prompt.

**The agent runs all four gates.** Never rerun them here, edit its prose by hand or file a `[Scout]` for lines it reports as unsplittable.

**CRITICAL: Use this skill's format for the IDEAL description.** Ignore the repository template until step 3.
- `check-pr-page-fit.py` can enforce a section's budget only if it recognizes the section.

Preserve the file from step 1 and its comment with the resolved answers.

If the digest lacks details for a section, read only the relevant file's diff with `git diff <base> -- <path>`. Never read the full diff.

#### Revert steps and stack position

Include revert steps and stack position in every description. Use the plan entry when available. Otherwise derive them from the diff and open PRs.

On every dispatch, `pr-writer` reads [`references/revert-and-stack.md`](references/revert-and-stack.md) for the rules, including unknown positions and disagreements with the plan.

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

**Never page-fit the final body.** See [`references/pr-page-budget.md`](references/pr-page-budget.md) for the reason.

### 4. Create the draft PR

- Apply the [GitHub Markdown submission checks](../gh-cli-usage/SKILL.md) to the final body before the push, comparing against the untouched repo template when present.

- Before pushing, confirm `pr_<slug>_pr<N>.final.md` exists and contains text. Require the finalizer to report that all its required gates passed.

  - If the file is missing or empty, dispatch the step 3 agent again. Never compose a replacement here.

- **With a spec and a plan, run `scripts/check-pr-criteria.py check-body pr_<slug>_pr<N>.final.md <spec> <plan> <PR-N>` before pushing.** On exit 1, redispatch step 3's agent with every reported issue.
  - It fails if Evidências omits or misquotes this PR's criteria or lists another PR's. It also checks for missing stack position or out-of-scope sections.
  - No other gate compares the body with the plan.

- **With a repo template, run `scripts/check-pr-template-headings.py pr_<slug>_pr<N>.final.md <template>` before pushing.** On exit 1, redispatch step 3's agent with every missing or misplaced heading.
  - Exit 2 means the checker failed. Report the error and stop before publishing.
  - The checker inspects the exact body GitHub receives, so it catches template sections lost during the merge.

- **Push the branch here, never earlier, unless the caller says it already pushed the branch.** Use the [feature-branch push form](../commit-standards/SKILL.md), with `-u` when it has no upstream. Never force-push.

  - Pushing publishes the branch and starts CI. An earlier push would leave a remote branch behind if drafting or checks failed.

  - A caller that already pushed, such as `implement`'s batch end, owns the push.

- **Create a draft without pausing for chat approval.** Run `gh pr create --draft --title "<title>" --body-file pr_<slug>_pr<N>.final.md --base <base-branch>`.

  - Use the title the step 3 agent returned for `<title>`. Never write a replacement or omit the flag.
    - Without it `gh` prompts for a title, and this session is not a TTY.

  - `<base-branch>` is the GitHub branch name from step 1. Omit the flag when empty.
    - For a `<parent>` run, pass the parent's head branch verbatim, including any `origin/` in its name.

  - The user reviews the rendered body on GitHub. Chat approval would cover a different rendering.

  - If `gh pr create` reports an existing open PR for this branch, use its number and continue to step 5.
    - This preserves the work of both drafting agents on a rerun.

- Return the PR URL. The authored description already contains the guide.

### 5. Apply post-push changes

Run step 5 if the user requests a change after the push, step 4 finds an open PR, or a later change affects scope or a documented decision.

Read [`references/post-push-changes.md`](references/post-push-changes.md) for the editing rules, target file and GitHub body update hazard.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
