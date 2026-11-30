---
name: address-pr-comments
description: "Address PR review comments in unresolved threads, or resolved ones it never replied to, end-to-end: fetch (filter by author/file) → semantic cluster → tasklist → Q&A debate → subagent plan → commit-per-cluster → batch push → AI-signed inline replies."
---

# Address PR Comments

## Usage

`/address-pr-comments <PR#> [filters] [--auto] [--in-watch]`

For `--auto`, load `references/auto-judge-entry.md` at skill start; its overrides win.
**`--in-watch`:** `watch-pr` passes it when it runs this skill inside a watch, and nothing else sets it.

- The run starts no watch and asks no question, and the "Watch CI after pushing?" toggle reads no.
  - Why: the two skills call each other, and an explicit flag stops a watch from starting another watch where judgment written into each skill would not.

- Step 9c's merge forward, when the developer asked for one, covers only PRs in the watched set.

The retired flags `--auto-solve` and `--no-ask` stop the run before any work, with an error naming `--auto`, such as `--auto-solve is retired; use --auto`. No file is changed and no reply is posted.

`<PR#>` is required. Filters are freeform; parse semantically. Recognised forms:

| Form | Effect |
|---|---|
| `by alice, bob` | keep only items **owned** by these gh logins (see "ownership" below) |
| `in src/foo, src/bar` | keep only comments whose `path` matches these files/folders |
| (omitted) | every candidate comment (see gate below), all authors, all files |

**Ownership** (what `by` matches) is the author of an inline thread's **first comment** (replies never transfer it), of a top-level comment, or of a review for its summary body. Rationale: `references/by-filter-ownership.md`.

**Self-AI gate (always applied, not a passed filter):** an item is a candidate only if it is unresolved or resolved with no reply of this skill's in it, not already answered, and not pr-review's guide comment. A comment's own `AI!:`/`AI?:`/`AI:` start marks nothing: its finding is unmarked and keeps the comment's text.

A fetch that fails or returns a partial page stops the run with an error naming the PR (`references/fetch-cluster-propose.md` 3a).

The mark forms (`AI!:`, `AI:`, `AI?:`), and what each leads to: `../address-verdicts/references/mark-grammar.md`. The outcome record every address skill writes: `../address-verdicts/references/outcome-record.md`.

A resolved thread still counts because a reviewer, or you, may resolve it before the skill addressed its note, and only the skill's own signed reply proves it was handled. The skill still never resolves or reopens a thread.

Only the developer's mark in the verdict file marks a finding, and untriaged comments never get a reply. Full rule: `references/self-ai-gate.md`.

**CRITICAL - an `[AI!]` mark is a PR-wide rule.** The developer writes it once, on one finding, and it binds every line this PR adds or changes - never just the thread it came from.

Applying a cluster fixes every site with the same problem: step 3's subagent finds them (`references/cluster-and-propose.md#pr-wide-sweep-apply-clusters`), step 7 edits them all. An `AI?` is answered, never swept.

Examples: `/address-pr-comments 169`, `/address-pr-comments 169 by alice, bob in src/auth`.

## Scope

One live PR on the current repo's GitHub remote, self-comments included (labeled `(yours)`). Never resolves threads, requests re-review, dismisses reviews, or touches another PR beyond step 9c's opt-in merge of this PR into its direct child PR; the user closes threads, `--auto` included.

## Execution (Hybrid)

Subagents can't post replies, commit, or push (permission UIs live in main). Main runs every step except two: step 3's read-only fetch and clustering (a background subagent returning only the proposal block) and step 6's plan (a Plan subagent main checks).

If step 3 reports zero candidate comments, stop before step 4.

After the developer's "marks are in" message the run asks nothing (the user may be away); a rule below decides each later fork.

## Run-state file + tasklist state

At skill start, create `<scratchpad>/address-pr-comments_<session_id>_<ts>.json` as this run's working-state file (`<ts>` = `date +%Y%m%d-%H%M%S`).

