---
name: create-pr
description: "Create or update a GitHub PR and its description. Auto-detects spec_[slug].md/plan_[slug].md for context. Optional parent arg stacks it on another PR (base = parent's branch)."
---

# Create Pull Request

## Usage

`/create-pr [<parent>] [--risk-tier-file <path>]`

Pass a PR number or branch as `<parent>` to stack this PR on it. Step 1 resolves the parent.

Use `--risk-tier-file` to supply the risk assessment for [the risk section](#verification-evidence).

## PR body budget rules

The writer and finalizer use the [PR page budget](references/pr-page-budget.md) for the one-page limit, exceptions and cut order.

Load `proof-standards` before choosing evidence sources. Use `pr-proof-section` for the shared section. Apply [the evidence rendering rules](#verification-evidence) in every draft, even when the agent only drafts.

## Process

For [implement](../implement/SKILL.md), the writer stops after the checks in step 4. Return the checked `.final.md`, exact title and results. Only the authorized coordinator sends the reserved draft or separately approved edit. Return stale inputs or failed checks to that coordinator before any redispatch.

**Before step 1, use [tasklist](../tasklist/SKILL.md) to add one `[Reminder]` for each of steps 1 through 4.**

- Skip the reminder for step 5. That step runs only under specific conditions, so its reminder would usually remain open.

### 1. Gather context

**CRITICAL: In steps 1 through 4, ask the user questions only during this interview.** Complete the remaining work without waiting for chat replies.

If evidence is missing or a rule leaves room for doubt, choose the most conservative interpretation. Leave the box unchecked or record a caveat, then continue.

**CRITICAL: Start `changes-gatherer` as soon as you know the final base ref.** Gather the remaining information below while it runs.

- Use the default base unless the caller supplies a `<parent>` override.

  - Never use the default base for a stacked PR. The digest would include the parent's commits.

- Find top-level `spec_*.md` and `plan_*.md`. Use unique matches. Number multiple candidates for **(A) Spec/plan choice**. Without either, use the digest alone.

- Run the [public document extractor](../../scripts/extract-public-document.py) on each spec and plan first. Stop on failure or an exposed [private record](../../formats/document-sources.md#local-interview-record).

  Save stdout to separate scratchpad copies. Use only those copies for selection, summaries, sections, diagrams, checks and agent inputs. Exclude interviews from every PR field.

- **Find evidence in the current working directory.** Request the manual proof file list from [proof-standards](../proof-standards/SKILL.md). Look for delivery reports separately with the top-level glob `delivery-report_*.md`.
  - Use all manual evidence files for this change. For ambiguous candidates, list them under **(C) Evidence artifacts** and accept multiple selections. Zero means "none".

  - Choose the delivery report separately. Use the only report if there is one. If there are several, ask **(E) Delivery report**.
  - Follow [the evidence rules](#verification-evidence) to present the evidence and handle missing reports.

- **Resolve `<slug>` and `<N>` for the output filename in step 2.** Take `<slug>` from the selected spec or plan filenames. Use their shared slug when both resolve.
  - If neither resolves, use the current branch name and replace each `/` with `-`.
  - If the plan covers a single PR or no plan resolves, omit `_pr<N>` without asking.
  - Count the lines from `/read-plan-tasks pr-breakdown <plan>`, one per `PR-N`. If there are at least two, ask **(B) Which PR-N** and set `<N>` to the answer.

- **Identify the base ref and GitHub base branch.** Get the default ref from `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.
  - For a shortened ref, run `git rev-parse --symbolic-full-name --verify "<base-ref>"` and strip `refs/remotes/origin/` or `refs/heads/` to get the GitHub branch name.

  - If you cannot identify the comparison base, stop before collecting the digest and ask for the intended base ref.

- **Resolve the Jira/Linear ticket ID** for the PR title prefix and `## Jira link` bullet. Follow [ticket selection](#ticket-selection) for the rule and question **(D) Ticket ID**.
  - If the caller supplies an ID or "none", never ask again.

- **Accept the caller's answers without asking again.** This includes the ticket ID and approval to update an existing PR body. If approved, skip step 5's confirmation.
  - A dispatched agent cannot ask the user, so the caller answers in its prompt instead.

- **Stack a PR only when the caller supplies `<parent>`.** Use the parent's head branch as the base.
  - Follow [`references/parent-arg.md`](references/parent-arg.md) to identify the parent, limit the digest to this PR and tell the writer about the parent.

- Dispatch `agent(subAgent=changes-gatherer, title=Gather PR changes digest)` in the background as soon as the base is final. Continue the interview while it runs.
  - Give it the base ref, the branch name on origin, and an absolute artifact path (`<scratchpad>/pr-changes.txt`).

  - It writes the full commit log and diff there and returns only the [changes digest](references/changes-digest.md).

  - Step 2 uses the digest. Keep the raw diff out of the main session.

- Ask only unresolved questions A through E separately in one [interview](../interview-for-decisions/SKILL.md). Skip the call when all answers are known.

- Start `./pr_<slug>_pr<N>.ideal.md` with an HTML comment listing only the public input paths, PR-N, base, selected evidence paths, delivery report and ticket. Never include interview text.

- **Choose the appendix sections without asking the user.** Use the spec and plan you found. Keep the appendix even when neither exists. Write `### References` separately.

- **Use the appendix for additional detail.** Remove anything that repeats the body at the same level of detail.
  - Keep diagrams expanded in Architecture. Remove them from the appendix.
  - Leave Background/Context, Goals, User Stories and the plan’s task breakdown out of the appendix. The body already covers them.
  - Include Testable Acceptance Criteria with their Automated tests trees, Functional Decisions, Technical Decisions, Non-Functional/Technical Requirements and any section the body lacks.
  - If you find no spec, omit the acceptance criteria and decision sections. The code contains that information.

- **CRITICAL: Cover the same subject in both places ONLY if the body summarizes it and the appendix gives the full detail.**
  - If the summary and full text are interchangeable, remove the duplicate.
  - Count acceptance criteria in the body. Put Given/When/Then in the appendix.
  - Summarize decisions in the body. Copy the full catalog verbatim into the appendix.

- Reserve References for follow-ups. Omit links that already appear elsewhere.

- **CRITICAL: Use scripts to extract both parts of the spec and plan verbatim.** The main session derives the section list. The step 2 agent runs the extractors.
  - Use [the section extractor](scripts/extract-md-sections.py) for sections.
  - Put every fenced `mermaid` block from [the diagram extractor](scripts/extract-mermaid-blocks.py) in Architecture only.
  - Summarizing a section or redrawing a diagram can change what reviewers approved. No later check detects that change.

- Finish by collecting the `changes-gatherer` digest. Wait for it before starting step 2.

### 2. Compose the ideal description - density, page fit, and evidence

**CRITICAL: The main session coordinates the work. Only the agent writes the prose and returns the finished file.**

- Dispatch `agent(subAgent=pr-writer, title=Compose ideal PR description)` in the background. Wait for its file before starting step 3.
  - Pass the digest, spec/plan paths, selected evidence paths, delivery report, ticket, appendix sections, output path and any `<parent>`. Use "none" for absent inputs.

  - Tell it to read the resolved proof sources and apply [the rendering rules](#verification-evidence), including when manual evidence is "none".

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
  - Use this exact title in step 4.

Follow [`references/template-merge.md`](references/template-merge.md) to fill the repository template from the ideal description and place content with no matching section.

**Never apply the one-page check to the final body.** Repository templates vary, so the checker cannot assign each line to the correct section.

### 4. Create the draft PR

For `implement`, substitute the caller's named file for `pr_<slug>_pr<N>.final.md` in every check. Return any failure to the coordinator before redispatch. The remaining push and creation commands apply only to standalone requests.

- Apply the [GitHub Markdown submission checks](../gh-cli-usage/SKILL.md) to the final body before the push, comparing against the untouched repo template when present.

- Before pushing, confirm `pr_<slug>_pr<N>.final.md` exists and contains text. Require the finalizer to report that all required checks passed.

  - If the file is missing or empty, dispatch the step 3 agent again. Never compose a replacement here.

- **With a spec and a plan, run `scripts/check-pr-criteria.py check-body pr_<slug>_pr<N>.final.md <spec> <plan> <PR-N>` before pushing.** On exit 1, redispatch step 3's agent with every reported issue.
  - It fails if Evidências omits or misquotes this PR's criteria or lists another PR's. It also checks for missing stack position or out-of-scope sections.
  - No other gate compares the body with the plan.

- **With a repo template, run `scripts/check-pr-template-headings.py pr_<slug>_pr<N>.final.md <template>` before pushing.** On exit 1, redispatch step 3's agent with every missing or misplaced heading.
  - Exit 2 means the checker failed. Report the error and stop before publishing.
  - The checker inspects the exact body GitHub receives, so it catches template sections lost during the merge.

- **For `implement`, return after validation.** The coordinator submits only the returned frozen body and title with explicit repository, head and base under [implement](../implement/SKILL.md).
  - A checkout can point at a different layer. Route existing PRs back for reconciliation.

- **For standalone requests, push the branch here** unless the caller already pushed it. Use the [feature-branch push form](../commit-standards/SKILL.md), with `-u` when it has no upstream. Never force-push.

  - Pushing publishes the branch and starts CI. Delaying the push avoids leaving a remote branch if a check fails.

- **For standalone requests, create a draft without pausing for chat approval.** Run `gh pr create --draft --title "<title>" --body-file pr_<slug>_pr<N>.final.md --base <base-branch>`.

  - Use the title the step 3 agent returned for `<title>`. Never write a replacement or omit the flag.
    - Without the flag, `gh` prompts for a title and this session has no interactive terminal.

  - `<base-branch>` is the GitHub branch name from step 1. Omit the flag when empty.
    - For a `<parent>` run, pass the parent's head branch verbatim, including any `origin/` in its name.

  - The user reviews the rendered body on GitHub. Chat approval would cover a different rendering.

  - Take an existing PR number to step 5.

- Return the PR URL. The authored description already contains the guide.

### 5. Apply post-push changes

For `implement`, prepare only a separately approved body change for the named PR. Return the checked body and exact previous body to the coordinator for reservation and submission. Stop on a changed target or live body.

For standalone requests, run this step when the user asks for a post-push change, step 4 finds an open PR or scope or a documented decision changes.

Read [post-push changes](references/post-push-changes.md) for body preparation. Its push instructions apply only to standalone requests.

## Ticket selection

Use the same ticket ID for the title and body.

`pr-finalizer` prefixes the title with the resolved ID as `[<ID>] <Title>`. `pr-writer` uses that ID in the `## Jira link` bullet.

### Candidates

- Look for an ID from the caller or session, a branch key (`feat/acme-2947_x` → `ACME-2947`) or a key or URL in any matching spec or plan.

- Search the spec and plan for keys and URLs (`atlassian.net/browse/KEY-N`, `linear.app/.../issue/KEY-N`) with grep. Never read the full files here. The step 2 agent does that.

- Exclude `<parent>` and tokens like `UTAC-N`, `DTAC-N`, `PR-N` and `UTF-8` when identifying tickets.

### Resolution

- If the caller supplied an ID or "none", use that answer. Never ask again.

- Use the ID automatically only if you found exactly one and are confident. If you found none, several or are unsure, ask **(D) Ticket ID** during step 1’s interview.

- For (D) with candidates, offer up to 3 IDs. Mark the strongest `(Recommended)` and include `No ticket`. Users can type an unlisted ID in Other.

- For (D) without candidates, offer `No ticket (Recommended)` and `Has one, add it later`. The latter means using a plain title now and renaming it on GitHub.

### Subagent callers

- `pr-creator` runs `create-pr` as a subagent that cannot ask, so its caller resolves the ID up front and passes it, or "none".

- `implement` resolves the ID during its §1.2 interview if the user chooses a draft PR. Ask (D) in a follow-up call only if the rule above leaves it open.

- For a stack, pass the same ID to every PR.

## Verification evidence

Read before rendering `## Evidências`. Use the [pr-proof-section](../pr-proof-section/SKILL.md) for the shared section.

Run `rate-change-risk` at the intended PR head. Give the renderer the base, head, risk file, delivery report and manual evidence.

On refresh, also pass the published body and available CI results. The renderer uses the exact head and keeps earlier execution SHAs.

- Before drafting, read the [delivery report](../../formats/delivery-report.md) you found. From the PR worktree run `/implement validate-delivery-report <report>`.

  - Use [pr-proof-section](../pr-proof-section/SKILL.md) to express older proof findings as achieved and required levels. If the checker fails, report the evidence source issue and include the diagnostic.

  - With no report, record the missing report under coverage gaps and keep any independently verified proof.

- Put current evidence from the report under `## Evidências` in the shared format.
  - Paste publishable text. Link only to tracked proof at the PR head or to URLs reviewers can open. For local images or videos, use an approved reviewer-accessible attachment.

  - If you cannot safely share the proof, explain why in `Lacunas de verificação`. Use `Nível não aferido` if readers cannot inspect a record that supports the claimed level.

- Under `Após o deploy`, include each pending check or action once. Include follow-ups for `NOT PROVEN` items requiring production verification.

  Name the item, owner and timing relative to deployment. Include the required level only when the item has a proof target.

  - List human-checked rows in the delivery report's Attention list with owner and timing.

- Show unresolved report items as evidence levels and explain how to close each gap. Remove duplicates across these items, checker findings and after-deploy rows.

- **Copy the actual run of the changed path from `proof_<branch-slug>.md` in the working directory into a collapsed `<details>` under `## Evidências`.** Never expand it or place it elsewhere.
  - A collapsed run uses one rendered line. Expanding it consumes the section's line budget.

- **Paste each run's fenced output verbatim.** A claim like "rounded to 1058.34" omits the original output.
  - Follow [`manual-evidence.md`](references/manual-evidence.md) to decide what to paste.

- **Run `check-pr-evidence.py --evidence-file <path>` for every selected source.** A missing fenced block from any file fails verification.

For a refresh or a report with manual scenarios, follow the [badge and scenario rules](references/risk-and-evidence-rendering.md).

## Draft and final checks

The writer and finalizer use the [composer checks](references/composer-gates.md). Check the [ideal draft’s page fit](scripts/check-pr-page-fit.py) and the [final body’s size](scripts/check-pr-body-size.py).

Check [criteria](scripts/check-pr-criteria.py), [evidence](scripts/check-pr-evidence.py) and [repository headings](scripts/check-pr-template-headings.py) when their inputs apply in step 4.

For maintenance, see the [PR criteria parser](scripts/pr_criteria.py) and [tests](scripts/tests/).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
