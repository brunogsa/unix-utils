# Batch-end - open the PR

When opening a PR, draft the description once from the final diff and evidence at §8.4 step 4, after both gates and the re-push.

For PR-label runs, update the branch and status in §8.1 per [the branch-record procedure](batch-end-pr-branch-record.md).

## Rate the tier first

Create the rating file before §8.2 invokes the gate. If the gate is disabled and a PR is requested, create it at §8.4 step 3.

Use `rate-change-risk` once to rate the whole branch. Compare it with the base from §1.2.

- Store the rating with its `write` mode in `risk-tier_<branch-slug>.md` in CWD, with `git rev-parse HEAD` as the full SHA and the evidence basis from `rate-change-risk`.
  - Store High if the rating is missing, failed or out of range.

  - All consumers read this file so they cannot assign different ratings independently.

## Prepare PR evidence before the report

Only for a requested PR, run `check` on the file with the final SHA at §8.4 step 3. A changed HEAD or evidence basis triggers a new rating.

- Reconcile the rows below with the final tier and proof before writing the report. Remove generated rows only when their tier or proof gap no longer warrants them. Preserve agreed rows.

- Add a production check when [the risk tier](../../rate-change-risk/SKILL.md) requires one.

  - Specify what to read back in production as an `After deploy: ` item in the criterion's `Proofs` tree.
    - Name AI as owner and "once deploy succeeds" as timing, with Planned Evidence Score 7/7 and method.
    - Keep the catalog's pre-merge minimum as Required Score. Production verification independently requires an actual score of 7/7 on these tiers.

  - Reuse equivalent rows and keep the agreed pre-merge proof.

  - When production verification is mandatory, pair each agreed item still `NOT PROVEN` at PR time with a concrete after-deploy verification.

  - Reuse an existing pending row when it covers the same check.

  - For Low and for Medium without `yes`, keep existing pending checks, including stage-only evidence at 6/7 or a human-run action.

- Carry each after-deploy row into the delivery report as `PENDING AFTER DEPLOY` and use the [shared PR evidence format](../../pr-proof-section/SKILL.md) for the PR.

  - Name the item, required score (7/7 for mandatory production verification), owner and timing. Omit scores for unscored human actions. Also list human-owned rows in the report's Attention section.

Pass the same file via `--risk-tier-file` to §8.2's `/quality-gate` and, when opening a PR, to `pr-creator` and `code-review-guide`.

## Open the PR (opt-in)

Only when `pr.wanted: true` (§1.2). Skip this section otherwise.

**When `stack.wanted` is true, open one PR per task** as described in [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md). Apply each requirement below to every PR.

