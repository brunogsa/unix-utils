# Intent fetch - outputs and exit codes

What the shared intent-fetch step of `wave1-context-prep.md` writes, and how the caller reads each exit code.

## First pass and conditional follow-ups

The first pass writes `pr.md`, `parent-<n>.md` and `ticket-<KEY>.md`. It never fetches a Linear project, a Jira epic or a Jira parent, and never a GitHub issue.

The second pass, run only when the caller's need judgment over the first pass found no stated need, fetches those for the tickets the first pass saved.

```bash
~/.claude/skills/code-review-pipeline/scripts/fetch-issue-context.py \
  --intent-dir "$work_dir/intent" --follow-ups-only
```

It writes `project-<name>.md` (Linear project) and `epic-<KEY>.md` (Jira epic or parent) for each ticket that has one. A caller that skips it reads no project or epic file, and the step never fetches one on its own.

It takes any work dir, so a skill run outside `/pr-review` (such as `code-review-guide` from `create-pr`) runs the same step into its own work dir and reads the same files.

The step logs one `issue-context: <KEY> not found, no intent file` line on stderr per ticket no tracker knows. A ticket with no project, epic or parent writes no file and is never a failure.

`--known-prefixes-only` keeps a bare key only when its prefix is a Linear team key or a Jira project key, so a false positive such as `SHA-256` or `UTF-8` is never fetched and never flagged. A failed key listing exits 3: stop like any harness failure.

A ref the PR itself links (a manifest `tickets` entry) that every tracker asked answers not found is written to `intent/broken-refs.md`, one `## 🟡 [Recommended] <KEY>` entry per ref, with its `Anchor:` line (the first line of `commentable-lines.txt`) and a PT-BR body that says it concerns the PR as a whole.

Post each entry as a finding on that anchor. A not-found epic, Linear project, Jira parent or stack-parent ticket gets no entry.

A harness failure exits 3 naming the ticket and the error: a tracker call that timed out after its one retry, an unreadable tracker answer, or an intent file that could not be written. Stop before any leg runs and post nothing; print the work dir path.

Every failed fetch is also recorded in `intent/failed-sources.json`, a list of `{role, ref, error}` entries whose role is `linked ticket`, `stack parent` or `follow-up`. The file is not a `.md`, so a reader of the intent files skips it. The second pass appends its entries to the first pass's.

The first pass exits 4 when the only failures are stack-parent tickets. It still wrote every other source, so the caller judges the need from those.

When they state the need, the caller goes on and names each failed stack parent and its error in the run report. When they do not, it first runs the `--follow-ups-only` second pass if a loaded ticket names a project, epic or parent.

It judges those files too, and stops as on exit 3 only when no follow-up exists or the follow-ups also state no need.

A linked-ticket failure always exits 3. The second pass exits 3 on any failure, and exits 2 when `intent/` holds no first pass.
