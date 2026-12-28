# Unplanned-addition routing

Classify each Scout, Deviation, unplanned test or extra file in the coder report using the table below. Never create one task per item.

One run left 95 finding tasks open. The human had to search them for the few that needed a decision.

## Routing table

| Kind of item | Route |
|---|---|
| Wrong or unguarded behavior inside the goal | `tasklist_add` one `[Scout][Important]` task, cite its id on the plan, and fix it inside the goal |
| A test never shown red, or an acceptance-criterion clause no test checks | `[Harness][Recommended]` task |
| A wrong doc, code comment, or title | `[Harness][Recommended]` task |
| A small fix the next PR touching that file can make in place | Drift - no task |
| An unplanned test that works | Append one learning-store record for it, as described below the table |
| An item already fixed | Dropped |
| Missing or altered RED evidence | Hold the affected task and reconcile its evidence before acceptance |

For a working unplanned test, pipe this JSON object on stdin to `~/unix-utils/configs/agents-cli/scripts/append-learning-record.py`:

`{"kind":"unplanned_test","finding_id":"unplanned-test:<path>::<title>","catch_position":"unplanned-test","test_path":"<path>","test_title":"<title>","target_phases":["to-spec","to-plan"],"written_by":"implement","captured_at":"<ISO time>","session_id":"<id>"}`

Omit `:line` from `<path>` so a test keeps its `finding_id` when it moves within a file.
`compare-plan-and-tests` produces the same ID for that path and title, so batch learning counts the test once.

Omit severity and the developer note. Batch learning reads only the stored test record and queues one lesson for the to-spec and to-plan phases.

On append failure (exit 1 or 2), report the error in the run summary and continue.

Include other additions from each task in that PR's batch-end package. The human can resolve them in one review without updating separate tasks.

## What stays with the coder

`~/.claude/agents/tdd-green-coder.md` and `~/.claude/agents/direct-coder.md` define how coders identify Drift and Scouts during a task.
These routing rules apply only to the orchestrator handling their reports.