Follow [pending publication](failure-and-halt.md#pending-publication) before drafting for each PR. Dispatch `agent(subAgent=pr-creator, title=Draft the batch PR)` in **draft-only mode** only for `fresh` or a verified first draft in a unit that predates supervision.

Before any repeat `pr-creator` dispatch, including resume after a normal Stop, run [reconcile-publication.py](../scripts/reconcile-publication.py) for that PR. Reuse the saved draft for a retry.

The agent returns the checked body path and final title. The coordinator owns the checkpoint and publication. Never rewrite the agent’s draft.

- **CRITICAL: Use `pr-creator`, never `core:pr-creator`.** Both appear in the agent list. The generic GitHub agent `core:pr-creator` ignores `create-pr` and all requirements below.

**The branch is already on the remote.** §8.1 pushed it and Finalize re-pushed gate fixes.

The push runs even when the developer wants no PR.

- **CRITICAL: Reread this entire section immediately before dispatch.** Never rely on a compacted summary. A paraphrase like "follow create-pr conventions" omits the requirements below.

- Never dispatch `reviewer`, `spec-reviewer`, `plan-reviewer` or `test-reviewer`. Their shared hook allows writes only to `review_*.md` and `/tmp`, blocking `pr_*.final.md` in CWD.

## Dispatch prompt requirements

- **Spell out every requirement below in the dispatch prompt.** Never write just "follow create-pr's conventions".

  The agent loads its own conventions. It needs the prompt to supply this batch's output path, PR label and base branch.

  - Check `.github/PULL_REQUEST_TEMPLATE.md` and `.github/pull_request_template.md` first. If a template exists, preserve its structure, fill every section with batch details and keep every checkbox.
  - Follow [create-pr](../../create-pr/SKILL.md) for the body sections and their order. Never copy that list here. A stale copy would override the original.
    - Omit a section only if it does not apply to this batch. Explain each omission.

    - If §1.1 found no spec, copy the appendix's acceptance criteria verbatim from the plan's UTAC and DTAC entries named by the covered tasks.

      The plan always contains those entries. A missing spec never makes them N/A.

  - Prefix manual deployment prerequisites such as new secrets or Parameter-Store values with `WARNING:`. Use the same prefix for other operational risks requiring human coordination.
  - Omit references to untracked session docs per [create-pr](../../create-pr/SKILL.md).
  - Tell the agent the branch is already pushed. Request the final title, checked `.final.md` path and check results. Forbid remote writes.

    - **`<base-branch>` is the literal parent PR branch for a dependent PR.**

      Copy `Branch:` verbatim from the parent's PR Breakdown entry. Wait for the verified parent push and branch record before composing the child PR. Give the composer `refs/remotes/origin/<parent-branch>` as its Git base ref.

      - Targeting the base selected during setup would include the parent's commits in this PR's diff until the parent merges.

    - For zero-parent and plain-task runs, pass the unit state's `base.ref` to the composer for Git.

      Use `base.branch_override` verbatim for GitHub. When it is null, apply the automatic-ref rule in [create-pr](../../create-pr/SKILL.md).

    - A diamond PR (2+ parents) targets its **first-listed** parent's branch.

      Explain in the body that GitHub displays one base per PR. Other parents' commits remain in the diff until merged.

    - GitHub retargets this PR after the parent merges and its branch is deleted. Verify and sync per [`stacked-prs.md`](stacked-prs.md).

    - Every PR-label run needs this `--base`, dependent or not.

      Without it, `gh pr create` falls back to `branch.<name>.gh-merge-base` or the repo's default branch, never a parent's branch.

    - **Branch already has an open PR**. Verify the repository, head, base, revision and body. Record an exact match without another write.

      A different body needs its own approved edit by PR number. A create request cannot authorize an edit. Follow [pending publication](failure-and-halt.md#pending-publication) before another dispatch.
    - Return the approved update to the coordinator for the [REST edit and read-back](../../gh-cli-usage/SKILL.md). Never run `gh pr edit --body-file`.

  - For a separately approved refresh, update the shared evidence and preserve the completed-review SHA as `create-pr` requires. Never refresh as part of retrying a create.

  - The same refresh replaces checker output only with a finished CI badge for its execution SHA, per `post-push-changes.md`.

  - Put completed Scout / repo-green fix-loop (§8.3) commits under an **"Unexpected extras"** section in the PR body.
  - Pass §1.2's ticket ID or "none" ([create-pr](../../create-pr/SKILL.md)). The subagent cannot ask.

  - Pass `<this-PR-label>` so the agent chooses the right spec and plan for one PR.
  - Specify the body file's output path.
    - For nonempty `pr_label`, use `./pr_<slug>_<this-PR-label-lowercase>.final.md`, as in `pr_multi-pr-implement_pr2.final.md`.
    - On a plain `<task-ids>` run with `pr_label` set to `""`, use `./pr_<slug>.final.md` per create-pr's single-PR-plan convention.
    - Send GitHub only `.final.md`. Never push create-pr's intermediate `.ideal.md`.

## Publish the checked draft

Before the first PR write and each retry, follow [pending publication](failure-and-halt.md#pending-publication). Stop that write if the remote target changed. Check it again before proceeding.

The coordinator uses [create-pr](../../create-pr/SKILL.md) with the checked draft, recorded head and exact base branch. Read back the repository, branch pair, revision and submitted content. The authorization covers one action on one target. Never enable auto-merge.

## Record the PR for the watch

Once the PR is created or updated, add its number to `notes.md` under `## Artifacts`.

The single watch covers every PR recorded there per [`watch-after-push.md`](watch-after-push.md). Earlier units' state files are gone by then.

## On failure

For a missing `gh` or failed create or update, follow [pending publication](failure-and-halt.md#pending-publication). Apply §5.5 to other failures. Never print a partial package.

Once this run's last PR has just been created under `Mode: native`, continue to [`batch-end-pr-native-link.md`](batch-end-pr-native-link.md) to register the stack. Skip otherwise.
