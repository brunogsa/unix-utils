# GitHub access failures and PR reservations

## Pending publication

If GitHub access alone blocks a push, draft or update, keep it pending. Preserve the phase. Log failure, branch, base and head commits, completed checks and next action in session notes. Never record unconfirmed pushes, present incomplete packages or mark delivery complete.

Run the leak check and both enabled gates locally. Pin the final checked commits. Prepare other eligible branches in order. Respect explicit delivery, merge and approval prerequisites. Failed gates, divergent branches and uncertain bases still require §5.5.

For branch selection and ancestry only, give `need-git-checkout.py`, branch lookup and the dependency guard a scratch plan copy. Add missing `Branch:` fields there only for finished local units with tips verified against checked commits. Preserve original push records. Never replace required remote checks with local tips.

In `tails`, confirm completed tasks, gates and remote refs in order. Rerun affected checks. Refresh the pinned plan only from verified parent pushes.

Preserve permission, target, final bytes and operation across compaction. Changed inputs require new approval. Before any repeat `pr-creator` dispatch, even after normal Stop, run [reconcile-publication.py](../scripts/reconcile-publication.py) per [setup](supervision.md#supervise-a-run).

For a plain create use the original client, state and checkout. Replace the sample target with verified values.

```json
{"action":"inspect","client":"codex","kind":"create","target":{"repository":"shop/orders","head":"feature","revision":"0123456789abcdef0123456789abcdef01234567","base":"main"}}
```

Use literal GitHub branches. Require both `refs/heads/<head>` and the remote head to match `revision` even when another branch is current. For plain tasks and parentless PRs use `base.branch_override` or the [resolved branch](../../create-pr/SKILL.md) when null.

For a dependent PR or its first stack layer, use the first listed parent's literal `Branch` from the PR Breakdown. For every parent require matching `refs/heads/<parent>` and `refs/remotes/origin/<parent>` tips ancestral to the head.

If PR-2 depends on PR-1 with branch `feature`, pass `"base":"feature"` even when setup chose `main`.

For each stacked task add `layer` with its string task ID and use its branch as `head`. Later layers target the preceding task's branch. For an approved edit use `kind: edit` and add the integer PR `number`. A create never permits an edit.

1. **Inspect**. Run `action: inspect`. Only `fresh` permits a first draft. Reuse a checked draft when available.
   - For `prepared`, repeat step 2 with identical inputs after verifying permission and dispatch history. For `pending`, go to step 3.

2. **Begin**. Use `action: begin` with absolute private file paths. Pass the exact validated `.final.md` as `body_file` and finalizer's title as `title_file`.
   - For edits replace `title_file` with the verified prior body in `previous_body_file`.

3. **Reconcile**. After sending or losing a reply, pass `action: reconcile` with the same operation fields and no files.
   - Inspect after interruption. A failed initial read can leave a prepared draft without a send.

For steps 2 and 3, echo the latest `owner` and `original`. Pass `version` as `expected_version`. Hold on stale or incomplete results.

For units proven to predate supervision, verify dispatch history and GitHub independently. Adopt matches. Hold uncertainty for human review. For a verified unsent write reuse the checked draft or request its first draft.

Enroll once with `action: legacy`, the same operation and step 2 files. Omit `owner`, `original` and `expected_version`. Inspect on interruption. Hold missing intent or unenrolled layers. Never repeat enrollment.

- `begun` reserves the first send. Only the coordinator receiving `create` or `edit` may retry once after confirmed absence and a verified temporary failure.
- For either reservation, [send the frozen files](batch-end-pr.md#publish-the-checked-draft) once, then reconcile. A lost reservation stays spent.
- `adopt` confirms a match. Verify and record the PR without sending.
- On `hold` or `defer`, report the reason and continue independent work. When all work is blocked, apply §5.5 and preserve the queue.
