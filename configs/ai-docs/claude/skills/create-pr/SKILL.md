---
name: create-pr
description: "Create or update a GitHub PR with a rich description. Auto-detects spec_[slug].md/plan_[slug].md for context. Optional parent arg stacks it on another PR (base = parent's branch)."
---

# Create Pull Request

## Usage

`/create-pr [<parent>]` - no flags; the optional `<parent>` (PR number or branch) stacks this PR on it (resolved in step 1).

## PR body budget rules

The non-overlap invariant and the one-page goal -- the 64-line budget, its per-section split, cut order, and measurement script -- live in [`references/pr-page-budget.md`](references/pr-page-budget.md).

Read it before drafting or reviewing a PR body; `pr-writer` and `pr-finalizer` load it every dispatch.

## Process

**Seed the TaskList before step 1 runs** -- steps 1-4 only, per CLAUDE.md's `[Reminder]` category.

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

- **Discover a manual-evidence artifact in cwd by glob `evidence_*.md` (top-level)** -- a persisted file is the only path a manual scenario reaches the PR through.
  - The session's own recollection is never a source; that gap is what let narrated, unbacked bullets ship.
  - One found → use it. None → "none", and Evidences carries automated coverage only. Several → open question **(C) Evidence artifact**, listed numbered.

- **Resolve the output filename's `<slug>` and `<N>` (used in step 2)**: `<slug>` is the shared filename slug from the resolved spec/plan filenames.
  - Fall back to the current branch name (`/` → `-`) when neither spec nor plan resolved.
  - Single PR plan or no plan resolved → omit `_pr<N>`, auto-resolved.
  - Count the entries with `~/.claude/skills/implement/scripts/parse-pr-breakdown.sh <plan>`, one line per `PR-N`; 2+ → open question **(B) Which PR-N**, setting `<N>` to that number.

- **Resolve the base branch (used by `changes-gatherer` below and by step 4)**: default is `~/.claude/scripts/resolve-base-ref.sh`, which falls back from origin/HEAD to local main to local master.
  - Empty result (none of the three resolve) → omit `--base` in step 4.

- **Resolve the Jira/Linear ticket ID** -- it prefixes the PR title and fills the `## Jira link` bullet; [`references/ticket-id.md`](references/ticket-id.md) holds the rule and open question **(D) Ticket ID**.
  - A caller-passed ID or "none" is final; never ask.

- **The optional `<parent>` arg is this skill's whole stacked-PR surface** -- when given, base = the parent's head branch instead of the default.
  - Resolution, digest-scoping, and hand-off rules: [`references/parent-arg.md`](references/parent-arg.md).

- **Delegate diff/log reading to a subagent, and start it HERE** -- dispatch `agent(subAgent=changes-gatherer, title=Gather PR changes digest)` in the background, then continue into the interview below without waiting on it.
  - Give it the resolved base branch and an absolute artifact path in the session scratchpad (`<scratchpad>/pr-changes.txt`).

  - It writes the full commit log and diff there and returns only the **changes digest** (`references/changes-digest.md`).

  - The digest is what step 2 authors from, so the raw diff never enters the main session's context.

- **Ask (A), (B), (C), and (D) together, as separate questions, in one pre-flight `AskUserQuestion` call**.
  - Skip any that auto-resolved, and the call itself when all did.
  - Each resolves a different thing, so merging forces one answer to cover several.

- Once answered, create `./pr_<slug>_pr<N>.ideal.md` with an HTML comment logging each answer.
  - Example: `<!-- step 1: spec=<resolved spec>; PR=2/3; base=<resolved base>; evidence=<resolved evidence artifact or none>; ticket=<ID or none> -->` -- GitHub hides HTML comments in rendered bodies.

  - It is this skill's durable record, not a separate scratchpad -- it survives a mid-flow compaction that would drop the answers.

- **Derive the appendix's section list - never ask the user for it** -- it is the resolved spec/plan minus every section the body already renders.
  - Which sections are excluded, which are included, and the altitude rule behind the split: [`references/pr-page-budget.md`](references/pr-page-budget.md), a mandatory read already.
  - `### References` joins them there as authored content, so the appendix survives even when no spec/plan resolved.

- **CRITICAL: Both halves of a spec/plan reach the PR by script, never by re-authoring** -- the main session derives the list, and step 2's agent runs the extractors.
  - Sections come from `scripts/extract-md-sections.sh`; diagrams from `scripts/extract-mermaid-blocks.sh`, whose every fenced `mermaid` block becomes the Architecture section and leaves the appendix.
  - A re-summarized section or a re-drawn diagram diverges from what the spec/plan was reviewed against, and nothing downstream catches the divergence.

