# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load before harness review or on failure, timeout, block or halt.

## Supervise a run

Recovery starts disabled. Only the installation operator may [enable or roll back supervision](#installation-handoff). Workers never approve their own revision. Missing or stale approval blocks automatic recovery and supervised PR writes. Report the reason and continue independent authorized work.

At §2.3 for each new `pr.wanted: true` unit, enter the verified workflow checkout. Keep it and the absolute state file path `$state` through delivery. Run [reconcile-publication.py](../scripts/reconcile-publication.py) with one JSON object on stdin.

```sh
python3 ~/unix-utils/configs/agents-cli/skills/implement/scripts/reconcile-publication.py "$state"
```

Before branch changes or dispatch, with all tasks pending, send `{"action":"initialize","client":"codex"}` or `{"action":"initialize","client":"claude"}`. Require `initialized` once.

For PR labels, initialization pins the [private plan](../SKILL.md#field-meanings) path, label and ordered parents. Parent branches can await push verification. Omit `publication_plan` for plain tasks.

Use mode `0600` for state, plan copy and PR inputs. Before tightening older permissions, verify ownership, contents and single regular file identity. Hold on doubt.

Report `hold` and defer publication. On return [inspect](#pending-publication) saved work. Never reinitialize.

When the live client can prove ownership, call [implement-loop-state.py](../scripts/implement-loop-state.py) with `--supervise <state-file>` and the absolute path to this unit’s state. Send JSON on stdin with `owner` (client, repository, session, instance, run), `expected_version` and `action`. Use the version returned after each change. Reread the checkpoint if a reply lacks a version.

- Use `start` with version zero for a proven new run only. Reuse an existing record after initialization or resume.
- `begin` saves `intent` with an operation ID (`original`), `target` and `effect` before acting.
- Pass the same `intent` to `confirm`. Advance the step only on matching independent evidence.
- Pass that `intent` to `retry` after a confirmed temporary failure. Send once only if the response grants that retry.

Hold the affected recovery on stale versions, unreadable output or missing ownership. Keep the reason and the last verified step. A checkpoint cannot grant a permission the caller lacks.

On startup or resume without a trusted owner, report verified progress and pending PR work for the matching session, client and checkout. Include the unit label, recoveries and evidence. Keep warnings until the user sees them. A reporting match grants no dispatch, retry or continuation.

For a standalone run, verify authority and ownership again at dispatch. A normal Stop can request one continuation per verified step. A confirmed temporary failure can earn one retry of the same operation after checking its effect. Neither compaction nor a different worker restores a spent attempt.

The installed Claude Code and Codex hooks lack proof of current ownership and waits. [Live checks](../../../lib/supervision/live.py) block automatic continuation and retries. Report the gap. Leave active goals to the client and never type into a terminal on a delay.

Respect pauses, policy stops, permissions, pending questions and work already in progress. If evidence or a reply channel is missing, report the reason and hold the affected operation. Continue independent authorized work.

Before repeating a PR dispatch, follow [pending publication](#pending-publication).

## Installation handoff

Before activation, require explicit user handoff, completed review convergence and fresh independent approval of the combined revision. Verify both clients, interruption, publication and rollback in isolated homes.

To upgrade an approved installation, [revoke the previous approval](#revoke-approval) before pinning the new commit. Keep dispatch stopped through activation.

### Activate supervision

Pin the full reviewed commit at `~/unix-utils`. On upgrades, repeat the retirement check below even after a successful rollback.

1. For upgrades and rollback, disable scheduling and reset. Remove the delayed sender. Immediately before changing approval, run [the retirement check](../../../hooks/lib/retired_resume_prompt.py).

   ```sh
   python3 ~/unix-utils/configs/agents-cli/hooks/lib/retired_resume_prompt.py
   ```

   Require exit zero and proof every sender stopped, including jobs past reservation. Hold on uncertainty. Never test in a real pane or cancel unrelated jobs.

2. Activate once with `python3 ~/unix-utils/configs/agents-cli/hooks/supervise-execution.py --activate <full-commit>`. Verify `active` is true and private `~/.local/state/agent-cli/supervision/approved-revision` matches the commit.

### Revoke approval

Stop dispatch and drain in-flight work. Read the previous full commit from `~/.local/state/agent-cli/supervision/approved-revision`. Follow [step 1](#activate-supervision) immediately before running `python3 ~/unix-utils/configs/agents-cli/hooks/supervise-execution.py --rollback <approved-commit>` with that commit.

Verify both `active: false` and removal of the approval file before reverting or upgrading. A stale approval can report inactive while still blocking activation.

Preserve checkpoints and spent allowances. Keep delayed typing disabled. Never restart work automatically.

## §5.2 - Record the attempt and obey the verdict

### Save a task review

Both clients follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../../reviewer-standards/SKILL.md). Keep judgment read-only.

1. Under lock, pin `review_assignment` from the request and `head` from the artifact independently of workers.

2. Start [`review_history`](../../../formats/review-history.md) with `assignment` and empty `rounds`.
   - Before dispatch, after results and on restart, run installed `review-state.py` with `--expected-assignment <assignment-file> --actual-revision <measured-head>`.

   Accept only after exit zero, decision review and head recheck.

3. Use the [review writer and reservation checks](../scripts/) from the harness root. Save JSON with `task` (ID), `previous` (exact history, initially `null`) and `review_history` (full proposal).

   ```sh
   python3 configs/agents-cli/skills/implement/scripts/implement-loop-state.py --save-review <state-file> <update-file>
   ```

   Save pending before discovery. Save results, decisions and immutable proof before acting. Each `review_id` and `index` pair counts once.

   After repairs, pin the revision and save the next pending round together before dispatch. Preserve identity, base and authority.

   Serialize other writes on `<state-file>.lock`. Stop, reload and reconcile failed or conflicting writes.

4. Preserve legacy `head`, `open` and `resolved` attempts, spending and outstanding IDs. Resolve ambiguities first.

   After migration, verify closures, validate history and obtain fresh approval before claiming dependents or entering gates.

### After approval

Reuse PASS only for unchanged work with current evidence. Changes invalidate approval. Only material edits after PASS permit successors. Never extend or overwrite completed reviews or bypass incomplete, failed, exhausted or held work.

Under `<unit-file>.lock` before dispatch, link the owning task to a separate persistent file outside `/tmp/implement_*`. Record its path, predecessor and successor review IDs, measured revision and edit reason. Preserve approvals, findings, evidence and spending.

Scope the file to this unit and assignment. Set `phase: "tasks"`, `attempts: []` and one `tasks` entry with the same `id`, `status: "in_progress"`, `depends_on: []` and actual `head`. Copy `review_assignment` changing only `review_id` and `revision` to match the link.

[Save and verify](#save-a-task-review) there. Resume the same pending successor with its evidence. Reconcile missing or inconsistent links, identity or evidence first. Hold affected work, dependents and publication until fresh `harness-reviewer` PASS on the full task diff.

The orchestrator enforces holds. Record required reruns on the original unit, which alone controls dispatch, budget and gates. Preserve tasks, counts, limits, phase, holds and permissions.

### Review decisions

Check the saved decision against the loop verdict. Missing evidence or authority blocks claims on the task and dependents. Continue independent work.

- Resume only unfinished `pending` work at the same index. Missing verdicts, disputed claims, incomplete confirmation, checks or specialist approval keep the task open.

- On `challenge`, complete missing or pending reassessments first. A `rejected` reassessment holds only its ID. Retry that ID only with the accepted revised diagnosis and approach.

- On `recovery`, follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md). Keep dependent work on hold until independent verification closes the defect.

  When the assigned worker has returned, confirm no one is still working on the task. If the owner, stop state or return is uncertain, wait.

  For an `in_progress` task, [save](#save-a-task-review) `worker_returned: true` with the task ID and identical `previous` and `review_history`. This returns the task to `pending` under lock. It grants no dispatch.

  Reload the task. Follow §3.1 to verify dependencies outside this unit before each claim and again before dispatch. Hold on missing evidence.

  Claim each action in a separate save. Dispatch only on a new receipt matching the `task`, original `id` and `action` (`investigate` or `repair`). A repeated save, missing receipt or mismatch grants nothing.

After reassessment or handoff, replay the task's saved decision without spending another round. Honor human stops and pending approvals.

On review `retry`, require `fail` with `can_review` and current evidence. Dispatch only independently confirmed blockers marked `repair` and authorized by §4. Batch them even when other IDs remain held. Hold retries without eligible repairs.

Run [focused checks](../../proof-review/SKILL.md) first. Send full diff, history, current results and [repair scope](../../reviewer-standards/SKILL.md). Require verified closures, passing checks, fresh full-task harness PASS and `pass` for §5.4.

Honor ordinary stops and review limits. On `stuck` use §5.3. Without independent or resumable work, report missing evidence and halt (§5.5).

### Record the attempt

Record each ordinary attempt separately with one outcome and signature.

- `fail` with `no-commits` for missing or unresolved commits.
- `timeout` with `timeout` for expired dispatches.
- `blocked` with the agent's exact blocker. Refer it directly to the human.

Each validated assessment spends one round. Exclude matched reviews from repeated signatures, task retries and batch charges. Retain unmatched charges and ordinary failures across restarts.

### Obey the verdict

After each attempt, run [implement-loop-state.py](../scripts/implement-loop-state.py) with `<state-file>`. Serialize parallel reports so it judges the latest attempt's task. Verify the target on replay.

| Verdict | Next step |
|---|---|
| Ordinary `retry` | Redispatch the same task with failure feedback (§4). |
| Review `retry`, `pending`, `challenge`, `recovery` | Follow [review decisions](#review-decisions). |
| `stuck` | Apply §5.3 for human blocks, repeated signatures, exhausted attempts or unresolved review stops. |
| `halt-budget` | Ordinary failures plus `gate_dispatches` reached the batch limit. Halt immediately (§5.5), even after a pass. |
| `reconcile-task`, `next-task`, `wait`, `gates`, `halted` | Follow [§5.4](../SKILL.md#54-on-an-accepted-done---advance) after a pass. |

Load `debug-standards` before retrying repeated failures. Reconciling a recorded pass consumes no retry.

Check `--budget` before dispatch. Honor holds in `--next-eligible` for single claims and `--eligible-set` for parallel claims. Empty results may indicate pending work. Eligibility grants no approval.

## §5.3 - On `stuck`: mark terminal, chain-abort dependents, advance

Set `status: "blocked"` with `reason: "blocked"` for self-reported blocks or `reason: "stuck"` for repeated failures.

The script skips blocked tasks. Use `completed` because `tasklist_update` lacks `blocked`. The batch report reads `reason`.

Before selection, follow `depends_on` transitively (§2.3). Give every dependent `status: "blocked"`, `reason: "blocked-upstream"` and tasklist status `completed`. Mark the terminal task and dependents `[Blocked]` in the plan (§6).

Only `pass` produces `next-task`. Run `implement-loop-state.py --next-eligible <state-file>` (§5.4). Repeat §3.4 for the selected `task`.

For `task: "none"`, check budget, reason and `in_progress`. Wait for live siblings or resume outstanding reviews when allowed. Otherwise halt (§5.5).

## Pending publication

If GitHub access alone blocks a push, draft or update, keep it pending. Preserve the phase. Log failure, branch, base and head commits, completed checks and next action in session notes. Never record unconfirmed pushes, present incomplete packages or mark delivery complete.

Run the leak check and both enabled gates locally. Pin the final checked commits. Prepare other eligible branches in order. Respect explicit delivery, merge and approval prerequisites. Failed gates, divergent branches and uncertain bases still require §5.5.

For branch selection and ancestry only, give `need-git-checkout.py`, branch lookup and the dependency guard a scratch plan copy. Add missing `Branch:` fields there only for finished local units with tips verified against checked commits. Preserve original push records. Never replace required remote checks with local tips.

In `tails`, confirm completed tasks, gates and remote refs in order. Rerun affected checks. Refresh the pinned plan only from verified parent pushes.

Preserve permission, target, final bytes and operation across compaction. Changed inputs require new approval. Before any repeat `pr-creator` dispatch, even after normal Stop, run [reconcile-publication.py](../scripts/reconcile-publication.py) per [setup](#supervise-a-run).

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

## §5.5 - Halt: stop where you stand and wait for the human

Halt when any condition applies.

- A `halted` or `halt-budget` verdict (§5.2 above, or §5.4).
- §5.3 finds no runnable task and at least one terminal task lacks `[Done]`.
- [the implementation workflow](../SKILL.md), §8.3 repo-green gate exhausting its fix attempts with a batch-caused failure still red.
- A push or PR failure outside [pending publication](#pending-publication).

- Set `phase: "halted"` for every unfinished unit, including earlier units awaiting publication. Do not resume a halted unit.

- Record each blocked task's required human action in `<scratchpad>/notes.md`.

- Keep outstanding batch-end `[Reminder]` entries `pending`. Gates, push, package and PR require a finished batch.

- Leave remaining PR labels untouched. Forbid branch creation and task dispatch for them.
- Report only blocked tasks and required actions briefly. Then run only `watch-pr` for existing PRs per `watch-after-push.md`.

After clearance, archive the state and start a fresh `/implement`. Carry forward spending, assignments, original evidence and unresolved reviews. Never restart the halted loop.
