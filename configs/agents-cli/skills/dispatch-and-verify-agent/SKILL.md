---
name: dispatch-and-verify-agent
description: "Use when choosing a specialist, assigning one task, requesting independent review or verifying a worker’s result. Check permissions and return the launch status or verified evidence."
user-invocable: false
---

# Dispatch and verify one agent

Give one agent a bounded task. For multiple assignments, [swarm](../swarm/SKILL.md) coordinates the group and calls this skill for each worker.

- Read [references/claude-code.md](references/claude-code.md) before dispatching when running under Claude Code.
  - It holds the `Agent` description format that only Claude Code uses.

- Read [references/codex.md](references/codex.md) before dispatching when running under Codex.
  - It holds the commentary line Codex needs before `spawn_agent`, since its UI shows no dispatch label.

## Check one assignment

Identify the owner, inputs, allowed paths, evidence required and stopping point. Check the caller’s authority and current capacity before dispatch. For a group, use the coordinator’s current records.

Run [the dispatch check](../../hooks/check-subagent-dispatch-policy.py) with `--check-scope` and one JSON object on stdin. Both clients use this command separately from their automatic model and role checks.

```json
{
  "paused": false,
  "assignments": [],
  "observed": {},
  "launch": {
    "id": "inspect",
    "action": "work",
    "authorized": true,
    "capacity": true,
    "writes": false,
    "writes_allowed": false
  }
}
```

List prior IDs in `assignments`. Keep the proposed ID in `launch` until the check passes. Set `authorized` only after verifying prerequisites and authority. Set `capacity` from a fresh check of client slots and [machine headroom](../../scripts/check-machine-headroom.py).

Set `writes` from the proposed work and `writes_allowed` from the granted scope. A read-only assignment can proceed without write access. Unknown authority or capacity blocks launch.

A race, lateral session or publication also needs explicit permission for that specific action. Supply `race`, `lateral` or `publish` as the action and include only confirmed grants in the top-level `permissions` list. Keep privileged actions in the authorized session. A successful check grants no new rights.

Proceed only on exit 0. On exit 1, preserve work and report the hold. On exit 2 or a failed check, correct the inputs or restore the check before retrying.

## Choose and supervise the worker

- Delegate TaskList items outside the main goal, including `[Side]` and `[Scout]`, to a subagent. Use `lateral-session` only on request for a new session, window or tmux.
  - Files for unrelated work take up context the main task needs.

- Use the [TDD chain](../test-driven-development/SKILL.md) if you can name an input that produces different behavior before and after the change. Otherwise use `direct-coder`.
  - Without such an input, a test can only check the text you typed. You cannot show the old behavior failing.

- Never use the TDD chain for documents, specs, plans or other non-code edits, even if you can name an input that produces different behavior.
  - Writing and maintaining tests for prose costs more than the regressions they catch.

- Keep actions that require permission, such as commits, pushes and replies, in the main session. Delegate the rest.
  - Only the main session displays permission prompts, so a subagent cannot complete these actions.

- Keep each agent assignment well below 64 turns. Group mechanical edits into batches of 4 to 6 files. Specify when each loop that collects or checks results must stop.
  - Five sessions lost all work on a task when an agent reached the cap or went silent for 45 minutes.