Persist as produced, never at the end: pre-flight answers, then each cluster's title, action, marks, planned change, Rule and Sites as the debate leaves them (apply), drop reason, reply text, step 6's checked plan, and every commit SHA of the cluster. Step 6's subagent takes every decision from this file alone, so one missing here is missing from the plan.

When the repo-green gate is on, also persist its baseline and final verdict - never log content - per `references/opt-in-gates.md`.

Put machine-checkable state (`action`, `commit_sha`, `status`, `mark`) in each step 4 task's `metadata`; keep narrative rationale in the run-state file.

## Step 0: Pre-flight interview (main - before any other step)

Ask the user (the glossary's "ask me") up to 7 candidate questions (branch switch, dirty tree, baseline, checker cmd, green gate, tails, watch CI) - only those whose condition holds, never freeform chat; past 4, use a second call. Probes, conditions, wording, options, batching: [`references/preflight-interview.md`](references/preflight-interview.md) - load it now.

## Step 1: Validate preconditions (main)

Run 1a-1d in order (1c only when step 0 opted in); on the first failure, abort with the suggested fix. The one recovery is the branch switch the user approved in step 0.

### 1a. Clean working tree

If step 0's branch answer is `stop_here`, abort now with the message in `references/branch-switch.md`, before committing anything.

Otherwise step 0's persisted dirty-tree answer decides (`commit_now`, `proceed_without_committing`, `stop_here`) - mechanics in `references/preflight-interview.md`'s row 1.

### 1b. On the PR's branch

```bash
PR_BRANCH=$(gh pr view <n> --json headRefName -q .headRefName)
```

Then, as its own call, run `git branch --show-current` - its output is `CUR_BRANCH`. The git guard blocks a `$( )` inside a command that holds a guarded subcommand, so never wrap it in a substitution; write the name literally in any later command.

If `PR_BRANCH != CUR_BRANCH`, load [`references/branch-switch.md`](references/branch-switch.md): step 0's persisted branch answer decides whether to switch or abort.

### 1c. Green baseline (lint + test - opt-in)

On a yes to step 0's "Green baseline check?", load [`references/opt-in-gates.md`](references/opt-in-gates.md).

### 1d. Tails toggle

Read step 0's persisted tails answer; default no.

## Step 2: Resolve repo + own login (main)

```bash
OWNER_REPO=$(gh repo view --json owner,name -q '.owner.login + "/" + .name')
ME=$(gh api user -q .login)
```

Both go into the step-3 dispatch prompt - main never fetches comments itself. `ME` powers the `(yours)` label, not a filter.

## Step 3: Fetch, filter, write the verdict file (subagent), pause, then cluster and propose

Dispatch the background fetch agent with `references/fetch-agent-prompt.md`.

Follow `references/mark-round.md` to pause for manual marks, then dispatch the marks pass. Under `--auto` use the judge’s cluster pass.
## Step 4: Create the tasklist (main)

The marks pass returns per-cluster data in `references/cluster-and-propose.md`'s 3g format - main never relays it raw. Right after it returns, before any chat or edit, create the tasklist so the ledger survives compaction.

- One parent `[Task]` per cluster, titled with the cluster's short title.
- Under it, one `[Sub-Step]` per finding the developer marked, with `metadata.mark` = `AI!`, `AI` or `AI?`.

- An unmarked finding gets no sub-step, and step 9 posts it no reply.

- Put the cluster's `comment_ids` (`databaseId`), `thread_ids` (the deduped `Threads` line) and `urls` in the parent's `metadata`: `thread_ids` drives the reply step, `comment_ids`/`urls` feed the commit body and top-level reply prefix.

A parent with no commit of its own (an answer-only cluster) still gets a `[Task]`: it is the one handle the reply and the final report hang on.

This step ends only once every marked finding has its sub-step.

## Step 5: Q&A + debate

For marked findings, follow `references/questions-and-debate.md` before planning.
## Step 6: Plan subagent (dispatched by main)

Dispatch `agent(subAgent=Plan, title=Draft the PR comment address plan, model=sonnet, effort=medium)` in the foreground - sonnet, since it composes reply previews - with this prompt:

```
Read ~/.claude/skills/address-pr-comments/references/plan-draft.md and
follow it for the run-state file <absolute run-state path>.
```

Nobody else reviews the plan, so check it against the run-state file: the same clusters, intents and `apply` Sites, and a reply preview or "no reply - <reason>" on every `AI?` cluster.

Fix a mismatch from that file; if the agent errors or returns no plan, build the plan from it in main - never re-dispatch or ask.

Persist the checked plan to the run-state file, where steps 7, 9 and 10 re-read it after a compaction, then post one chat line - `next: commits, push, replies per the plan in <run-state path>` - and start step 7.

## Step 7: Per-cluster commits

With any apply cluster, follow `references/apply-cluster.md` before the first edit.
### Repo-green gate (opt-in, after all apply clusters are committed, before step 8's push)

Runs only when step 0's "Repo-green gate after changes?" is on - otherwise go straight to step 8. Load [`references/opt-in-gates.md`](references/opt-in-gates.md). On `HALT`, stop here - never push broken commits, and never hand-fix a failure the gate returned.

### Fix verification

Before pushing, verify every cluster that gets a reply per `references/verify-thread-fixes.md`.
## Step 8: Batch push (main)

After all `apply` clusters are committed, run a single `git push origin <CUR_BRANCH>` (the branch name written literally) - no confirmation prompt. The "marks are in" message (or `--auto`) covered the push.

If the push is rejected or fails (remote moved), abort and surface it - the commits and records stand, and step 9 posts no reply. Step 10 names the push outcome, and every reply stays pending (`references/reply-posting-and-pending.md`, "Pending replies"). Never auto-rebase: the user resolves the divergence manually, then only the push is re-attempted, skipping step 7.

## Step 9: Post replies (main)

Before the first reply, load [`references/reply-patterns.md`](references/reply-patterns.md) for the templates and [`references/reply-posting-and-pending.md`](references/reply-posting-and-pending.md) for the loop and API calls - step 6's subagent read never reached main - and reload them if a compaction dropped them.

Replies post after step 8's last push, with no prompt under `--auto` too, and resolve no thread. Each carries a trace naming the outcome kind and the comment it answers, and a finding the developer left unmarked gets none. Posting failures, held replies and the pending replies a later run posts: `references/reply-posting-and-pending.md`, "Traces" and "Pending replies".

### After replies

Read `references/after-replies.md` for an enabled tail, an explicitly requested direct-child merge or a watch after pushing.
## Step 10: Final report (main)

Print:

```
PR <n> address summary
- Applied: <count> clusters → <count> commits → pushed as <range>
- Sites skipped (content no longer matched): <path:line list, or none>
- Answered: <count> clusters → <count> replies
- Dropped:  <count> clusters → <count> replies
- No reply (per plan): <count> clusters
- Unmarked findings, no reply (recorded `SKIPPED (user skipped it)`): <finding list, or none>
- Push outcome: <pushed, rejected or failed, with the reason - replies stay pending when not pushed>
- Replies pending: <finding + target URL, or none>
- Replies undeliverable: <finding + target URL + status, or none>
- Drift commits: <SHA list, or none>
- Fix verification: <n> threads checked -> <n> solved, <n> fixed after review (<SHA list>), <n> fix failed (<thread URL list>)
- Reply failures: <target URL + unposted reply text, or none>
- Open threads remaining for you to resolve: <link to PR's "Files changed">
- Stack merged forward: <step 9c's outcome per pair (pushed SHA, STOPPED, deferred), "all merged", "not stacked", or "not asked">
- Watch: <"started with auto-solve on", "started with auto-solve off", or "not started" with the reason>
```

When step 7's repo-green gate ran, append its verdict (`GREEN` / `GREEN-WITH-EXCEPTIONS` + Scout/Unclassifiable lists / `HALT` + surviving red). When step 9b ran, append its two report paths and top findings.

## Done marker

After every other step, including step 10's report, print this as the last line of your main-session output, alone on its own line:

`<!-- claude-done: address-pr-comments[ scope=<base>..<head>] -->`

- Add `scope=<base>..<head>` when the commit range this run applied is known.

- The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative; regenerate it whenever the flow changes.
