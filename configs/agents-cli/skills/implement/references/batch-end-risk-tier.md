# Batch-end - rate the tier first

Read this from [`batch-end-pr.md`](batch-end-pr.md), before the `pr-creator` dispatch.

Rate the branch's risk tier once with the `rate-change-risk` skill, over the whole branch diff against §1.2's base.

- Store the rating with its `write` mode in `risk-tier_<branch-slug>.md` in CWD, with `git rev-parse HEAD` as the full SHA and the evidence basis from `rate-change-risk`.
  - A missing, failed or out-of-range rating is stored as High.

  - Why: the consumers read this one file, so none of them rates again and they cannot disagree.

- Pass `--risk-tier-file <that path>` in the `pr-creator` dispatch prompt for its embedded evidence guide.

- Before dispatch, add a prod check for High or for Medium with `Prod check after deploy: yes`.

  - Enter the concrete prod read-back in its criterion's `Proofs` tree as an `After deploy: ` item.
    - Name AI as owner and "once deploy succeeds" as timing, with Planned Evidence Score 7/7 and method.
    - Keep the catalog's pre-merge minimum as Required Score. Production verification independently requires an actual score of 7/7 on these tiers.

  - Reuse equivalent rows and keep the agreed pre-merge proof.

  - For those same tiers, pair each agreed item still `NOT PROVEN` at PR time with a concrete after-deploy verification.

  - Reuse an existing pending row when it covers the same check.

  - Low and Medium without yes keep existing pending verification rows, including stage-only evidence at score 6/7 or a human-run action.

- Carry each after-deploy row into the delivery report as `PENDING AFTER DEPLOY` and use the [shared PR evidence format](../../pr-proof-section/SKILL.md) for the PR.

  - Name the item, required score (7/7 for mandatory production verification), owner and timing. Omit scores for unscored human actions. Also list human-owned rows in the report's Attention section.

- §8.2's `/quality-gate` invocation and §8.4's PR step pass the same file by the same flag.
  - Why: the PR step after fix commits runs `check` with the new SHA, so the rating is redone when the head or evidence basis changes.

  - Reconcile the rows with the final tier and proof before §8.4 writes the report and opens the PR.

  - Remove a generated row if its tier or proof gap no longer warrants it. Preserve agreed rows.
