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

- [Instruction] Keep two files in the scratchpad directory your system prompt names. Use `notes.md` for concise working notes and `<skill>-brief.md` for handoffs to readers without prior context.
  - [Why] Handoff details made the working notes too long to consult on each turn.

- [Instruction] Write each `notes.md` entry as `trigger - short why` under `## Findings`, `## Decisions`, `## Rejected`, `## Open questions` or `## Artifacts`. Aim for about 128 characters.
  - [Why] Fixed headings make notes easy to find. A hard limit would cut off the occasional longer note.

- [Instruction] **Record each item worth keeping in the appropriate file as soon as it comes up. Never rely on working memory.**
  - [Why] Compaction or session end can erase unwritten details without warning.

- [Instruction] Read [references/codex.md](references/codex.md) to resolve the scratchpad when running under Codex with no scratchpad named.
  - [Why] Claude Code names the scratchpad in its system prompt, while Codex must resolve it per session.

- [Instruction] In `notes.md`, save only details costly to reconstruct, including counts, verdicts, decisions and rejected approaches. For large payloads and references, cite paths, line ranges or links without copying content.
  - [Why] Extra notes hide key decisions, and copied payloads go stale when the source changes.

- [Instruction] Update or delete a `notes.md` entry as soon as it becomes inaccurate.
  - [Why] A reader who trusts an outdated entry may act on a decision that no longer applies.

- [Instruction] When a note needs action, move it from `notes.md` to the tasklist.
  - [Why] A note has no task status, so the work can go unnoticed.

- [Instruction] On resume or after compaction, reread `notes.md` and trust it over recalled context.
  - [Why] Compaction summarizes the session. The file preserves the original notes for verification.

- [Instruction] If a subagent needs your notes, include your resolved scratchpad path in its dispatch prompt.
  - [Why] Each subagent receives only its own scratchpad directory and cannot infer yours.
