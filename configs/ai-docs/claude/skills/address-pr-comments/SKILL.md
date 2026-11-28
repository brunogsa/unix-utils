---
name: address-pr-comments
description: "Address PR review comments in unresolved threads, or resolved ones it never replied to, end-to-end: fetch (filter by author/file) → semantic cluster → tasklist → Q&A debate → subagent plan → commit-per-cluster → batch push → AI-signed inline replies."
---

# Address PR Comments

## Usage

`/address-pr-comments <PR#> [filters] [--auto] [--in-watch]`

**`--auto`:** a judge reads the PR branch's code and rules each thread you did not reply to last (`AI!` act, `none` reply with evidence, `AI?` ask you). It covers unresolved threads, and resolved threads with no reply of this skill's in them.

The run addresses its rulings with no approval and aborts when your checkout is not the PR's head commit. Load [`references/auto-solve-judge.md`](references/auto-solve-judge.md) at skill start; its overrides win.

Under `--auto`, a comment a review run raised wrong gets an `INVALID` record:

- When the judge rules it `none` with an `Incorreto` case, main writes `INVALID (<why>)` to the run-state file, with the judge's `evidence` directly below it.
  - Use an Edit or Write call, so the line lands in the run's transcript.

- Without `--auto` no `INVALID` is written: the developer decides, and a declined comment is never invalid.

- A comment a human wrote is never marked `INVALID`, written or counted.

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

Dispatch `agent(subAgent=general-purpose, title=Fetch PR review comments and write the verdict file, model=sonnet, effort=high)` in the background with this prompt, filling in `<n>`, `OWNER_REPO`, `ME`, and the parsed filters:

```
Read ~/.claude/skills/address-pr-comments/references/fetch-cluster-propose.md
and execute its 3a-3e and 3h yourself for PR <n> in <OWNER_REPO>, reusing the
PR's earlier verdict file as 3h says. Ignore SKILL.md's other steps - they
run in the caller's session.

ME="<ME>". Filters: by=<logins or "none">, in=<paths or "none">.

Mark each comment's is_self = (author == ME). If nothing survives the
filters, report zero matches and stop - don't write a file.

Return ONLY the verdict file's path and its finding counts (new, reused).
```

Persist the path to the run-state file. On 1+ candidates, launch `/improve-from-user PR <OWNER_REPO>#<n>` per `~/.claude/skills/improve-from-user/references/lateral-learn.md`, in step 4's message.

### Pause for marks (main, without `--auto`)

Post one chat message naming the verdict file and its finding count, then stop: no cluster, commit, push or reply yet.

- The developer writes marks in that file (`../address-verdicts/references/mark-grammar.md`) and says the marks are in; that message approves every commit, push and reply, with no further prompt.
  - Why: the developer decides which findings act, and only after marking them.

- A session that dies during the pause loses nothing: a re-run finds the same file (`references/fetch-cluster-propose.md` 3h), keeps its marks and pauses again.

- Under `--auto` there is no pause: the judge marks the findings.

### Marks pass

Once the marks are in, dispatch the same agent in the background:

```
Read ~/.claude/skills/address-pr-comments/references/fetch-cluster-propose.md
and cluster-and-propose.md in the same folder, and execute 3a-3g, skipping 3h,
for PR <n> in <OWNER_REPO> with the same
ME and filters, reading the developer's marks from the verdict file <path>
and nothing else for marks.

Return ONLY the proposal block - never the raw fetched JSON.
```

Under `--auto` the cluster pass in `references/auto-solve-judge.md` runs 3f-3g in place of this dispatch.

## Step 4: Create the tasklist (main)

The marks pass returns per-cluster data in `references/cluster-and-propose.md`'s 3g format - main never relays it raw. Right after it returns, before any chat or edit, create the tasklist so the ledger survives compaction.

- One parent `[Task]` per cluster, titled with the cluster's short title.
- Under it, one `[Sub-Step]` per finding the developer marked, with `metadata.mark` = `AI!`, `AI` or `AI?`.

- An unmarked finding gets no sub-step, and step 9 posts it no reply.

- Put the cluster's `comment_ids` (`databaseId`), `thread_ids` (the deduped `Threads` line) and `urls` in the parent's `metadata`: `thread_ids` drives the reply step, `comment_ids`/`urls` feed the commit body and top-level reply prefix.

A parent with no commit of its own (an answer-only cluster) still gets a `[Task]`: it is the one handle the reply and the final report hang on.

