# Issue start - assign a task's issue to the user and set it In Progress

One caller loads this: §3.4, as a task becomes active, only when the task's PR entry carries an issue with no outcome recorded in `notes.md` yet and the tracker passes the access gate below.

Every tracker call goes through the [issue-tracker](../../issue-tracker/SKILL.md) skill, naming the tracker this file resolves.

## Which tracker and issue belong to a task

- The tracker is the first word of the plan's `Issues: <tracker> \`<container URL>\`` line: `linear`, `jira` or `github`.

- A plan written before 2026-12-19 carries a legacy `Linear: \`<URL>\`` line instead, which means tracker `linear`. Accept it until 2027-03-19.

- The issue is the `**Issue**:` field of the `### PR-N.` entry whose `**Tasks**:` lists the task - `plan-to-issue-tracker` writes one issue per PR.

- Read a legacy `**Linear**:` field the same way until 2027-03-19.

- Pass the backtick-wrapped URL to issue-tracker as the issue id. A field holding no URL is a `failed: unparseable field` outcome.

- A task listed under no PR - a `Single PR.` plan, or a `[Clarify]` task - has no issue to claim. Skip it without a note.

- Never claim the plan's document-level `Issues:` or `Linear:` line - it names a container, not an issue.

- A plan with neither line names no tracker. Record `failed: no tracker named` and claim nothing.

- Never guess the tracker from the issue key, since `ACME-123` looks the same on Linear and Jira.

Why at task activation, not at run start: a `<task-ids>` run spanning PR-1 and PR-2 would otherwise mark PR-2's issue In Progress before any of its tasks began, or for work a chain-abort then cancels.

## Access gate, once per run

- **`linear`** - run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-enabled-modules.py` and claim only when it prints `linear=true`.

- **`jira` or `github`** - run issue-tracker's Check access and claim only on `ok`.

Without access, claim nothing and record `skipped: <missing prerequisite>` once in `notes.md`.

## The write, decided by the issue's current status

Read the issue with issue-tracker's Read issue: status, assignee and URL.

- **Not started** → one Update fields call setting the assignee to the user and the status to `In Progress`.

- Not started means Linear triage, backlog or unstarted, Jira's To Do category, or an open GitHub issue.

- **Already `In Progress`** → set the assignee to the user when it is empty or someone else; otherwise write nothing.

- **Any later or unknown status** (In Review, Done, canceled, a closed GitHub issue) → write nothing and flag it. Moving it back to In Progress would undo a later stage.

- **No `In Progress` status on the tracker** (plain GitHub Issues has only open and closed) → still assign the issue and record `flagged: no In Progress status`.

Reassign an issue a teammate holds - the user decided that, so a claimed issue is always theirs. Record the previous assignee's name so the package can say whose issue moved.

Match the status named `In Progress` in any case, never "the first started status". Why: status order is not documented on every tracker, so picking by position could land the issue in In Review.

The claim is idempotent: a re-run finds the issue In Progress and assigned to the user, and writes nothing.

## Failures never block the run

A failed issue-tracker call - tracker down, issue not found, no permission - records the error for that issue and the task's dispatch goes ahead.

Why: the plan is complete without the tracker, so a tracker outage costs the issue's status, never the batch.

## Reporting

Write each issue's outcome to `notes.md` under `## Artifacts` the moment it lands, so the batch-end package survives a compaction and later tasks see the issue as already claimed.

The package's **Tracker issues** line lists, per issue, its URL and one outcome:

- `claimed` - moved to In Progress and assigned to you.
- `already yours` - no write.
- `reassigned from <name>` - taken from a teammate; tell them.
- `flagged: <status>` - left untouched because it was past In Progress or its status was unknown.
- `skipped: <prerequisite>` - the tracker failed the access gate.
- `failed: <error>` - the call that failed and its error text.
