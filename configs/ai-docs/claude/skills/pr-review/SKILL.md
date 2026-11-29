---
name: pr-review
description: "USE for code review on a GitHub PR URL (no URL - use /auto-review on your local branch). Posts a PENDING review you filter and submit."
cap-harness-minutes: 42
cap-harness-minutes-runs: 35
---

# PR Review

Orchestrate a GitHub PR review by running `/quality-gate` locally on the PR's branch, the one review engine, and posting its findings as inline comments in a PENDING review on GitHub; you filter and submit manually.

The engine's `auto-review` leg runs the `code-review-pipeline` pipeline, so its dispatch is the one in "How callers dispatch" in `~/.claude/skills/code-review-pipeline/SKILL.md`.

## Usage

`/pr-review <pr-url>`

Example: `/pr-review https://github.com/owner/repo/pull/1597`

The skill takes no other argument: Wave 1 extracts every Jira and Linear reference from the PR title and body and fetches each one.

The run applies the same rules to every PR, its own author's included, and reads no PR author field.

## Execution

Run the two guards, prepare the clone, then run `/quality-gate --report-only` in this session.

- Run both guards in `~/.claude/skills/code-review-pipeline/references/wave0-github-guards.md` first, before starting quality-gate or the guide: the closed/merged guard, then the prior-review guard.
  - Stop on the closed/merged guard's stop condition, printing its `abort: PR <state>` message, and start nothing else.

  - A prior review is no longer a stop: the prior-review guard's match means this run is a re-review, so print `prior review detected, running a re-review` and go on.
    - Why: a PR gets new commits after its first review, and aborting would leave them unreviewed.

  - Why: without the closed/merged guard a closed PR gets a full review, and the re-review rules below keep a reviewed PR from getting duplicate comments.

- Prepare the PR's clone as the github mode of `~/.claude/skills/code-review-pipeline/references/wave1-context-prep.md` does.
  - That gives the work dir `/tmp/pr-review-<pr number>/` with its `pr.json` and `commentable-lines.txt`, and the clone at `<work dir>/repo` on the PR's head commit.

  - Never check out the PR in the developer's own working tree, which holds their uncommitted work; the git guard also restricts `checkout`.

  - Why: the clone is in `/tmp`, so the review never touches the developer's tree or branch.

- Fetch the intent and judge the business need per [`references/intent-and-context-finding.md`](references/intent-and-context-finding.md), before starting `/quality-gate`.
  - A failed fetch, or a failed `gh` read of the PR or a stack parent's PR, stops the run before any leg, with nothing posted and the failure named.

  - When no source states the business need, that file's one `🟡 [Recommended]` context finding joins the findings to post, and so does each `intent/broken-refs.md` entry.

  - Why: a review with no stated need judges the code against a guess, so the author is asked once instead.

- Run `git -C <work dir>/repo fetch --unshallow origin "+refs/heads/<baseRefName>:refs/remotes/origin/<baseRefName>"`, with `<baseRefName>` from `pr.json`, before starting `/quality-gate`.
  - Why: the shallow clone is single-branch, so a PR against a non-default branch has no base ref, and depth 50 can hide the merge base of an older branch.

- Rate the PR's risk with the `review-risk` skill before starting `/quality-gate` or the guide, over the diff of the head against `origin/<baseRefName>`.
  - Store it with `write` in `<work dir>/repo/risk-tier_pr-<pr number>.md`, with the full head SHA from `pr.json`, and name a failed rating and its error in the local run report.

- Write the local run report to `<work dir>/pr-review-report_pr-<pr number>.md`, in the work dir, never inside its `repo/` clone.
  - Why: the name avoids the `verdict_` prefix, because `/address-verdicts` globs `verdict_quality-gate_*.md` in CWD and would apply personal-tooling fixes inside the teammate's repo.

  - Give each item one bullet: its severity mark, the target as `path:line`, what is wrong, and the fix.

  - Why: both consumers read the one stored rating, so neither rates again.

- Run `/quality-gate --report-only` with the clone as CWD, `--base-ref` set to `origin/<baseRefName>`, `--intent-dir <work dir>/intent`, and `--risk-tier-file <work dir>/repo/risk-tier_pr-<pr number>.md`.
  - Why: the intent fetch already ran, so a second fetch by the engine would double the tracker calls.

  - The clone's code is unreviewed, so on a pr-review run no leg executes it: the verification-evidence leg reads only the PR's CI results, and the auto-review leg skips its repo-wide checks.
    - Why: the PR's author may be anyone, and running their lint config, package scripts or tests would run their code on the reviewer's machine with the reviewer's credentials in reach.

  - Before starting it, run `git -C /tmp/pr-review-<pr number>/repo checkout -b pr-<pr number> FETCH_HEAD`, written with the literal path.
    - Why: the clone's detached HEAD has no branch name, so the verdict would be named with an empty branch.

  - The verdict file lands in the clone, `<work dir>/repo/verdict_quality-gate_pr-<pr number>_<ts>.md`; print its path.

  - Why: quality-gate writes its verdict to CWD, and the clone is the CWD that keeps the developer's tree clean.

- On a re-review, `/quality-gate` reviews only the diff since the previous stamp, per its `references/re-review.md`.
  - Before running `/quality-gate`, copy the newest `verdict_quality-gate_*.md` from `/tmp/pr-review-<pr number>.prev-*/repo/` into the new clone, so its stamp is found there. The PR description is never written by this skill.
    - Why: the clone step moves the old work dir to a `.prev-<ts>` name before cloning, so the previous verdict is not in the new clone.

  - Every inline comment names the new head as the reviewed commit.
    - Why: the guide starts before the verdict exists and reads the stamp from the PR description, which this skill never writes, so it cannot name the head.

  - When `/quality-gate` prints that the head is already reviewed, post no comment and no second guide, and stop after printing that line.

