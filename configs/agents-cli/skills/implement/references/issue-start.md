# Issue start - assign a task's issue to the user and set it In Progress

Only §3.4 reads this when a task starts. Proceed only if the PR entry names an issue, `notes.md` has no recorded outcome and the access check below passes.

Every tracker call goes through the [issue-tracker](../../issue-tracker/SKILL.md) skill, naming the tracker this file resolves.

## Which tracker and issue belong to a task

- The tracker is the first word of the plan's `Issues: <tracker> \`<container URL>\`` line: `linear`, `jira` or `github`.

- A plan written before 2026-12-19 carries a legacy `Linear: \`<URL>\`` line instead, which means tracker `linear`. Accept it until 2027-03-19.

- Find the `### PR-N.` entry listing this task in `**Tasks**:` and read its `**Issue**:` field. `plan-to-issue-tracker` writes one issue per PR.

- Read a legacy `**Linear**:` field the same way until 2027-03-19.

- Pass the backtick-wrapped URL to issue-tracker as the issue id. A field holding no URL is a `failed: unparseable field` outcome.

- Skip tasks outside any PR without a note. A `Single PR.` plan or `[Clarify]` task has no PR issue to claim.

- Never claim the plan's document-level `Issues:` or `Linear:` line. It identifies a container.

- A plan with neither line names no tracker. Record `failed: no tracker named` and claim nothing.

- Never guess the tracker from the issue key, since `ACME-123` looks the same on Linear and Jira.

Wait for task activation. Claiming all issues at the start of a `<task-ids>` run spanning PR-1 and PR-2 would mark PR-2 In Progress before work starts.
A chain-abort could cancel that work entirely.

## Access gate, once per run

- **`linear`** - run `~/unix-utils/configs/agents-cli/scripts/get-enabled-modules.py` and claim only when it prints `linear=true`.

- **`jira` or `github`** - run issue-tracker's Check access and claim only on `ok`.

Without access, claim nothing and record `skipped: <missing prerequisite>` once in `notes.md`.

## The write, decided by the issue's current status

Use issue-tracker's Read issue to get the status, assignee and URL.

- **Not started** → one Update fields call setting the assignee to the user and the status to `In Progress`.

- Not started means Linear triage, backlog or unstarted, Jira's To Do category, or an open GitHub issue.

- **Already `In Progress`** → set the assignee to the user when it is empty or someone else; otherwise write nothing.

- **Any later or unknown status** (In Review, Done, canceled, a closed GitHub issue) → write nothing and flag it. Moving it back to In Progress would undo a later stage.

- **No `In Progress` status on the tracker** (plain GitHub Issues has only open and closed) → still assign the issue and record `flagged: no In Progress status`.

If a teammate holds the issue, reassign it to the user as requested. Record the previous assignee's name so the package identifies whose issue moved.

Match `In Progress` case-insensitively. Never choose "the first started status". Some trackers do not document status order, so a positional choice could select In Review.

On rerun, write nothing if the issue is already In Progress and assigned to the user.

## Failures never block the run

If a tracker call fails because of an outage, missing issue or permission error, record the error for that issue and dispatch the task.
The plan contains enough information to continue without the tracker.

## Reporting

Record outcomes immediately under `## Artifacts` in `notes.md`. Later tasks can see which issues were claimed, and the batch-end package can recover the outcomes after compaction.

The package's **Tracker issues** line lists, per issue, its URL and one outcome:

- `claimed` - moved to In Progress and assigned to you.
- `already yours` - no write.
- `reassigned from <name>` - taken from a teammate; tell them.
- `flagged: <status>` - left untouched because it was past In Progress or its status was unknown.
- `skipped: <prerequisite>` - the tracker failed the access gate.
- `failed: <error>` - the call that failed and its error text.
