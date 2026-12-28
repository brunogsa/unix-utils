# Drafting a new PR or an approved refresh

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

    - Give the composer the [selected target](pending-publication.md#pending-publication). Use the unit's `base.ref` for an independent unit and `refs/remotes/origin/<parent-branch>` for a dependent unit. Wait for the parent's verified push and branch record.

    - For multiple parents, explain that GitHub shows one base. Other parents' commits remain in the diff until merged. After GitHub retargets a child, verify and sync per [stacked PRs](stacked-prs.md).

    - Return a separately approved body update to the coordinator. Never use `gh pr edit --body-file`.

  - For a separately approved refresh, update the shared evidence and preserve the completed-review SHA as `create-pr` requires. Never refresh as part of retrying a create.

  - The same refresh replaces checker output only with a finished CI badge for its execution SHA, per `post-push-changes.md`.

  - Put completed Scout / repo-green fix-loop (§8.3) commits under an **"Unexpected extras"** section in the PR body.
  - Pass §1.2's ticket ID or "none" ([create-pr](../../create-pr/SKILL.md)). The subagent cannot ask.

  - Pass `<this-PR-label>` so the agent chooses the right spec and plan for one PR.
  - Specify the body file's output path.
    - For nonempty `pr_label`, use `./pr_<slug>_<this-PR-label-lowercase>.final.md`, as in `pr_multi-pr-implement_pr2.final.md`.
    - On a plain `<task-ids>` run with `pr_label` set to `""`, use `./pr_<slug>.final.md` per create-pr's single-PR-plan convention.
    - Use the checked `.final.md` as the body input. Exclude the intermediate `.ideal.md`.
