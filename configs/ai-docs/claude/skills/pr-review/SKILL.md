---
name: pr-review
description: "USE for code review on a GitHub PR URL (no URL - use /auto-review on your local branch). Posts a PENDING review you filter and submit."
---

# PR Review

Orchestrate a GitHub PR review by running `/quality-gate` locally on the PR's branch, the one review engine, and posting its findings as inline comments in a PENDING review on GitHub; you filter and submit manually.

The engine's `auto-review` leg runs the `code-review-pipeline` pipeline, so its dispatch is the one in "How callers dispatch" in `~/.claude/skills/code-review-pipeline/SKILL.md`.

## Usage

`/pr-review <pr-url> [--issue <url-or-key>]`

Examples:
- `/pr-review https://github.com/owner/repo/pull/1597`
- `/pr-review https://github.com/owner/repo/pull/1597 --issue https://linear.app/acme/issue/ABC-123` - when the PR title and body carry no issue link; a Jira URL or a bare key such as `PROJ-123` works too.

Without `--issue`, Wave 1 extracts every Jira and Linear reference from the PR title and body and fetches each one, so a PR that already links its issue needs no flag.

## Execution

Check out the PR's branch, then run `/quality-gate --report-only` in this session, with the PR's `--issue` ref when given.

- `--report-only` means that run applies nothing: no fix commits, no `test-sdd` writes, no evidence file and no interview.
  - Why: the findings are for the PR's author to judge, and a review run that edits the branch changes what it reviews.

- The run writes its verdict file to CWD, exactly as when `/quality-gate` runs on its own.

- Post that verdict's findings, and only those, as inline comments in one PENDING review, in the batch shape of `~/.claude/skills/code-review-pipeline/references/wave5-emit-github.md`.
  - Why: the verdict is the one record of what the run found, so the comments and the verdict never disagree.

- Take a per-PR lock before the first GitHub write, by creating the directory `/tmp/pr-review-lock-<owner>-<repo>-<pr number>.d` with `mkdir`, and remove it after the last write.
  - A held lock makes the run wait; treat a lock whose directory is over 30 minutes old as stale and remove it.

  - Why: `mkdir` is atomic on macOS and Linux alike, and without it two runs on one PR interleave their writes.

- Inside the lock, fetch the PR's existing review comments and skip each finding whose comment is already there.
  - Why: a second concurrent run, or a rerun after a dropped network, would otherwise post the same comment twice.

- When a GitHub write fails (403, network drop, unauthenticated `gh`), still write the verdict, and add one Important finding naming each failed write.
  - The run then exits non-zero, and the verdict records per finding whether its inline comment was posted.

  - Why: the verdict file is the review's only complete record, so a failed post must neither lose it nor pass silently.

After the posts, the review is PENDING on GitHub. Open `<pr-url>/files` to filter, edit, delete, or submit. Print the review URL, per-severity counts, and skipped files.

## Review guide

Start `/code-review-guide <pr-url>` in this session, with no `--metrics`, in the same turn that starts `/quality-gate`, so the two run in parallel.

It posts its own collapsed PT-BR guide as a new PR comment, one snapshot per head commit, and prints that comment's URL.

- Skip it when the PR is closed, merged or already reviewed.
  - A repeat would only add a second snapshot of the same commit.

- Run it here, never inside the engine's legs: the skill dispatches its own writer and verifier subagents and needs this session's clone of the PR's repo.

- No `--metrics`: the guide picks up the fresh `verdict_quality-gate_*.md` in CWD on its own, and the engine's `metrics` leg already measured.

Print the guide comment's URL after the review URL.

## Done marker

After every other step, including the review guide, print this as the last line of your main-session output, alone on its own line:

`<!-- claude-done: pr-review[ scope=<base>..<head>] review=<id> -->`

- `<id>` is the pending review's id, so the capture recognises the review even when the developer deletes every finding.

- Add `scope=<base>..<head>` when the reviewed commit range is known.

- The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

- This marker ends the run for minutes and money, even though the catch cut-off is the later moment the developer submits the review on GitHub.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
