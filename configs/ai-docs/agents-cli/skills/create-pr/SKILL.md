---
name: create-pr
description: "Create or update a GitHub PR and its description. Auto-detects spec_[slug].md/plan_[slug].md for context. Optional parent arg stacks it on another PR (base = parent's branch)."
---

# Create Pull Request

## Usage

`/create-pr [<parent>] [--risk-tier-file <path>]` - the optional `<parent>` (PR number or branch) stacks this PR on it (resolved in step 1); `--risk-tier-file` names the risk-tier file the risk section reads, per [`references/risk-and-evidence-rendering.md`](references/risk-and-evidence-rendering.md).

## PR body budget rules

Read [`references/pr-page-budget.md`](references/pr-page-budget.md) before drafting or reviewing a PR body. It owns the one-page budget and cut order.

Load `proof-standards` before resolving proof sources. Use `pr-proof-section` for the shared section. Apply [the evidence rendering rules](references/risk-and-evidence-rendering.md#verification-evidence) in every draft, including draft-only agent runs.

## Process

**Seed the tasklist before step 1 runs** -- steps 1-4 only, per AGENTS.md's `[Reminder]` category.

- Step 5 gets no entry -- both its entry points are conditional, so a pending reminder would usually never complete.

### 1. Gather context

**CRITICAL: This step's interview is the only point in steps 1-4 where the user is asked anything** -- the rest run to completion without pausing on a blocking chat question.

A gap in evidence, or an ambiguity those steps' rules don't cover, becomes an unchecked box or a caveat - take the most conservative reading and keep going.

**CRITICAL: Dispatch `changes-gatherer` the moment the base ref is final, then resolve everything else below while it runs.**

- Final means the default resolution below, or the `<parent>` override when one was given.

  - Never the default base on a stacked run, whose digest would then carry the parent's commits too.

- It diffs the branch against that base and reads nothing else - not the spec/plan choice, not the `PR-N` answer.


- Discover spec/plan in cwd by glob `spec_*.md plan_*.md` (top-level):
  - One spec / one plan → use whichever exist, auto-resolved. Multiple of either → open question **(A) Spec/plan choice**: list them numbered.

  - None found → proceed from the changes digest (below) only, auto-resolved.

- **Discover proof sources in CWD.** Request the manual proof file list from [proof-standards](../proof-standards/SKILL.md). Discover delivery reports separately with the top-level glob `delivery-report_*.md`.
  - Use all manual evidence files for this change. For ambiguous candidates, list them under **(C) Evidence artifacts** and accept multiple selections. Zero means "none".

  - Resolve delivery reports independently. Use the single report, or ask **(E) Delivery report** to select one from several.
  - [`references/risk-and-evidence-rendering.md`](references/risk-and-evidence-rendering.md) owns rendering and missing-report handling.

- **Resolve the output filename's `<slug>` and `<N>` (used in step 2)**: `<slug>` is the shared filename slug from the resolved spec/plan filenames.
  - Fall back to the current branch name (`/` → `-`) when neither spec nor plan resolved.
  - Single PR plan or no plan resolved → omit `_pr<N>`, auto-resolved.
  - Count the entries with `/read-plan-tasks pr-breakdown <plan>`, one line per `PR-N`; 2+ → open question **(B) Which PR-N**, setting `<N>` to that number.

- **Resolve the base ref and GitHub base branch.** The default ref comes from `~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.py`.
  - For a shortened ref, run `git rev-parse --symbolic-full-name --verify "<base-ref>"` and strip `refs/remotes/origin/` or `refs/heads/` to get the GitHub branch name.

  - If no comparison base resolves, stop before digest collection and request the intended base ref.

- **Resolve the Jira/Linear ticket ID** -- it prefixes the PR title and fills the `## Jira link` bullet; [`references/ticket-id.md`](references/ticket-id.md) holds the rule and open question **(D) Ticket ID**.
  - A caller-passed ID or "none" is final; never ask.

- **Caller-passed answers are final; never ask** -- this covers the ticket ID above and a caller's approval to write an existing PR's body, which step 5's confirmation then skips.
  - A dispatched agent cannot ask the user, so the caller answers in its prompt instead.

- **The optional `<parent>` arg is this skill's whole stacked-PR surface** -- when given, base = the parent's head branch instead of the default.
  - Resolution, digest-scoping, and hand-off rules: [`references/parent-arg.md`](references/parent-arg.md).

- **Delegate diff/log reading to a subagent, and start it HERE** -- dispatch `agent(subAgent=changes-gatherer, title=Gather PR changes digest)` in the background, then continue into the interview below without waiting on it.
  - Give it the base ref, the branch name on origin, and an absolute artifact path (`<scratchpad>/pr-changes.txt`).

  - It writes the full commit log and diff there and returns only the **changes digest** (`references/changes-digest.md`).

  - The digest is what step 2 authors from, so the raw diff never enters the main session's context.

- **Ask (A) through (E) together as separate questions in one pre-flight ask-me call (the glossary's "ask me")**.
  - Skip any that auto-resolved, and the call itself when all did.
  - Each resolves a different thing, so merging forces one answer to cover several.

- Once answered, create `./pr_<slug>_pr<N>.ideal.md` with an HTML comment logging each answer.
  - Record spec/plan, PR-N, base, all selected evidence paths, delivery report and ticket in that hidden comment.

  - It is this skill's durable record, not a separate scratchpad -- it survives a mid-flow compaction that would drop the answers.

- **Derive the appendix's section list and route spec/plan content by script** -- [`references/appendix-derivation.md`](references/appendix-derivation.md) holds both rules; read it before step 2.

- **Collect the `changes-gatherer` digest as this step's last act** -- step 2 cannot start without it, so wait here if it is still running.

### 2. Compose the ideal description - density, page fit, and evidence

**CRITICAL: The main session orchestrates and never composes the prose itself** -- dispatch the agent and let it hand back a finished file.

- `agent(subAgent=pr-writer, title=Compose ideal PR description)` in the background, waiting for it - step 3 reads the file it writes.
  - Pass the digest, spec/plan paths, selected evidence paths, delivery report, ticket, appendix sections, output path and any `<parent>`. Use "none" for absent inputs.

  - Tell it to read the resolved proof sources and apply [the rendering rules](references/risk-and-evidence-rendering.md#verification-evidence), including when manual evidence is "none".

  - Give it the pinned base and head, the resolved proof sources and the risk-tier file. The writer uses the shared render-only workflow.

  - It loads this skill and `doc-standards` itself, runs the extractors, and runs all four gates before returning - none of that belongs in the dispatch prompt.

**All four gates belong to the agent - never re-run them here, and never hand-fix its prose.**

- It loops `check-pr-page-fit.py`, `check-pr-evidence.py` and `check-pr-mermaid.py` until all pass, so a main-session re-run only re-measures a measured file.

- **The agent fixes density itself** -- never send the file back for it.
  - File no `[Scout]` for the unsplittable lines it reports.

**CRITICAL: It writes the IDEAL description in this skill's own format, ignoring any repo template** -- the repo's template is step 3's problem, not its.
- The format has to stay stable, because `check-pr-page-fit.py` can only hold a section to its budget when it recognizes that section.

Keep the file step 1 created -- never overwrite its resolved-answers comment.

**Escape hatch**: if the digest is insufficient for a specific section, read that file's targeted diff (`git diff <base> -- <path>`); never fall back to the full diff.

#### Revert steps and stack position

Every description carries its revert steps and its place in its stack - from the plan entry when there is one, else derived from the diff and the open PRs.

The rules, including the unknown-position and plan-disagreement cases: [`references/revert-and-stack.md`](references/revert-and-stack.md) - `pr-writer` loads it every dispatch.

#### Default Template

See `references/pr-template.md` for the full template.

A full worked example, including the derived appendix from step 1: [`references/pr-description-example.md`](references/pr-description-example.md).

#### Writing Style

**Meta-principle: reader has no context - provide it.**

The reviewer hasn't read your spec, plan, ticket, or commits - anything referenced must be self-contained or linked. Be concise but didactic.

**Second meta-principle: a small PR earns a small description** - a guideline, not a hard cap.

What to write, how to evidence it, and how to format it: [`references/writing-style.md`](references/writing-style.md) - read it before drafting any section's prose; `pr-writer` loads it every dispatch.

### 3. Compose the repo description - density, body size and mermaid

**Never pause for user review** -- the agent returns a gated file, so continue straight on.

**Check `.github/` for a PR template** (`pull_request_template.md`, `PULL_REQUEST_TEMPLATE.md`).

**Dispatch the merge either way** -- `agent(subAgent=pr-finalizer, title=Compose repo PR description)` in the background, waiting for it - step 4 pushes its output.

- **A different agent from step 2's, deliberately** -- this step re-derives nothing, so it runs a tier below the author that produced its input.
  - It starts with a fresh context that holds only the ideal body and the template, so it cannot re-author from the digest.

  - A failed criteria check in step 4 re-runs only this agent, never the author.

- Give it three paths - the `pr_<slug>_pr<N>.ideal.md` from step 2, the repo's template, and the output `./pr_<slug>_pr<N>.final.md` - plus the ticket ID and the resolved risk tier.

- No template found → say so instead of naming one; the agent copies the ideal description verbatim into the final body.

- **Never copy the file here instead** -- the body-size and mermaid gates run only inside the agent.
  - A `cp` in the main session would push a `.final.md` no gate ever measured, on the path most repos take.

- It re-reads the merge rules itself, and owns the density, body-size, evidence and mermaid gates end to end - same as step 2, they are never re-run.

- **It also returns the PR title**, `[<ID>] `-prefixed when a ticket resolved.
  - Carry that line to step 4's `--title`; the body file is the only other thing this step hands forward.

**The merge contract - keep the template as the base, fill it from the ideal description, and where content with no slot goes - is [`references/template-merge.md`](references/template-merge.md)'s.**

- Main never merges a template, so those rules stay out of this file's always-on load.

**Never page-fit the final body** -- the rule and its reason are [`references/pr-page-budget.md`](references/pr-page-budget.md)'s.

### 4. Create the draft PR

- Apply the [GitHub Markdown submission checks](../gh-cli-usage/SKILL.md) to the final body before the push, comparing against the untouched repo template when present.

- **Check the artifact, not the gates** -- `pr_<slug>_pr<N>.final.md` must exist and be non-empty, and the finalizer must report successful completion of its required gates, before anything is pushed.

  - Missing or empty means step 3's agent never finished; re-dispatch it, never compose a replacement body here.

  - Its density, body-size and mermaid gates already ran inside that agent; a failure still announces itself.
    - An over-budget body shows in the rendered PR; an over-cap one makes `gh pr create` fail loudly at the API.

- **With a spec and a plan, run `scripts/check-pr-criteria.py check-body pr_<slug>_pr<N>.final.md <spec> <plan> <PR-N>` before pushing** -- exit 1 names each miss; re-dispatch step 3's agent with them.
  - It fails when Evidências misses or misquotes this PR's criteria, lists another PR's, or the stack-position or out-of-scope part is missing.
  - Why: no other gate compares the body with the plan.

- **With a repo template, run `scripts/check-pr-template-headings.py pr_<slug>_pr<N>.final.md <template>` before pushing** -- exit 1 names each missing or misplaced heading; re-dispatch step 3's agent with them.
  - Exit 2 is a checker error: report it and stop before publishing.
  - Why: it runs on the exact body GitHub receives, so it catches a template section the merge dropped.

- **Push the branch here, never earlier, unless the caller says it already pushed the branch.** Use the [feature-branch push form](../commit-standards/SKILL.md), with `-u` when it has no upstream. Never force-push.

  - The push fires CI and publishes the branch, so pushing earlier would leave a remote branch behind whenever a compose or gate failed.

  - A caller that already pushed, such as `implement`'s batch end, owns the push, so this step only creates the PR.

- **Create the PR as a draft with no chat-side review gate** -- `gh pr create --draft --title "<title>" --body-file pr_<slug>_pr<N>.final.md --base <base-branch>`.

  - `<title>` is the line step 3's agent returned; never compose one here, never drop the flag.
    - Without it `gh` prompts for a title, and this session is not a TTY.

  - `<base-branch>` is the GitHub branch name from step 1. Omit the flag when empty.
    - For a `<parent>` run, pass the parent's head branch verbatim, including any `origin/` in its name.

  - The user reviews on GitHub, where the rendered body is the artifact they will judge; a chat-side approval would review a different one.

  - **Branch already has an open PR** (`gh pr create` errors that one exists) → not a failure: take that PR's number and continue to step 5.
    - Without it a re-run dead-ends, wasting steps 1-3's two dispatches.

- Return the PR URL. The authored description already contains the guide.

### 5. Apply post-push changes

Three entry points, none firing on most runs: a change the user asks for after the push, step 4 finding the branch already had an open PR, or a later change that alters the PR's scope or a decision its body states.

Rules, the editing target, and the GitHub-body-update hazard: [`references/post-push-changes.md`](references/post-push-changes.md).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
