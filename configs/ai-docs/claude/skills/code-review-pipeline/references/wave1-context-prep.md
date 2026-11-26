# Wave 1 - Context Prep

Purpose: assemble everything Wave 2 will need on disk, so it runs from pre-built context (no network calls).

**Work dir**:
- github: `/tmp/pr-review-<n>/`; if it already exists, move it aside to `/tmp/pr-review-<n>.prev-<timestamp>`, then `mkdir -p`.
  - `rm -rf` is blocked by the rm-guard hook, and the moved-aside dir keeps a prior run's artifacts readable.

- local: `$(mktemp -d /tmp/auto-review.XXXXXX)` for scratch; the review lands in a `./verdict_auto-review_<branch>_<timestamp>` file in CWD.
  - `out_base` is set below; always `.md`, per the html-artifacts Gate 1 note in `auto-review/SKILL.md`.
  - The branch segment lets several PRs run in series, each on its own branch, keeping distinguishable verdict files.

**Wave 2 reads the context listed in `references/common-preamble.md#Context you have`** - ensure Wave 1 produces all of it on disk. Commit messages are fetched in both modes; only `{pr_context}` differs:

- github: PR title + body + optional issue-tracker snippet (Jira or Linear, extracted from the title and body).
- local: the resolved spec and plan (if present).

## github mode

Always clone into the work dir in `/tmp` - never touches the user's CWD.

```bash
pr_number=...
repo="owner/name"
work_dir="/tmp/pr-review-${pr_number}"
[ -d "$work_dir" ] && mv "$work_dir" "$work_dir.prev-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$work_dir"

# gh pr diff has no context-width flag, so github mode gets 3-line hunks (vs
# local's -U20); Wave 2 reads the on-disk clone below for deeper context.
gh pr diff "$pr_number" --repo "$repo" > "$work_dir/pr.diff"
gh pr diff  "$pr_number" --repo "$repo" --name-only > "$work_dir/changed-files.txt"
gh pr view  "$pr_number" --repo "$repo" --json title,body,headRefOid,baseRefName,headRefName > "$work_dir/pr.json"

# Commit messages (all commits on the PR branch)
gh api "repos/$repo/pulls/$pr_number/commits" --jq '.[].commit.message' \
  > "$work_dir/commit-messages.txt"

bash ~/.claude/skills/code-review-pipeline/scripts/extract-commentable-lines.sh \
  "$work_dir/pr.diff" > "$work_dir/commentable-lines.txt"

bash ~/.claude/skills/code-review-pipeline/scripts/extract-skipped-files.sh \
  "$work_dir/pr.diff" "$work_dir"

# Intent context: one shared step saves every intent source as a .md file
# under "$work_dir/intent/". The caller writes "$work_dir/intent-manifest.json"
# with pr {title, body, branch}, tickets [[tracker, KEY]] (from
# `jq -r '.title, .body' "$work_dir/pr.json" | extract-issue-refs.py
# --known-prefixes-only`, never the PR text pasted into a shell command)
# and parents [{title, body, tickets}] for each stack
# parent. A harness failure stops the run: no `|| true`. Exit 4 is not one,
# see below.
~/.claude/skills/code-review-pipeline/scripts/fetch-issue-context.py \
  --intent-dir "$work_dir/intent" --manifest "$work_dir/intent-manifest.json" \
  --commentable-lines "$work_dir/commentable-lines.txt"
```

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

```bash
# Clone the PR head
gh repo clone "$repo" "$work_dir/repo" -- --depth=50 --filter=blob:none
git -C "$work_dir/repo" fetch origin "pull/$pr_number/head" --depth=50
# The guard blocks `$` beside checkout: write the work dir's literal path here.
git -C /tmp/pr-review-<pr_number>/repo checkout FETCH_HEAD
```

Teardown: work dir stays in `/tmp` for macOS's periodic cleanup. On failure, print the path.

## local mode

Repo root for Wave 2 is the user's CWD; the work dir is scratch for diff/context files.

`base_ref` is supplied by the caller - `auto-review`'s resolved `<BASE_REF>`, or `/implement`'s `BATCH_BASE_SHA` - and may be a branch name, a commit SHA, or `HEAD~N`.

`base_ref` resolution: a branch on origin diffs against the freshly fetched remote copy, so a stale local branch never silently narrows the diff. Anything else must already resolve locally (SHA, `HEAD~N`, tag).

See the script's own `if`/`else` for the exact fallback and its failure message.

```bash
work_dir=$(mktemp -d /tmp/auto-review.XXXXXX)
# Run `git branch --show-current` as its own call first, then write its
# output with each "/" replaced by "-" in place of <branch-slug> below.
out_base="./verdict_auto-review_<branch-slug>_$(date +%Y-%m-%d_%H:%M)"

bash ~/.claude/skills/code-review-pipeline/scripts/prep-local-context.sh \
  "$base_ref" "$work_dir"
```

### Repo-wide static checks + tests + coverage (local mode)

After the diff files are on disk, gather repo-wide signal (lint, typecheck, dead-code, circular, all test tiers, coverage) into `$work_dir/` for Wave 2 to read alongside the diff.

Full discovery + outputs table + consumption rules live in [`wave1-repo-wide-checks.md`](wave1-repo-wide-checks.md). Load on demand. Local mode only today.

## Tiny-PR and large-PR flags

Both modes size the diff once it is on disk. Local mode's `prep-local-context.sh` already did this and wrote the results to `$work_dir/tiny-pr.txt` and `$work_dir/large-pr.txt` (see above).

Github mode still computes both inline, since it has no equivalent script:

```bash
added_lines=$(grep -c '^+[^+]' "$work_dir/pr.diff" || true)
tiny_pr=false; [ "$added_lines" -lt 100 ] && tiny_pr=true
echo "$tiny_pr" > "$work_dir/tiny-pr.txt"

diff_bytes=$(wc -c < "$work_dir/pr.diff" | tr -d ' ')
large_pr=false; [ "$diff_bytes" -gt 60000 ] && large_pr=true
echo "$large_pr" > "$work_dir/large-pr.txt"
```

If `added_lines < 100`, `tiny_pr=true`: Wave 3 is skipped entirely (see Wave 3 below).

At this scale the whole diff fits comfortably in context, and the per-finding validator adds more cost than it saves.

Otherwise leave `tiny_pr=false` and run the full pipeline.

**Persist it to `$work_dir/tiny-pr.txt`** so Wave 2 can recover the flag from disk instead of trusting working memory after a mid-pipeline compaction.

Without it, a resumed tiny PR reruns Wave 3's full validator pass, which the flag exists to skip.

If `diff_bytes > 60000`, `large_pr=true`: Wave 2 fans its eight lenses out to one subagent each instead of reviewing inline (see Wave 2).

The byte count is what Wave 2 reads, and 60 KB (~15k tokens) is the most the inline pass can hold beside its measured ~100k-token post-compaction base plus ~25k of rubric and standards text, leaving ~30k for reasoning.

Local diffs carry `-U20` context while github's carry `-U3`, so the same byte gate fans out on a smaller local change on purpose - the context lines get read too.

**Persist it to `$work_dir/large-pr.txt`** for the same reason as `tiny-pr.txt`: a resumed run must take the Wave 2 path it started on, or an inline retry reproduces the compaction loop the flag exists to prevent.