This step ends only once every marked finding has its sub-step.

## Step 5: Q&A + debate (main, in chat)

Send one message (the order `address-ai-comments` step 4 uses) that answers **every** finding the developer marked `AI?` in the verdict file first, composing each answer from the finding and the code at its `path:line` and writing it into the verdict file (`../address-verdicts/references/mark-grammar.md`), then challenges each one marked `AI!` that you disagree with, naming the evidence.

Tie each item to its `path:line`. List the proposal's `Dropped as already answered` items; one the user names by number or URL is a candidate again.

It also lists every `apply` cluster's Rule and Sites, contested or not, and asks for no approval: the "marks are in" message (or the judge under `--auto`) already approved every commit, the push and every reply.

The user wants to be challenged: a command that looks wrong, over-reaching, or already handled gets named out loud, never quietly queued.

Debate rules:

- Mark a question's sub-step done only when the user says it is clear, since an unread answer gets misstated in the reply.

- A bare "ok" while several items are open gets a clarifying question naming the open items - never a guess at which one it closes.

- A conclusion the user names ("change X", "tell the reviewer Y", "drop it") becomes a planned command or reply right away, persisted to the run-state file, with no GitHub round-trip.

- That conclusion gets its own `[Sub-Step]` under the cluster's `[Task]`.

- Wait for a user reply only when this message answered an `AI?` finding or challenged an `AI!` one; with nothing to say, go straight to step 6.

- Leave once a reply, handled, leaves no question or challenge open and changes no decision. A challenge the developer answers can change a decision, but no extra approval round exists.

The "marks are in" message is the single gate for the irreversible writes: `settings.json` runs bypassPermissions, so no commit, push or reply fires a prompt.

## Step 6: Plan subagent (dispatched by main)

Dispatch `agent(subAgent=Plan, title=Draft the PR comment address plan, model=sonnet, effort=medium)` in the foreground - sonnet, since it composes reply previews - with this prompt:

```
Read ~/.claude/skills/address-pr-comments/references/plan-draft.md and
follow it for the run-state file <absolute run-state path>.
```

Nobody else reviews the plan, so check it against the run-state file: the same clusters, intents and `apply` Sites, and a reply preview or "no reply - <reason>" on every `AI?` cluster.

Fix a mismatch from that file; if the agent errors or returns no plan, build the plan from it in main - never re-dispatch or ask.

Persist the checked plan to the run-state file, where steps 7, 9 and 10 re-read it after a compaction, then post one chat line - `next: commits, push, replies per the plan in <run-state path>` - and start step 7.

## Step 7: Per-cluster commits (main, applied clusters only)

If step 1d's toggle is on, capture `BATCH_BASE_SHA=$(git rev-parse HEAD)` before the first commit below - step 9b's tails review this range. If step 0's "Repo-green gate after changes?" is on, capture the repo-green baseline now, before the first cluster edit - see [`references/opt-in-gates.md`](references/opt-in-gates.md).

For each `apply` cluster, **in the plan's order**:

1. Edit every entry of the cluster's `sites`, not only the commented lines. Locate each by its content, not its line number - earlier cluster commits shift lines.

   A site whose content no longer matches is skipped and listed in step 10.

2. Stage **only** files relevant to this cluster - see `commit-standards` for the `git add` rules.

