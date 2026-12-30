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

For [implement](../implement/SKILL.md), stop after step 4 validation. Only the authorized coordinator submits reserved drafts or separately approved edits. Return stale inputs or failures to the coordinator before redispatch.

Before step 1 add one [tasklist](../tasklist/SKILL.md) `[Reminder]` for each of steps 1 through 4 only.

### 1. Gather context

**CRITICAL: In steps 1 through 4 ask users only during this interview.** Continue afterward without waiting. Resolve uncertainty or missing proof conservatively. Leave boxes unchecked or record caveats.

Accept caller answers, including ticket and existing body approval, without reconfirming. Skip approved edits' step 5 confirmation. Dispatched agents cannot ask, so callers supply answers.

- Only stack with explicit `<parent>`. Follow [parent resolution](references/parent-arg.md) to isolate this PR's digest and inform the writer. Use the parent's head branch, never the default.

- Otherwise resolve the default via `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`. For shortened refs run `git rev-parse --symbolic-full-name --verify "<base-ref>"`. Strip `refs/remotes/origin/` or `refs/heads/` for GitHub.
  - If unresolved, stop and ask for the base before gathering changes.

- **CRITICAL: Immediately dispatch `agent(subAgent=changes-gatherer, title=Gather PR changes digest)` in the background when the base resolves.** Supply base ref, origin branch name and absolute `<scratchpad>/pr-changes.txt`.
  - It saves the full log and diff there, returning only the [changes digest](references/changes-digest.md). Continue interviewing concurrently.

