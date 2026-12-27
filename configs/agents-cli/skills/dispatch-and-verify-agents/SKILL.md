---
name: dispatch-and-verify-agents
description: "Use before splitting work, choosing or dispatching a specialist, requesting an independent review or verifying agent output. Return the dispatch result or fresh verification evidence."
user-invocable: false
---

# Dispatch and verify agents

To start an agent, use the assigned task and prepared inputs. To verify its work, use the agent’s report and anything it produced.

Apply the rules below. Return the result of starting the agent or fresh evidence from verification.

- Read [references/claude-code.md](references/claude-code.md) before dispatching when running under Claude Code.
  - It holds the `Agent` description format that only Claude Code uses.

- Read [references/codex.md](references/codex.md) before dispatching when running under Codex.
  - It holds the commentary line Codex needs before `spawn_agent`, since its UI shows no dispatch label.

## Subagents

- **CRITICAL: Run independent tasks in parallel by default.** When tasks are independent by file, module, target, ERP or service, start one subagent per task in a single message.
  - Running independent tasks in sequence costs the user time even when token use stays the same.
  - Example. Running six tasks in sequence just because the plan lists them in order wastes time. Group tasks by file and start groups that share no files together.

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

- Stop the agent and reassign a smaller task if it hits the turn cap or if neither it nor its children write to the transcript for 16 minutes.
  - In 99% of healthy runs, the longest silence lasts under 10.2 minutes. Waiting past 16 wastes time.

- Treat 32 minutes as a soft limit. When an agent exceeds it, decide whether to split its task or treat it as stuck.
  - Half of all subagents finish within 3.3 minutes. After 32, the task is too large or the agent is stuck.

- Use the dispatch format in your tool's reference. Include a brief goal, the task number if assigned, and the effective model and effort.
  - The user can see each agent’s task, model and effort as it starts.

- **CRITICAL: Use a subagent with fresh context if reviewing your own work could bias how you verify it, compare meanings or judge quality.**
  - A fresh agent sees the work and the question without inheriting the author’s assumptions.

- **Verify every subagent claim.** Check changes against the diff, file or output. Recheck findings at higher tier or effort, or run two subagents and compare results in main.
  - Rereading the same files in the main session uses the context delegation saved.
  - Example. If the user repeats a subagent’s finding, verify it just as you would the original claim. Repetition adds no evidence.

## Changes to the personal harness

The orchestrator sends one complete request or plan task to a fresh [harness-reviewer](../../agents/harness-reviewer.md). Include changes to instructions, skills, agents, formats, hooks, settings, tests, tools and their installation, wherever they live.

Supply the original request, source roots, full diff including new files, and verification results.

Include applicable checks from [skill standards](../skill-standards/SKILL.md), [agent standards](../agent-standards/SKILL.md) and the link and resource checks in [harness consistency](../harness-consistency-check/SKILL.md).

The reviewer can also judge individual fixes when given the full assignment and required output. Keep separately mandated specialist reviews.

If the client has yet to load the role, give a fresh `reviewer` the full definition and inputs. Its permissions can be broader.

Accept that fallback only if its tool history confirms fresh context, no writes and no child calls. Without that evidence, keep the task open until the dedicated role is available.

Only a PASS covering the final change permits completion or merge. Keep missing reviews and unresolved findings open. Send the full task diff on every harness review.

## Review loops

- For other reviews after the first round, send only the diff since the previous round and enough context to understand it.
  - Repeated full reviews cost another read and prolong the loop with minor findings in unchanged text.
  - Example. Over 22 days, spec-editor ran 282 times ($960) and spec-reviewer 142 times ($939). One session alone called the editor 146 times and the reviewer 105 times.

- In each round, send all the findings you accept to the fixer in one call.
  - Each extra dispatch makes the fixer reread the whole artifact, as the 282 editor runs above show.

- For `implement` tasks, follow [§5.2](../implement/references/failure-and-halt.md) for retry limits. For other loops, set a round limit and stop there to report outstanding findings.
  - Loops exceeded to-spec's "2 reviews, no loop" limit. Only the user can decide whether more rounds are worth it.
