# Batch-end - open the PR

When PRs are enabled, open the PR at Finalize step 4 of §8.4, after both gates and the re-push, so its description is written once from the final diff and evidence. PR-label branch and status updates follow [the branch-record procedure](batch-end-pr-branch-record.md) at §8.1.

## Rate the tier first

Before the `pr-creator` dispatch below, follow [`batch-end-risk-tier.md`](batch-end-risk-tier.md): it rates the branch once, stores the rating in `risk-tier_<branch-slug>.md`, and passes that file by `--risk-tier-file` to `pr-creator`, `code-review-guide`, §8.2 and §8.4.

## Open the PR (opt-in)

Only when `pr.wanted: true` (§1.2). Skip this section otherwise.

**When `stack.wanted` is true, this unit opens one PR per task, not one total** - [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md) owns that loop. Every requirement below still binds each PR it opens.

**One dispatch owns the PR: `agent(subAgent=pr-creator, title=Open the batch PR)`.**

It composes the body and creates (or updates) the PR - the orchestrator never writes a body.

- **CRITICAL: `pr-creator`, never `core:pr-creator`** - the agent list carries both; `core:pr-creator` is an unrelated generic GitHub PR opener with no create-pr-skill awareness.

  It ignores every requirement below.

**The branch is already on the remote - §8.1 pushed it and Finalize re-pushed the gate fixes before this section is reached.**

A pushed branch with no PR is normal: pushing doesn't depend on a PR being wanted.

- **CRITICAL: re-read this whole section immediately before dispatching - never execute it from a compacted-summary recollection.**

  A paraphrase like "follow create-pr conventions" drops every specific below.

- Never dispatch a reviewer agent (`reviewer`, `spec-reviewer`, `plan-reviewer`, or `test-reviewer`) for this: their shared write-guard hook allows only `verdict_*.md` and `/tmp` writes, denying the `pr_*.final.md` write in CWD.

## Dispatch prompt requirements

- **The dispatch prompt must spell out every requirement below explicitly - never just "follow create-pr's conventions".**

  The agent loads its own skill's conventions but can't see this batch's specifics (output path, PR-label, base branch) unless the prompt states them:

  - Check `.github/PULL_REQUEST_TEMPLATE.md` / `.github/pull_request_template.md` first; if present it's the base structure - keep every section/checkbox, fill with rich content, never replace it.
  - The body's section list and order are `create-pr`'s, owned by [create-pr](../../create-pr/SKILL.md).

    The prompt does NOT re-enumerate this item, since a copy here would drift and outrank the original.
    - Drop a section only when it is genuinely N/A for this batch, never silently.

    - Plan-only run (§1.1 resolved no spec) → the appendix's acceptance criteria come verbatim from the plan's UTAC and DTAC entries the covered tasks name.

      The plan always carries them, never N/A for want of a spec.

  - `WARNING:`-prefixed items for any manual deploy prerequisite (new secrets, new Parameter-Store values) or other operationally-risky item needing human coordination.
  - Zero references to untracked session docs, per the writing-style rule [create-pr](../../create-pr/SKILL.md) owns, with its artifact list and `git ls-files` check.
  - **State that the branch is already pushed, so [create-pr](../../create-pr/SKILL.md) skips its push and only creates the draft PR.** Never auto-merge.

    The create command is `gh pr create --draft --title "<title>" --body-file <file> --base <base-branch>`.

    - Left unsaid, the agent pushes by default, per the push rule [create-pr](../../create-pr/SKILL.md) owns.

    - **`<base-branch>` is the literal parent PR branch for a dependent PR.**

      Read its PR Breakdown entry's `Branch:` field verbatim; the fail-fast stop predicate guarantees the parent's push wrote it. Give the composer `refs/remotes/origin/<parent-branch>` as its Git base ref.

      - Targeting the confirmed base instead shows the parent's commits inside this PR's diff until the parent merges.

    - For zero-parent and plain-task runs, pass the unit state's `base.ref` to the composer for Git.

      Use `base.branch_override` verbatim for GitHub. When it is null, apply the automatic-ref rule in [create-pr](../../create-pr/SKILL.md).

    - A diamond PR (2+ parents) targets its **first-listed** parent's branch.

      GitHub renders one base per PR, so other parents' commits stay in this PR's diff until merged - note it in the PR body.

    - Once a parent PR merges and its branch deletes, GitHub retargets this PR automatically; verification and sync live in [`stacked-prs.md`](stacked-prs.md).

    - Every PR-label run needs this `--base`, dependent or not.

      Without it, `gh pr create` falls back to `branch.<name>.gh-merge-base` or the repo's default branch, never a parent's branch.
    - **Branch already has an open PR** (`gh pr create` errors that one exists) → not a failure.

      Fall back to the REST-API body-update path below, targeting that PR number, so a rerun updates its own open PR instead of erroring.

      State in the dispatch prompt that the body update is approved, so [create-pr](../../create-pr/SKILL.md) skips its user confirmation; the subagent cannot ask.
    - **Updating an existing PR's body: use the REST API, never `gh pr edit --body-file`** - the command and its mandatory read-back live in the `gh-cli-usage` skill.
      - Name the skill in the dispatch prompt; never paste the command.

  - On a refresh of an existing PR, update the shared evidence and preserve the completed-review SHA as `create-pr` requires.

  - The same refresh replaces checker output only with a finished CI badge for its execution SHA, per `post-push-changes.md`.

  - Put completed Scout / repo-green fix-loop (§8.3) commits under an **"Unexpected extras"** section in the PR body.
  - Pass §1.2's ticket ID or "none" ([create-pr](../../create-pr/SKILL.md)); the subagent cannot ask.

  - Pass the resolved `<this-PR-label>` explicitly in the dispatch prompt, so the subagent opens one PR without asking which it covers.

    CWD may hold several spec/plan pairs, so the label is what picks the one this PR covers.
  - Assign its body-file output path explicitly:
    - When `pr_label` is non-empty: `./pr_<slug>_<this-PR-label-lowercase>.final.md` (e.g. `pr_multi-pr-implement_pr2.final.md`).
    - On a plain `<task-ids>` run (`pr_label` is `""`): drop the label - `./pr_<slug>.final.md` - matching create-pr's single-PR-plan convention.
    - `.final.md` is the file GitHub receives; create-pr's `.ideal.md` is an intermediate this flow never pushes.

## Record the PR for the watch

Once the PR is created or updated, add its number to `notes.md` under `## Artifacts`.

The run's one watch covers every PR recorded there, per [`watch-after-push.md`](watch-after-push.md), and an earlier unit's state file is gone by then.

## On failure

**Any failure the agent reports - no `gh`, or a create/update that errored - is a run halt, not a partial package.**

Go to §5.5: name the failure in one short message, keep the state file, print nothing further.

Once this run's last PR has just been created under `Mode: native`, continue to [`batch-end-pr-native-link.md`](batch-end-pr-native-link.md) to register the stack. Skip otherwise.