- At the turn cap or after 16 minutes of transcript silence across the worker and its descendants, request a stop for the worker, all descendants and all subprocesses.
  - In 99% of healthy runs, the longest silence lasts under 10.2 minutes. Waiting past 16 wastes time.
  - [Confirm inactivity](#replace-a-failed-attempt) before reassigning smaller tasks. A silent worker can still write files.

- Treat 32 minutes as a soft limit. When an agent exceeds it, decide whether to split its task or treat it as stuck.
  - Half of all subagents finish within 3.3 minutes. After 32, the task is too large or the agent is stuck.

- Use the dispatch format in your tool's reference. Include a brief goal, the task number if assigned, and the effective model and effort.
  - The user can see each agent’s task, model and effort as it starts.

- **CRITICAL: Use a subagent with fresh context if reviewing your own work could bias how you verify it, compare meanings or judge quality.**
  - A fresh agent sees the work and the question without inheriting the author’s assumptions.

- **Verify every subagent claim.** Check changes against the diff, file or output. Recheck findings at higher tier or effort, or run two subagents and compare results in main.
  - Rereading the same files in the main session uses the context delegation saved.
  - Example. If the user repeats a subagent’s finding, verify it just as you would the original claim. Repetition adds no evidence.

## Verify the result

Inspect the actual output and check the assigned scope. Map IDs to states in `observed`. Use `verified` only after checking the evidence.

Use `running`, `failed_launch`, `stopped`, `unconfirmed` or `missing_evidence` for other outcomes. Omit an observation when you have none. A missing result, prohibited write or unsupported claim blocks acceptance.

To verify a result or group, send only `paused`, `assignments` and `observed` to the same command. Set `paused` to false for acceptance. Omit both `launch` and `permissions`, even after an authorized race. The check rejects grants during verification.

List every required assignment and descendant in `assignments`. Limit `observed` to those IDs. Only a successful check and the caller’s required reviews let the owner accept the work.

Keep every attempt, including failed launches, in the history for launch checks and [swarm’s pause procedure](../swarm/SKILL.md), even for one worker. Keep retry links in that history outside the check’s JSON.

### Replace a failed attempt

Before retrying, independently confirm that the original worker, all descendants and all subprocesses are inactive. Check launches in flight even if the client returned no handle. Hold the assignment and its dependents while activity remains uncertain.

Use one or more replacements. Give each a fresh, unique ID and record its share of the original assignment alongside the failed ID. Run each launch check against the full history. Independently verify each replacement’s scope and evidence.

For acceptance only, substitute the verified IDs for the failed ID if they cover the original scope exactly once, without gaps or overlaps. Keep every attempt’s descendants unless their own verified replacements cover them. Any unresolved descendant blocks acceptance.

For example, if a confirmation pass named `confirm` hits the turn cap, confirm inactivity. Give `confirm-a` findings 1 and 2 and `confirm-b` findings 3 and 4. Keep all three attempts for launches and pauses. Verify both halves before replacing `confirm`.

## Changes to the personal harness

The orchestrator sends one complete request or plan task to a fresh [harness-reviewer](../../agents/harness-reviewer.md). Include changes to instructions, skills, agents, formats, hooks, settings, tests, tools and their installation, wherever they live.

Supply the original request, source roots, full diff including new files, and verification results.

Include applicable checks from [skill standards](../skill-standards/SKILL.md), [agent standards](../agent-standards/SKILL.md) and the link and resource checks in [harness consistency](../harness-consistency-check/SKILL.md).

The reviewer can also judge individual fixes when given the full assignment and required output. Keep separately mandated specialist reviews.

If the client has yet to load the role, give a fresh `reviewer` the full definition and inputs. Its permissions can be broader.

Accept that fallback only if its tool history confirms fresh context, no writes and no child calls. Without that evidence, keep the task open until the dedicated role is available.

Only a PASS covering the final change permits completion or merge. Keep missing reviews and unresolved findings open. Send corrections through the review loop below.

## Review loops

- After the first review round, send only the diff since the previous round and enough context to understand it.
  - Repeated full reviews cost another read and prolong the loop with minor findings in unchanged text.
  - Example. Over 22 days, spec-editor ran 282 times ($960) and spec-reviewer 142 times ($939). One session alone called the editor 146 times and the reviewer 105 times.

- In each round, send all the findings you accept to the fixer in one call.
  - Each extra dispatch makes the fixer reread the whole artifact, as the 282 editor runs above show.

- Set a round limit for every review loop. At the limit, report outstanding findings to the user and stop.
  - Loops exceeded to-spec's "2 reviews, no loop" limit. Only the user can decide whether more rounds are worth it.
