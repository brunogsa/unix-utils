# Batch-end - open the PR

When opening a PR, draft the description once from the final diff and evidence at §8.4 step 4, after both gates and the re-push.

For PR-label runs, update the branch and status in §8.1 per [the branch-record procedure](batch-end-pr-branch-record.md).

## Rate the tier first

Assess risk before §8.2 invokes the gate. If the gate is disabled and a PR is requested, assess it at §8.4 step 3.

Use [rate-change-risk](../../rate-change-risk/SKILL.md) once for the whole branch against the base from §1.2.

Store a successful assessment with `write` in `risk-tier_<branch-slug>.md` in CWD. Supply the full SHA from `git rev-parse HEAD`, evidence basis and verified reasons. On failure share `Unknown` and the cause with all consumers for this run.

## Prepare PR evidence before the report

For a requested PR, verify successful ratings with `check` against the final SHA at §8.4 step 3. A changed HEAD or evidence basis triggers a new rating. Keep `Unknown` on unchanged inputs.

- Reconcile the rows below with the final tier and proof before writing the report. Remove generated rows only when their tier or proof gap no longer warrants them. Preserve agreed rows.

- Add a production check when the assessment requires one or failed.

  - Specify what to read back in production as an `After deploy: ` item in the criterion's `Proofs` tree.
    - Name AI as owner and "once deploy succeeds" as timing, with Planned Evidence Score 7/7 and method.
    - Keep the catalog's pre-merge minimum as Required Score. Production verification independently requires an actual score of 7/7 on these tiers.

  - Reuse equivalent rows and keep the agreed pre-merge proof.

  - When production verification is mandatory, pair each agreed item still `NOT PROVEN` at PR time with a concrete after-deploy verification.

  - Reuse an existing pending row when it covers the same check.

  - For Low and for Medium without `yes`, keep existing pending checks, including stage-only evidence at 6/7 or a human-run action.

- Carry each after-deploy row into the delivery report as `PENDING AFTER DEPLOY` and use the [shared PR evidence format](../../pr-proof-section/SKILL.md) for the PR.

  - Name the item, required score (7/7 for mandatory production verification), owner and timing. Omit scores for unscored human actions. Also list human-owned rows in the report's Attention section.

Share the result with §8.2's `/quality-gate` and, when opening a PR, `pr-creator` and `code-review-guide`. Preserve the draft policy.

- On success pass `--risk-tier-file` with the verified file.

- On failure omit the file and flag. Supply `Unknown` and the cause in the handoff. Render `Não avaliado` with the cause and validate with `--risk Unknown`.

## Open the PR (opt-in)

Only when `pr.wanted: true` (§1.2). Skip this section otherwise.

For `stack.wanted`, follow the [gated stack order](stacked-by-task-batch-end.md). Require [publication clearance for all targets](forced-refactor-split.md#reconcile-final-targets) before dispatch.

Before drafting or repeating a `pr-creator` dispatch, including resume after a normal Stop, follow [pending publication](failure-and-halt.md#pending-publication). Run [reconcile-publication.py](../scripts/reconcile-publication.py) for this PR from the [original workflow checkout](supervision.md#supervise-a-run), even when its branch has a separate checkout. Reuse checked files for prepared or pending work.

Dispatch `agent(subAgent=pr-creator, title=Draft the batch PR)` in **draft-only mode** only for `fresh` or a proven first draft before supervision. The coordinator keeps the checked body, final title and check results. Only the coordinator can publish.

- **CRITICAL: Use `pr-creator`, never `core:pr-creator`.** Both appear in the agent list. The generic GitHub agent `core:pr-creator` ignores `create-pr` and all requirements below.

Require §8.4 step 2 to confirm each remote head before publication.

The push runs even when the developer wants no PR.

- **CRITICAL: Reread this entire section immediately before dispatch.** Never rely on a compacted summary. A paraphrase like "follow create-pr conventions" omits the requirements below.

- Never dispatch `reviewer`, `spec-reviewer`, `plan-reviewer` or `test-reviewer`. Their shared hook allows writes only to `review_*.md` and `/tmp`, blocking `pr_*.final.md` in CWD.

## Dispatch prompt requirements

Immediately before dispatch, even after compaction, [read the complete prompt requirements](pr-draft-prompt.md). Spell out each one, including the output path, label and base. For approved refreshes, reread the same requirements.

## Publish the checked draft

Only the coordinator with a current [publication reservation](failure-and-halt.md#pending-publication) may send. For scheduled drafts also require the [scheduler handoff](scheduling.md#publish-and-reconcile). Immediately recheck permission, gates, repository, remote head SHA and base. Hold on drift or uncertainty.

Match returned `target` against authorization. Use its `repository`, `head` and `base`. Check frozen files against the validated bytes. Use only returned paths, even on retries.

For creates read `title` exactly from the returned `title_file`. Use the frozen `body_file` regardless of suffix or current checkout.

```sh
gh pr create --draft --repo "github.com/$repository" --head "$head" --base "$base" --title "$title" --body-file "$body_file"
```

For approved edits verify the returned `number`, head, base and revision. Match the live body exactly against frozen `previous_body_file`. Submit only the new body via [REST](../../gh-cli-usage/SKILL.md).

```sh
gh api --hostname github.com --method PATCH "repos/$repository/pulls/$number" -F "body=@$body_file"
```

Reconcile even on an existing PR or a lost reply. Require read-back of the exact target and content before recording success. Never enable auto-merge.

## Record the PR for the watch

Once the PR is created or updated, add its number to `notes.md` under `## Artifacts`.

The single watch covers every PR recorded there per [`watch-after-push.md`](watch-after-push.md). Earlier units' state files are gone by then.

## On failure

For a missing `gh` or failed create or update, follow [pending publication](failure-and-halt.md#pending-publication). Record the error and outstanding remote action. For other failures, [hold affected work](failure-and-halt.md#55---hold-affected-work). Never print a partial package.

Once this run's last PR has just been created under `Mode: native`, continue to [`batch-end-pr-native-link.md`](batch-end-pr-native-link.md) to register the stack. Skip otherwise.