- Find top-level `spec_*.md` and `plan_*.md`. First run the [public extractor](../../scripts/extract-public-document.py) on each. Stop on failure or exposed [private records](../../formats/document-sources.md#local-interview-record).
  - Save stdout separately in the scratchpad. Use only public copies for selection, summaries, sections, diagrams, checks and agent inputs. Never include interviews in PR fields.

- **(A) Spec/plan choice**. Use unique matches, number multiple candidates. Without either use the digest alone.
  - Derive `<slug>` from selected filenames, shared when both resolve. If neither resolves use the current branch name, replacing `/` with `-`.

- **(B) Which PR-N**. Count `/read-plan-tasks pr-breakdown <plan>` lines, one per `PR-N`. Ask only for multiple PRs. Use the answer for `<N>`. Without multiple PRs omit `_pr<N>` throughout.

- **(C) Evidence artifacts**. Request [manual proof paths](../proof-standards/SKILL.md) in the working directory. Include all applicable files. Allow multiple ambiguous selections, zero for none.

- Resolve **(D) Ticket ID** by [ticket selection](#ticket-selection).

- **(E) Delivery report**. Check top-level `delivery-report_*.md` separately. Use a unique report. Ask only for multiple matches.

Ask unresolved questions A through E separately in one [interview](../interview-for-decisions/SKILL.md). Skip if resolved.

Start `./pr_<slug>_pr<N>.ideal.md` with an HTML comment listing only public input paths, PR-N, base, selected evidence paths, delivery report and ticket.

Choose appendix sections from the spec and plan without asking. Always retain the appendix. Write `### References` separately for follow-ups. Omit links used elsewhere.

- **CRITICAL: Repeat topics only for body summaries with full appendix detail.** Drop interchangeable text, Background/Context, Goals, User Stories and plan task breakdown from the appendix.

- Include Non-Functional/Technical Requirements and missing sections. With a spec, give the criteria count and decision summaries in the body.
  - Append Testable Acceptance Criteria with Automated tests trees and Given/When/Then, plus complete Functional and Technical Decisions catalogs. Omit criteria and decisions without a spec.

- **CRITICAL: Have the writer extract selected spec and plan [sections](scripts/extract-md-sections.py) and [diagrams](scripts/extract-mermaid-blocks.py) verbatim.** Put every fenced `mermaid` block expanded in Architecture only.

Wait for the digest before step 2.

### 2. Compose the ideal description - density, page fit, and evidence

**CRITICAL: The main session coordinates. Only the writer composes prose.** Dispatch `agent(subAgent=pr-writer, title=Compose ideal PR description)` in the background. Wait for its checked file before step 3.

- Pass digest, public spec/plan paths, proof paths, delivery report, ticket, appendix sections, output path, parent, exact base and head commits and risk result. Mark missing inputs "none".

- Require reading resolved proof sources and applying [rendering rules](#verification-evidence) even without manual evidence. Use render-only mode. Omit source loading, extraction and checking procedures from the prompt.

- Preserve the initial file and comment. If the digest lacks details, read only `git diff <base> -- <path>` for relevant files. Never read the full diff in the main session.

- Leave all four checks to the writer. Never repeat them, edit returned prose or file a `[Scout]` for unsplittable lines.

**CRITICAL: Use this skill's ideal format until step 3** so page checks recognize sections.

#### Revert steps and stack position

Every dispatch reads [revert and stack rules](references/revert-and-stack.md) including unknown positions and plan conflicts. Always include both, using the plan entry or deriving them from the diff and open PRs.

#### Default Template

Follow [the template](references/pr-template.md). See [an appendix example](references/pr-description-example.md) when needed.

#### Writing Style

Every writer dispatch reads [writing style](references/writing-style.md) before drafting. Briefly explain or link each reference for reviewers unfamiliar with the spec, plan, ticket and commits. Prefer short descriptions for small changes.

### 3. Compose the repo description - density, body size and mermaid

Continue immediately without chat review. Check `.github/` for `pull_request_template.md` or `PULL_REQUEST_TEMPLATE.md`.

With or without a template, dispatch a fresh background `agent(subAgent=pr-finalizer, title=Compose repo PR description)`. Wait for the file and exact title before step 4. The finalizer prefixes resolved tickets with `[<ID>] `.

- Supply `pr_<slug>_pr<N>.ideal.md`, template path or explicit absence, `./pr_<slug>_pr<N>.final.md`, ticket ID and resolved risk result including `Unknown`.

- Follow [template merge](references/template-merge.md) including unmatched content. Without a template the finalizer copies verbatim. Never copy it yourself because that bypasses final checks.

- Never apply the one-page check to the final body. Repository templates change section boundaries.

### 4. Create the draft PR

For `implement`, substitute the caller's named file for `pr_<slug>_pr<N>.final.md` in every check. Return failures to the coordinator before redispatch. For step 4 failures rerun only the finalizer.

Require all checks before publication.

- Require finalizer confirmation of passed checks and a nonempty final file. Redispatch the finalizer for missing or empty output. Never write a replacement.

- Apply [GitHub Markdown submission checks](../gh-cli-usage/SKILL.md) to the final body. Compare against the untouched template when present.

- With spec and plan run `scripts/check-pr-criteria.py check-body pr_<slug>_pr<N>.final.md <spec> <plan> <PR-N>`. Exit 1 requires redispatch with every issue including missing, misquoted or unrelated criteria, stack omissions and out-of-scope sections.

- With template run `scripts/check-pr-template-headings.py pr_<slug>_pr<N>.final.md <template>`. On exit 1 redispatch with every missing or misplaced heading. On exit 2 report checker failure and stop before publishing.

**For `implement` return the checked frozen body, exact title and results here.** Route existing PRs back for reconciliation. Only the coordinator submits that output with explicit repository, head and base.

For standalone requests only, publish after validation.

- Unless already pushed, use the [feature-branch push form](../commit-standards/SKILL.md) with `-u` if upstream is missing. Never force-push.

- Create the draft without chat approval. Run `gh pr create --draft --title "<title>" --body-file pr_<slug>_pr<N>.final.md --base <base-branch>`.
  - Always supply the exact finalizer title to avoid interactive prompts. Use the resolved GitHub branch. Omit `--base` if empty. For stacks preserve the parent's head verbatim including any `origin/`.

- Take existing PR numbers to step 5. Return the PR URL for review on GitHub.

### 5. Apply post-push changes

For `implement`, prepare only a separately approved body change for the named PR. Return checked and exact previous bodies for coordinator reservation and submission. Stop on a changed target or live body.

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

Use [rate-change-risk](../rate-change-risk/SKILL.md) at the intended PR head. Reuse a supplied result for the run. Give the renderer the base, head, risk file or `Unknown` with the cause, delivery report and manual evidence.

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
