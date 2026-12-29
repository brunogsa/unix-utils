# Run supervision and operator handoff

## Check progress

Check each outcome at handoffs, checkpoints, resume and before expensive runs, even with recovery disabled. Count costly attempts such as full rehearsals across workers, revisions and errors.

Link each outcome's [scratchpad](../../scratchpad/SKILL.md) history from its task or, without a task, from session notes. Append before each decision. Preserve it across compaction. Count active seconds from zero, excluding pauses, human waits and downtime.

```json
{"outcome":"macOS rehearsal","holds":[],"events":[{"active_seconds":0,"kind":"checkpoint"}]}
```

List pauses, policy stops, exhausted attempts, missing permissions and pending answers in `holds`. Use the [helper](../scripts/implement-loop-state.py) with `--progress --help` for input details.

```sh
python3 -I ~/unix-utils/configs/agents-cli/skills/implement/scripts/implement-loop-state.py --progress < "$scratchpad/progress-826-macos.json"
```

- Append `checkpoint` after any evidence at each handoff or status check. Use `before_launch` for proposed expensive runs and `launched` for actual starts.
- Record `verified` for a reproduced defect, confirmed cause, verified fix or newly passing requirement. Reuse the same `evidence` ID for repeat results.
- Expect one incident before attempt three or at the next checkpoint after 30 active minutes without verified progress.

Follow `advice` within existing permissions and limits. On `clear`, continue normally. On `hold` or invalid input or output, defer only affected work.

### Challenge the next action

On `request_reader`, hold that retry. Record `reader_requested`. Immediately [dispatch one fresh read-only reviewer](../../dispatch-and-verify-agent/SKILL.md). Include the outcome, attempts, evidence, proposed action and all five questions in the initial request.

1. What moved us closer to delivery?
2. What already passed and still applies?
3. Could we solve this more simply?
4. What must be true for this action to help? How can we cheaply disprove it?
5. What's the smallest safe correction? Continuing unchanged is valid.

Continue independent work. On `await_diagnosis`, follow the existing request. Reconcile interrupted handoffs before replacing a failed launch.

Check the diagnosis. Preserve mandatory checks and fresh runs. Fix proven causes within scope. Queue broader improvements separately.

Record `resolved` with a fresh `evidence` ID for that check. Only the warning clock and count restart. Note the incident, decision and subsequent result in the scratchpad.

## Supervise a run

Recovery starts disabled. Only the installation operator may [enable or roll back supervision](#installation-handoff). Workers never approve their own revision. Missing or stale approval blocks automatic recovery and supervised PR writes. Report the reason and continue independent authorized work.

At §2.3 for each new `pr.wanted: true` unit, enter the verified workflow checkout. Keep it and the absolute state file path `$state` through delivery. Run [reconcile-publication.py](../scripts/reconcile-publication.py) with one JSON object on stdin.

```sh
python3 ~/unix-utils/configs/agents-cli/skills/implement/scripts/reconcile-publication.py "$state"
```

Before branch changes or dispatch, with all tasks pending, send `{"action":"initialize","client":"codex"}` or `{"action":"initialize","client":"claude"}`. Require `initialized` once.

For PR labels, initialization pins the [private plan](../SKILL.md#field-meanings) path, label and ordered parents. Parent branches can await push verification. Omit `publication_plan` for plain tasks.

Use mode `0600` for state, plan copy and PR inputs. Before tightening older permissions, verify ownership, contents and single regular file identity. Hold on doubt.

Report `hold` and defer publication. On return [inspect](failure-and-halt.md#pending-publication) saved work. Never reinitialize.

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

Before repeating a PR dispatch, follow [pending publication](failure-and-halt.md#pending-publication).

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
