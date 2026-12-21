# Intent fetch - outputs and exit codes

The collector returns the source files, broken references and read failures from each pass.

## First pass and conditional follow-ups

Run the first pass in a fresh intent directory. Otherwise, files from earlier runs can look like successful reads. This pass writes `pr.md`, `parent-<n>.md` and `ticket-<KEY>.md`.

Run the second pass only if the caller found no stated need in the first pass. It fetches project or epic context for the saved tickets.

```bash
~/unix-utils/configs/agents-cli/skills/collect-review-intent/scripts/fetch-issue-context.py \
  --intent-dir "$work_dir/intent" --follow-ups-only
```

For each ticket with a Linear project or a Jira epic or parent, this pass writes `project-<name>.md` or `epic-<KEY>.md`, respectively.

The caller must request this pass explicitly. If the caller skips it, the collector fetches no project or epic and the caller reads neither file.

The collector accepts any work directory. Outside `/pr-review`, callers such as `code-review-guide` from `create-pr` use their own directory and read the same files.

For each ticket no tracker recognizes, the collector logs `issue-context: <KEY> not found, no intent file` once on stderr.

A ticket without a project, epic or parent needs no follow-up file. Its absence never counts as a failure.

`--known-prefixes-only` keeps bare keys with known Linear or Jira prefixes. If listing fails, retry discovery once. On another failure, record the gap and use explicit tracker URLs from the same text.

If every tracker queried returns not found for a ticket the PR links directly, the collector adds one `## 🟡 [Recommended] <KEY>` entry to `intent/broken-refs.md`.

These tickets come from the manifest's `tickets` field. Each entry uses the first line of `commentable-lines.txt` as its `Anchor:` and explains in PT-BR that it concerns the whole PR.

Post each entry inline when its anchor exists. Put entries without a commentable line in the review summary. A not-found epic, Linear project, Jira parent or stack-parent ticket gets no entry.

Each failed tracker read gets one retry. A confirmed not-found answer ends that lookup. The step keeps all successful reads, including when the deadline stops unfinished calls.

Either pass exits 4 if a source remains unavailable. Continue with the saved sources.

Exit 3 means a local read or write failed. Exit 2 means invalid arguments, an invalid manifest or a follow-up without a first pass.

The collector records each unavailable source in `intent/failed-sources.json` as `{role, ref, error}`. The roles are `linked ticket`, `stack parent`, and `follow-up`. The second pass appends its entries.

After the requested passes, add any failures from the caller's optional reads to the same array before passing the directory to other skills.