- **Collect the `changes-gatherer` digest as this step's last act** -- step 2 cannot start without it, so wait here if it is still running.

### 2. Compose the ideal description - density, page fit, and evidence

**CRITICAL: The main session orchestrates and never composes the prose itself** -- dispatch the agent and let it hand back a finished file.

- `agent(subAgent=pr-writer, title=Compose ideal PR description)` in the background, waiting for it - step 3 reads the file it writes.
  - Give it the changes digest, the resolved spec/plan paths, the manual-evidence path and ticket ID (each "none" when unresolved), the appendix section list, the output path `./pr_<slug>_pr<N>.ideal.md`, and any resolved `<parent>`.

  - It loads this skill and `doc-standards` itself, runs the extractors, and runs all four gates before returning - none of that belongs in the dispatch prompt.

**All four gates belong to the agent - never re-run them here, and never hand-fix its prose.**

- It loops `check-pr-page-fit.py`, `check-pr-evidence.sh` and `check-pr-mermaid.sh` until all pass, so a main-session re-run re-measures an already-measured file and pays for a second dispatch.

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
  - Effort is frontmatter-only, so the cheaper stage needs its own file; the two cannot be one agent taking a mode argument.

- Give it three paths - the `pr_<slug>_pr<N>.ideal.md` from step 2, the repo's template, and the output `./pr_<slug>_pr<N>.final.md` - plus the ticket ID.

- No template found → say so instead of naming one; the agent copies the ideal description verbatim into the final body.

- **Never copy the file here instead** -- the body-size and mermaid gates run only inside the agent.
  - A `cp` in the main session would push a `.final.md` no gate ever measured, on the path most repos take.

- It re-reads the merge rules itself, and owns the density, body-size and mermaid gates end to end - same as step 2, they are never re-run.

- **It also returns the PR title**, `[<ID>] `-prefixed when a ticket resolved.
  - Carry that line to step 4's `--title`; the body file is the only other thing this step hands forward.

**The merge contract - keep the template as the base, fill it from the ideal description, and where content with no slot goes - is [`references/template-merge.md`](references/template-merge.md)'s.**

- Main never merges a template, so those rules stay out of this file's always-on load.

**Never page-fit the final body** -- the rule and its reason are [`references/pr-page-budget.md`](references/pr-page-budget.md)'s.

### 4. Create the draft PR

- **Check the artifact, not the gates** -- `pr_<slug>_pr<N>.final.md` must exist and be non-empty before anything is pushed.

  - Missing or empty means step 3's agent never finished; re-dispatch it, never compose a replacement body here.

  - Its density, body-size and mermaid gates already ran inside that agent; a failure still announces itself.
    - An over-budget body shows in the rendered PR; an over-cap one makes `gh pr create` fail loudly at the API.

- **Push the branch here, never earlier** -- `git push -u origin <branch>` when it has no upstream.

  - The push is the run's first outward-facing act - it fires CI and makes the branch visible, while every step above only writes local files.

  - Pushing in step 1 would leave a remote branch behind whenever a compose or gate failed.

- **Create the PR as a draft with no chat-side review gate** -- `gh pr create --draft --title "<title>" --body-file pr_<slug>_pr<N>.final.md --base <base-branch>`.

  - `<title>` is the line step 3's agent returned; never compose one here, never drop the flag.
    - Without it `gh` prompts for a title, and this session is not a TTY.

  - `<base-branch>` is the value step 1 resolved, with a leading `origin/` stripped, dropped when empty.
    - A `<parent>` run → that value is the parent's head branch, resolved in step 1.

    - `--base` takes a branch name on GitHub, while `resolve-base-ref.sh` prints the remote-tracking ref `origin/main` whenever origin/HEAD resolves.

  - The user reviews on GitHub, where the rendered body is the artifact they will judge; a chat-side approval would review a different one.

  - **Branch already has an open PR** (`gh pr create` errors that one exists) → not a failure: take that PR's number, run the guide below, then step 5.
    - This is the "or update" half of the description; without it a re-run dead-ends, wasting steps 1-3's two paid dispatches.

- **Post the review guide once the PR number is known** -- run `code-review-guide <number>` in main on a new or an already-open PR, before returning the URL.

  - As a subagent (e.g. `pr-creator`), skip it and report "review guide not run": its POST needs main's permission UI.

- Return the PR URL.

### 5. Apply post-push changes

Three entry points, none firing on most runs: a change the user asks for after the push, step 4 finding the branch already had an open PR, or a later change that alters the PR's scope or a decision its body states.

Rules, the editing target, and the GitHub-body-update hazard: [`references/post-push-changes.md`](references/post-push-changes.md).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
