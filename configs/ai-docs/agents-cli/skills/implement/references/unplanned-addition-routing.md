# Unplanned-addition routing

How the orchestrator routes each item a coder report returns beyond the plan: its Scouts, its Deviations, and any unplanned test or extra file.

Route each item by its kind, using the table below - never open one task per item.

Why: one task per item once left 95 open finding tasks after a single run, and the few that needed the human were buried among them.

## Routing table

| Kind of item | Route |
|---|---|
| Wrong or unguarded behavior inside the goal | `tasklist_add` one `[Scout][Important]` task, cite its id on the plan, and fix it inside the goal |
| A test never shown red, or an acceptance-criterion clause no test checks | `[Harness][Recommended]` task |
| A wrong doc, code comment, or title | `[Harness][Recommended]` task |
| A small fix the next PR touching that file can make in place | Drift - no task |
| An unplanned test that works | Append one learning-store record for it, as described below the table |
| An item already fixed | Dropped |
| A process slip, such as a hand-set RED timestamp or two units in one commit | Dropped |

For a working unplanned test, pipe this JSON object on stdin to `~/unix-utils/configs/ai-docs/agents-cli/scripts/append-learning-record.py`:

`{"kind":"unplanned_test","finding_id":"unplanned-test:<path>::<title>","catch_position":"unplanned-test","test_path":"<path>","test_title":"<title>","target_phases":["to-spec","to-plan"],"written_by":"implement","captured_at":"<ISO time>","session_id":"<id>"}`

`<path>` carries no `:line`, so a test that moves within its file keeps one `finding_id`, and `compare-plan-and-tests` writing the same path and title yields the same one, so the later batch learning run counts it once.

The record has no severity and no developer note, because the batch learning run reads each unplanned test from the store record alone and queues one learning aimed at the to-spec and to-plan phases.

A failed append (exit 1 or 2) is reported in the run's summary and the run keeps going.

Any other unplanned addition a chunk made goes into that PR's batch-end package, for the human to close there - never into its own task.

Why the package: the human reviews the PR's additions in one pass at batch end, while a separate task per addition is a status the human must flip one at a time.

## What stays with the coder

The coder agent files own how a Drift or Scout is decided mid-task (`~/.claude/agents/tdd-green-coder.md`, `~/.claude/agents/direct-coder.md`).

This file decides only what the orchestrator does with the report.
