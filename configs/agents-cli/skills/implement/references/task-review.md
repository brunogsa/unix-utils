# Harness task review and recovery

## §5.2 - Record the attempt and obey the verdict

### Save a task review

Both clients follow [shared dispatch](../../dispatch-and-verify-agent/SKILL.md) and [reviewer standards](../../reviewer-standards/SKILL.md). Keep judgment read-only.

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

Check the saved decision against the loop verdict. Missing evidence or authority blocks claims on the task and dependents. Continue independent work. Follow [shared dispatch](../../dispatch-and-verify-agent/SKILL.md) at the [round limit](../../../formats/review-history.md#assignment-and-rounds). Keep the exhausted history through human clearance.

- Resume only unfinished `pending` work at the same index. Missing verdicts, disputed claims, incomplete confirmation, checks or specialist approval keep the task open.

- On `challenge`, complete missing or pending reassessments first. A `rejected` reassessment holds only its ID. Retry that ID only with the accepted revised diagnosis and approach.

- On `recovery`, follow [shared dispatch](../../dispatch-and-verify-agent/SKILL.md). Keep dependent work on hold until independent verification closes the defect.

  When the assigned worker has returned, confirm no one is still working on the task. If the owner, stop state or return is uncertain, wait.

  For an `in_progress` task, [save](#save-a-task-review) `worker_returned: true` with the task ID and identical `previous` and `review_history`. This returns the task to `pending` under lock. It grants no dispatch.

  Reload the task. Follow §3.1 to verify dependencies outside this unit before each claim and again before dispatch. Hold on missing evidence.

  Claim each action in a separate save. Dispatch only on a new receipt matching the `task`, original `id` and `action` (`investigate` or `repair`). A repeated save, missing receipt or mismatch grants nothing.

After reassessment or handoff, replay the task's saved decision without spending another round. Honor human stops and pending approvals.

On review `retry`, require `fail` with `can_review` and current evidence. Dispatch only independently confirmed blockers marked `repair` and authorized by §4. Batch them even when other IDs remain held. Hold retries without eligible repairs.

Have workers [choose and justify repairs](../../dispatch-and-verify-agent/SKILL.md) before editing. Within each authorized repair batch, fix and verify shared tooling before dependent repairs. Hold only repairs that need a blocked prerequisite. Repeat the affected [fast checks](../../test-standards/SKILL.md) after each relevant edit.

Run [focused checks](../../proof-review/SKILL.md) first. Send full diff, history, current results and [repair scope](../../reviewer-standards/SKILL.md). Require verified closures, passing checks, fresh full-task harness PASS and `pass` for §5.4.

Honor ordinary stops and review limits. On `stuck` use §5.3. Without independent or resumable work, report missing evidence and halt (§5.5).
