---
name: record-session-notes
description: "Resolve a session scratchpad and preserve working notes or handoff briefs for another turn or agent. Returns the scratchpad or written artifact path."
user-invocable: false
---

# Record session notes

Accept the session identity and requested operation. Resolve the scratchpad for a location request. For a note or brief, also accept its content and write it to the appropriate file. Return the resolved or written path. Send actionable notes to [track-session-tasks](../track-session-tasks/SKILL.md).

## Note-taking discipline

- [Instruction] Within your system prompt's scratchpad directory, keep two files with two contracts: `notes.md` for terse, continuous working notes, and `<skill>-brief.md` for a zero-context hand-off.
  - [Why] One file serving a terse-memory reader and a zero-context reader at once inflated notes past what the first wants.

- [Instruction] Route each `notes.md` note under one fixed heading (`## Findings`, `## Decisions`, `## Rejected`, `## Open questions`, `## Artifacts`) as `trigger - short why`, aiming ~128 chars, unenforced.
  - [Why] Headings keep notes findable without taxing every turn, and a hard cap would fight a rare longer note.

- [Instruction] **Write every note-worthy item to its surface the moment it appears - never carry it in working memory.**
  - [Why] AI memory is lossy and silently so - unwritten items vanish on compaction or session end.

- [Instruction] When no scratchpad is named in Codex, use `codex_scratchpad.py` with the session ID to prepare `/tmp/agent-cli/codex/<sessionId>/scratchpad`.
  - [Why] A session keeps its scratch files across workspace changes, and the resolver reuses an existing legacy directory.
  - [Example] `python3 ~/unix-utils/configs/ai-docs/agents-cli/scripts/codex_scratchpad.py "$CODEX_THREAD_ID"`

- [Instruction] Persist to `notes.md` only state expensive to reconstruct - counts, verdicts, decisions, rejected approaches - pointing at large payloads and references (path, line range, link) instead of copying them in.
  - [Why] An unneeded note buries the notes that matter, and a copied payload goes stale where a pointer re-reads fresh.

- [Instruction] Update or delete a `notes.md` entry the moment reality diverges from it.
  - [Why] A stale entry gets trusted as current and steers work wrong - currency is what keeps the surface worth consulting.

- [Instruction] When a `notes.md` question, concern, or insight becomes actionable, move it to the TaskList, deleting the note.
  - [Why] An actionable item left in `notes.md` has no status to flip, so it silently never runs.

- [Instruction] On resume or after compaction, re-ground from `notes.md` - re-read the file and trust it over recalled context.
  - [Why] Post-compaction recall feels complete but is a summary; the file re-reads verbatim as a checkable fact.

- [Instruction] A dispatched subagent gets its own, different scratchpad directory - pass your own resolved path explicitly in its dispatch prompt if it must read yours.
  - [Why] Its environment carries only its own directory, so an unstated path leaves it with no way to find your notes at all.
