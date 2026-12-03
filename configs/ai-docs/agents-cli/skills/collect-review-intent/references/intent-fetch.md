# Intent fetch - outputs and exit codes

The collector returns the source files, broken references and read failures from each pass.

## First pass and conditional follow-ups

Run the first pass in a fresh intent directory so files left by another run cannot appear as successful reads. It writes `pr.md`, `parent-<n>.md` and `ticket-<KEY>.md`.

The second pass, run only when the caller's need judgment over the first pass found no stated need, fetches those for the tickets the first pass saved.

```bash
~/unix-utils/configs/ai-docs/agents-cli/skills/collect-review-intent/scripts/fetch-issue-context.py \
  --intent-dir "$work_dir/intent" --follow-ups-only
```

It writes `project-<name>.md` (Linear project) and `epic-<KEY>.md` (Jira epic or parent) for each ticket that has one. A caller that skips it reads no project or epic file, and the step never fetches one on its own.

It takes any work dir, so a skill run outside `/pr-review` (such as `code-review-guide` from `create-pr`) runs the same step into its own work dir and reads the same files.

The step logs one `issue-context: <KEY> not found, no intent file` line on stderr per ticket no tracker knows. A ticket with no project, epic or parent writes no file and is never a failure.

`--known-prefixes-only` keeps bare keys with known Linear or Jira prefixes. If a listing fails, retry discovery once. If it fails again, record the gap and use explicit tracker URLs from the same text.

A ref the PR itself links (a manifest `tickets` entry) that every tracker asked answers not found is written to `intent/broken-refs.md`, one `## 🟡 [Recommended] <KEY>` entry per ref, with its `Anchor:` line (the first line of `commentable-lines.txt`) and a PT-BR body that says it concerns the PR as a whole.

Post each entry inline when its anchor exists. Put entries without a commentable line in the review summary. A not-found epic, Linear project, Jira parent or stack-parent ticket gets no entry.

Each failed tracker read gets one retry. A confirmed not-found answer ends that lookup. The step keeps all successful reads, including when the deadline stops unfinished calls.

Either pass exits 4 when a source in that pass remains unavailable. The caller continues with the saved sources. Exit 3 reports a local failure reading or writing the step's data. Exit 2 reports invalid arguments or manifest, or a follow-up with no first pass.

The step records each unavailable source in `intent/failed-sources.json` as `{role, ref, error}`. Its roles are `linked ticket`, `stack parent`, and `follow-up`. The second pass appends its entries. After the fetch passes, merge any failures of caller-owned optional reads into the same array before passing the directory to other skills.
