---
name: scratchpad
description: "Use for temporary files, working notes, review artifacts, resuming after compaction or handing off context. Resolve the session scratchpad and write notes or handoff briefs when requested."
user-invocable: false
---

# Scratchpad

Find the scratchpad for the current session. Return its path when asked.

For a note or brief, write the supplied content to the appropriate file and return its path. Send actionable notes to [tasklist](../tasklist/SKILL.md).

## File lifetime

Keep temporary scripts, dumps and diff snapshots in the session scratchpad so they cannot enter a commit.

Leave review files and anything the user needs throughout the worktree's lifetime untracked in the working directory. Examples include specs, plans, delivery reports and `proofs/`.

## Note-taking discipline

- Keep `notes.md` and one [interview brief](../../formats/interview-brief.md) per interview in the session scratchpad. Name each brief `<skill>-interview-brief.md`, adding a unique suffix before `.md` on collision.
  - Handoff details made the working notes too long to consult on each turn.

- Write each `notes.md` entry as `trigger - short why` under `## Findings`, `## Decisions`, `## Rejected`, `## Open questions` or `## Artifacts`, following the shared [note format](../../formats/note.md).
  - Fixed headings make notes easy to find.

- **Record each item worth keeping in the appropriate file as soon as it comes up. Never rely on working memory.**
  - Compaction or session end can erase unwritten details without warning.

- If Codex gives you no scratchpad path, read [references/codex.md](references/codex.md) to find it.
  - Claude Code names the scratchpad in its system prompt. Codex finds it from the session ID.

- In `notes.md`, save only details hard to reconstruct, including counts, verdicts, decisions and rejected approaches.
  - For each meaningful attempt, record what changed, the evidence and why you kept or rejected it.
  - Cite large items and references by path, line range or link instead of copying them.
  - Extra notes hide key decisions, and copied content goes stale when the source changes.

- Link the active interview brief from `notes.md`. Keep interview decisions, questions and messages in the brief itself.
  - A single record avoids conflicting copies during recovery.

- Update or delete a `notes.md` entry as soon as it becomes inaccurate.
  - A reader who trusts an outdated entry may act on a decision that no longer applies.

- When a note needs action, move it from `notes.md` to the tasklist.
  - A note has no task status, so the work can go unnoticed.

- When a decision, unresolved pause or evidence link changes, refresh the top of `notes.md`. Keep earlier entries below `## History` on disk.
  - Both clients restore up to 6,000 bytes before the history heading. See [Anthropic's guidance on compaction](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents).

- On resume or compaction, read the current sections first. Consult history only when a decision needs verification.

- As a task owner, return the changed task IDs, evidence and blockers. Include the path to any large report.
  - The next owner can check a finding without loading the entire report.

- For an active interview, read the goal, next step, decisions and open questions, then the latest relevant round. Consult earlier rounds and research as needed.
  - The summaries let you resume without rereading every message.

- If a subagent needs your notes, include the full path to your scratchpad in the prompt you send it.
  - Each subagent receives only its own scratchpad directory and cannot infer yours.