- `--report-only` means that run applies nothing: no fix commits, no `test-sdd` writes, no evidence file and no interview.
  - Why: the findings are for the PR's author to judge, and a review run that edits the branch changes what it reviews.

- Post that verdict's findings as inline comments in one PENDING review, following every step of `~/.claude/skills/code-review-pipeline/references/wave5-emit-github.md`.
  - Post the context finding and each broken-ref entry from the intent step too, when it produced them.

  - Write the verdict's findings to `<work dir>/wave4-findings.json` as the JSON array that file's step 2 checks, so `check-finding-bodies.py` runs and any flagged body is rewritten before posting.

  - Keep the comment bodies in Portuguese (Brazil), the language the review's readers use.

  - Add the line `Reviewed commit: <sha>` right before the signature footer, so the footer stays last.
    - The sha is the PR's head commit from `pr.json` that the verdict's own `Reviewed commit:` line names.

    - Why: a comment read after a later push must show which commit it judged.

  - Keep that file's contract: the signature footer on every inline comment, one batch POST with a single 422 retry, and never submitting the review.

  - Leave the top-level `body` empty, except that an empty `commentable-lines.txt` puts the context and broken-ref findings there.

  - Why: the verdict is the one record of what the run found, so the comments and the verdict never disagree.

- Route each Scout, Side and Harness finding the engine reports by where its fix lands, then post the ones that stay on GitHub.
  - No leg reports a Side yet, so the Side rule below waits for one.

  - A Scout, a Side, or a Harness about the PR's own repo posts as a finding in the pending review, and the run commits nothing to the PR's branch.

  - Its tag takes `[Pre-Existing]` after the severity when the defect is already on the default branch.
    - A defect that the PR's diff or a stack parent's diff introduced stays a plain finding, and its body names the parent PR as the place to fix it.

  - A finding on a line the diff does not touch posts on the first commentable line, and its body names the real location.

  - A Harness stays out of GitHub and goes to the local run report when its fix lands in the developer's personal tooling.
    - The same holds when the fix lands in a repo that is neither the PR's nor `~/.claude/`, or its location is unknown.

    - When the report cannot be written, print every such item to the terminal and exit non-zero.

    - A Harness naming both the PR's repo and personal tooling posts the PR's-repo half only.

  - Why: the PR's author can act on their own repo, while personal-tooling notes are the reviewer's to fix and would only confuse a teammate.

- When the PR body has no verification-evidence section, or only its heading, add one finding asking the author for verification evidence, whatever the tier.
  - A Low-tier PR with no such section still gets a read list of 0 files.

- Take a per-PR lock before the first GitHub write, by creating the directory `/tmp/pr-review-lock-<owner>-<repo>-<pr number>.d` with `mkdir`, and remove it after the last write.
  - A held lock makes the run wait; treat a lock whose directory is over 30 minutes old as stale and remove it.

  - Why: `mkdir` is atomic on macOS and Linux alike, and without it two runs on one PR interleave their writes.

- Inside the lock, fetch the PR's existing review comments and skip each finding whose comment is already there.
  - Why: a concurrent run or a rerun would otherwise post the same comment twice.

- When a prior review of this pipeline is still PENDING, add this run's comments to that pending review instead of creating a second one, and never delete it.
  - Why: GitHub keeps one pending review per author, so a second create fails and drops this batch, while a delete would drop the first one.

- Record in the verdict, per finding, whether its comment was posted.
  - A finding the previous verdict records as posted is never posted again, even when the developer deleted its comment.

  - A finding recorded as not posted is posted by this run when its line is in `commentable-lines.txt`, and otherwise stays in the verdict.

  - Why: a deleted comment is the developer's decision, while an unposted finding was never theirs to judge.

- When a GitHub write fails (403, network drop, unauthenticated `gh`), still write the verdict, and add one Important finding naming each failed write.
  - The run then exits non-zero, and the verdict records per finding whether its inline comment was posted.

  - Why: the verdict file is the review's only complete record, so a failed post must neither lose it nor pass silently.

After the posts, the review is PENDING on GitHub. Open `<pr-url>/files` to filter, edit, delete, or submit. Print the review URL, per-severity counts, and skipped files.

## Review guide

Check the stamp first, per `~/.claude/skills/quality-gate/references/re-review.md` section 2. When the head is already reviewed, start no `/quality-gate`, and start the guide only when no PR comment holds `Guia de review</strong> · commit <code><short SHA>`.

Otherwise start `/code-review-guide <pr-url> --intent-dir <work dir>/intent --risk-tier-file <work dir>/repo/risk-tier_pr-<pr number>.md` in this session, with no `--metrics`, in the same turn that starts `/quality-gate`, so the two run in parallel.

It posts its own collapsed PT-BR guide as a new PR comment, one snapshot per head commit, and prints that comment's URL.

- Skip it when the closed/merged guard in "Execution" stopped the run, or a re-review found the head reviewed and its guide posted.
  - A repeat would only add a second snapshot of the same commit.

- Run it here, never inside the engine's legs: the skill dispatches its own writer and verifier subagents and needs this session's clone of the PR's repo.

- No `--metrics`: the engine's `metrics` leg already measured, and the guide starts before the verdict exists, so it reads no verdict file from this run.
  - Why: the verdict lands in the clone, not this session's CWD, where the guide would otherwise pick up an older verdict left in the developer's tree.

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
