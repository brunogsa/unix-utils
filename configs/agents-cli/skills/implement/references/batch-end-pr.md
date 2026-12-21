# Batch-end - open the PR

When PRs are enabled, open the PR at Finalize step 4 of §8.4, after both gates and the re-push. Write its description once using the final diff and evidence.
For PR-label runs, update the branch and status in §8.1 per [the branch-record procedure](batch-end-pr-branch-record.md).

## Rate the tier first

Before dispatching `pr-creator`, apply the following rules.

Use `rate-change-risk` once to rate the whole branch. Compare it with the base from §1.2.

- Store the rating with its `write` mode in `risk-tier_<branch-slug>.md` in CWD, with `git rev-parse HEAD` as the full SHA and the evidence basis from `rate-change-risk`.
  - Store High if the rating is missing, failed or out of range.

  - All consumers read this file so they cannot assign different ratings independently.

- Pass `--risk-tier-file <that path>` in the `pr-creator` dispatch prompt for its embedded evidence guide.

- Before dispatch, add a production check for High or for Medium with `Prod check after deploy: yes`.

  - Specify what to read back in production as an `After deploy: ` item in the criterion's `Proofs` tree.
    - Name AI as owner and "once deploy succeeds" as timing, with Planned Evidence Score 7/7 and method.
    - Keep the catalog's pre-merge minimum as Required Score. Production verification independently requires an actual score of 7/7 on these tiers.

  - Reuse equivalent rows and keep the agreed pre-merge proof.

  - For those same tiers, pair each agreed item still `NOT PROVEN` at PR time with a concrete after-deploy verification.

  - Reuse an existing pending row when it covers the same check.

  - For Low and for Medium without `yes`, keep existing pending checks, including stage-only evidence at 6/7 or a human-run action.

- Carry each after-deploy row into the delivery report as `PENDING AFTER DEPLOY` and use the [shared PR evidence format](../../pr-proof-section/SKILL.md) for the PR.

  - Name the item, required score (7/7 for mandatory production verification), owner and timing. Omit scores for unscored human actions. Also list human-owned rows in the report's Attention section.

- §8.2's `/quality-gate` invocation and §8.4's PR step pass the same file by the same flag.
  - After fix commits, the PR step runs `check` with the new SHA. A changed HEAD or evidence basis triggers a new rating.

  - Reconcile the rows with the final tier and proof before §8.4 writes the report and opens the PR.

  - Remove a generated row if its tier or proof gap no longer warrants it. Preserve agreed rows.

Pass that file via `--risk-tier-file` to `pr-creator`, `code-review-guide`, §8.2 and §8.4.

## Open the PR (opt-in)

Only when `pr.wanted: true` (§1.2). Skip this section otherwise.

**When `stack.wanted` is true, open one PR per task** as described in [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md). Apply each requirement below to every PR.

**Dispatch `agent(subAgent=pr-creator, title=Open the batch PR)` once.**

The agent writes the body and creates or updates the PR. The orchestrator never writes the body.

- **CRITICAL: Use `pr-creator`, never `core:pr-creator`.** Both appear in the agent list. The generic GitHub agent `core:pr-creator` ignores `create-pr` and all requirements below.

**The branch is already on the remote.** §8.1 pushed it and Finalize re-pushed gate fixes.

The push runs even when the developer wants no PR.

- **CRITICAL: Reread this entire section immediately before dispatch.** Never rely on a compacted summary. A paraphrase like "follow create-pr conventions" omits the requirements below.

- Never dispatch `reviewer`, `spec-reviewer`, `plan-reviewer` or `test-reviewer`. Their shared hook allows writes only to `verdict_*.md` and `/tmp`, blocking `pr_*.final.md` in CWD.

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
  - **State that the branch is already pushed, so [create-pr](../../create-pr/SKILL.md) skips its push and only creates the draft PR.** Never auto-merge.

    Command: `gh pr create --draft --title "<title>" --body-file <file> --base <base-branch>`.

    - Without this instruction, the agent pushes by default.

    - **`<base-branch>` is the literal parent PR branch for a dependent PR.**

      Copy `Branch:` verbatim from the parent's PR Breakdown entry. The run stops if the parent's push fails to record it. Give the composer `refs/remotes/origin/<parent-branch>` as its Git base ref.

      - Targeting the base selected during setup would include the parent's commits in this PR's diff until the parent merges.

    - For zero-parent and plain-task runs, pass the unit state's `base.ref` to the composer for Git.

      Use `base.branch_override` verbatim for GitHub. When it is null, apply the automatic-ref rule in [create-pr](../../create-pr/SKILL.md).

    - A diamond PR (2+ parents) targets its **first-listed** parent's branch.

      Explain in the body that GitHub displays one base per PR. Other parents' commits remain in the diff until merged.

    - GitHub retargets this PR after the parent merges and its branch is deleted. Verify and sync per [`stacked-prs.md`](stacked-prs.md).

    - Every PR-label run needs this `--base`, dependent or not.

      Without it, `gh pr create` falls back to `branch.<name>.gh-merge-base` or the repo's default branch, never a parent's branch.
    - **Branch already has an open PR**. Continue if `gh pr create` reports an existing PR.

      Update that PR's body by number using the REST API below so reruns update their own open PR.

      State in the dispatch prompt that the body update is approved, so [create-pr](../../create-pr/SKILL.md) skips its confirmation.
    - **Update existing PR bodies with the REST API. Never use `gh pr edit --body-file`.** Follow `gh-cli-usage` for the command and mandatory read-back.
      - Name the skill in the prompt without pasting the command.

  - On a refresh of an existing PR, update the shared evidence and preserve the completed-review SHA as `create-pr` requires.

  - The same refresh replaces checker output only with a finished CI badge for its execution SHA, per `post-push-changes.md`.

  - Put completed Scout / repo-green fix-loop (§8.3) commits under an **"Unexpected extras"** section in the PR body.
  - Pass §1.2's ticket ID or "none" ([create-pr](../../create-pr/SKILL.md)). The subagent cannot ask.

  - Pass `<this-PR-label>` explicitly so the subagent selects the correct spec and plan in CWD and opens one PR without asking.
  - Specify the body file's output path.
    - For nonempty `pr_label`, use `./pr_<slug>_<this-PR-label-lowercase>.final.md`, as in `pr_multi-pr-implement_pr2.final.md`.
    - On a plain `<task-ids>` run with `pr_label` set to `""`, use `./pr_<slug>.final.md` per create-pr's single-PR-plan convention.
    - Send GitHub only `.final.md`. Never push create-pr's intermediate `.ideal.md`.

## Record the PR for the watch

Once the PR is created or updated, add its number to `notes.md` under `## Artifacts`.

The single watch covers every PR recorded there per [`watch-after-push.md`](watch-after-push.md). Earlier units' state files are gone by then.

## On failure

**Halt the run on any reported failure**, including a missing `gh` or a failed create or update. Never print a partial package.

Follow §5.5. Name the failure in one short message, keep the state file and print nothing further.

Once this run's last PR has just been created under `Mode: native`, continue to [`batch-end-pr-native-link.md`](batch-end-pr-native-link.md) to register the stack. Skip otherwise.