3. Commit using `commit-standards` (via a skill load, the glossary's "load a skill"), titling it `<type>(<scope>): <cluster title>`.

   Its body lists the cluster's comment URLs under an `Addresses:` block and its edited sites under a `Sites:` block.

   Leave a blank line between the `Addresses:` label and its first URL - commitlint reads a URL's `#discussion_r…` fragment as an issue reference that starts the footer, and warns `footer-leading-blank` when no blank line precedes it.

4. Capture the commit SHA into the cluster's tasklist metadata and the run-state file as a list, since the fix verification below can add commits, and step 9's reply links every one.

   Mark the cluster's command sub-steps done.

If a cluster's edits touch files outside its scope (drift), always split them into a separate `[Drift]` commit per the `task-breakdown` skill and list it in step 10's report. The user is away, and a separate commit stays revertable.

### Repo-green gate (opt-in, after all apply clusters are committed, before step 8's push)

Runs only when step 0's "Repo-green gate after changes?" is on - otherwise go straight to step 8. Load [`references/opt-in-gates.md`](references/opt-in-gates.md). On `HALT`, stop here - never push broken commits, and never hand-fix a failure the gate returned.

### Fix verification (every run, after the commits and the gate, before step 8's push)

Why: fixes were posted that did not solve their thread, and the session that wrote a fix reads it as done, so fresh eyes check it before anything is irreversible.

It runs once, with and without `--auto`. It never loops: no second verification after the fixes, and a failed fix is reported, never retried within the run. A failed fix writes no outcome record and the next run retries it (`../address-verdicts/references/outcome-reopening-and-failures.md`, Runs that produce no outcome).

1. Dispatch one `agent(subAgent=general-purpose, title=Verify fix for <thread URL>, model=opus)` per cluster that gets a reply, in the background, all in one message.

   That means an `apply` cluster, an answer-only `AI?` cluster, and under `--auto` each judge `none` / `AI?` reply.

   `general-purpose` carries the `model=opus` override because `agents/code-reviewer.md` lists no `allowedModelOverrides` entry for `opus`; use `code-reviewer` with `model=opus` if that list ever does.

   Each reviewer gets only the thread's comment text and URL, the cluster's Rule and Sites, its commit SHA(s) (it reads `git show <sha>` and the code at HEAD) and the planned reply text - never the run's reasoning, so it is not anchored on it.

   Its one question per thread: does this commit really solve what the thread asks, and does this reply really answer it? It returns `solved` or `not solved`, with the gap and `path:line` evidence.

2. For each `not solved`, main fixes it once:

   - Code gap: dispatch the agent step 7's fix used (`tdd-coder` for behavior, `refactor` for structure, `direct-coder` for prose/config) for a follow-up commit.

   - Never amend or rebase. Add the new SHA to the cluster's commit list in the tasklist metadata and the run-state file.

   - Reply gap only: rewrite the reply text in the run-state file.

3. A thread whose fix failed still gets its reply, saying what remains open.

## Step 8: Batch push (main)

After all `apply` clusters are committed, run a single `git push origin <CUR_BRANCH>` (the branch name written literally) - no confirmation prompt. The "marks are in" message (or `--auto`) covered the push.

If the push is rejected or fails (remote moved), abort and surface it - the commits and records stand, and step 9 posts no reply. Step 10 names the push outcome, and every reply stays pending (`references/reply-posting-and-pending.md`, "Pending replies"). Never auto-rebase: the user resolves the divergence manually, then only the push is re-attempted, skipping step 7.

## Step 9: Post replies (main)

Before the first reply, load [`references/reply-patterns.md`](references/reply-patterns.md) for the templates and [`references/reply-posting-and-pending.md`](references/reply-posting-and-pending.md) for the loop and API calls - step 6's subagent read never reached main - and reload them if a compaction dropped them.

Replies post after step 8's last push, with no prompt under `--auto` too, and resolve no thread. Each carries a trace naming the outcome kind and the comment it answers, and a finding the developer left unmarked gets none. Posting failures, held replies and the pending replies a later run posts: `references/reply-posting-and-pending.md`, "Traces" and "Pending replies".

### 9b. Optional refactor + auto-review tails (main, when step 1d's toggle is on)

When the toggle is off, skip to step 9c. Otherwise load [`references/opt-in-gates.md`](references/opt-in-gates.md).

### 9c. Merge forward into the direct child, only when asked (main)

Skip this step unless the developer asked for a merge forward in the invocation or the conversation. Never ask it, and `--auto` never turns it on. Why: in a stack the next PR to merge is the lowest one, so syncing children costs a re-validation each (about 6 minutes on the integrator repo) for PRs not yet next.

When asked, run `check-stack-merged-forward.py <n> --json`. When it exits 1, load [`references/stack-merge-forward.md`](references/stack-merge-forward.md) and merge this PR's branch into its direct child PR only, never further down the stack, per that reference's "How far to walk" section.

### 9d. Watch CI after the last push (main)

Step 0 also asks one toggle in its call, "Watch CI after pushing?", default yes.

- Under `--auto` with no flag answering it, take the default yes and ask nothing.
- Under `--in-watch`, the toggle is no, so no watch starts.

On yes, and only after the last push, start `watch-pr` on this PR. That is step 9c's merge-forward push when the developer asked for one, else step 8's push. A run that pushed nothing starts no watch.

- Pass `watch-pr` the auto-solve mode this run used.
  - A run with `--auto` starts a watch with auto-solve on.

  - A run without it starts a watch with auto-solve off, which addresses no review thread.

  - Why: the developer who chose to review every reply by hand never gets a watch that posts replies unasked.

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
