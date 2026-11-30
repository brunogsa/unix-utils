# Auto-solve: a judge marks the threads, the run addresses them

Main loads this file at skill start only under `--auto`, and reloads it after a compaction. The step-3 subagent and the judge read only their prompt's section.

The flag is the user's approval: no step asks anything. The run never resolves a thread; the user does, after reviewing the replies and commits.

## Step overrides (main)

These win over the matching steps of `SKILL.md`:

- Step 0: ask nothing, and persist these answers.
  - Abort off the PR branch or on a dirty tree.
  - Abort when the local HEAD is not the PR's head commit.
  - No baseline, no repo-green gate, no tails.

- Step 0's head check runs `git fetch origin <branch>`, `git rev-parse HEAD` and `gh pr view <n> --json headRefOid -q .headRefOid`.

  - Run each as its own call with literal values, since the git guard blocks a `$( )` around a guarded subcommand (`SKILL.md` 1b).

  - On a mismatch, abort with no pull and no reset, name both SHAs, and tell the user to pull or push.

  - Why: the judge reads the checkout, so a stale or unpushed one makes it rule on code the reviewer never saw.

- Step 3: run the four passes of the next section.

- Step 5: no debate.
  - Each judge `AI?` posts its `text` as a question to the PR author, in the thread (see "Replies and report").
  - Each user-marked `AI?` posts its answer from the verdict file as its reply.
  - Each `AI!` is applied with its Planned change, Rule and Sites as proposed.
  - Each `Dropped as already answered` item stays dropped.

- Step 6: no Plan subagent; persist the proposal's cluster order and reply texts to the run-state file as the plan.

- Steps 7-10 run as written, fix verification included (it also covers each `none` and `AI?` reply); a rejected push aborts, with no rebase.
  - Steps 9 and 10 also follow "Replies and report".

- Zero clusters but a `none` or `AI?` ruling: skip steps 4-8, then run step 9's `none` and `AI?` replies, step 9c and step 10.
  - Step 9c runs even with zero clusters, and it reports `not stacked` when the PR has no children.
  - Zero clusters and neither ruling: stop before step 4.

## Step 3 under the flag

Create the run dir with `mktemp -d /tmp/address-pr-comments.XXXXXX` and persist its path, `<run>`, to the run-state file. A code-reviewer may write only under `/tmp`, so the judge's file lives there.

1. **Fetch pass.** Dispatch step 3's subagent in the foreground, appending this to its prompt:

   ```
   Auto-solve fetch pass, run dir <run>: run fetch-cluster-propose.md 3a-3e,
   then auto-solve-judge.md "Fetch pass". Return only its counts line.
   ```

   Then run `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-auto-solve-fetch-candidates.py --threads <run>/gql.json --candidates <run>/candidates.json --me <ME>`, plus the parsed `--by`/`--in` filters, and handle a non-zero exit as pass 3 does.

2. **Judge.** Skip to pass 4 when `<run>/candidates.json` is `[]`. Otherwise dispatch `agent(subAgent=code-reviewer, title=Rule each open or unreplied PR review thread)` in the foreground, with no `model=` (it is pinned):

   ```
   Read ~/.claude/skills/address-pr-comments/references/auto-solve-judge.md
   and follow its "Judge brief" for run dir <run>.
   ```

3. **Coverage check.** Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-auto-solve-judge-coverage.py --candidates <run>/candidates.json --rulings <run>/judge-rulings.json`.
   - On a non-zero exit, re-dispatch the checked pass once with the checker's output in its prompt, then re-run the check.
   - A second non-zero exit stops the run and prints that output; nothing is committed or posted yet.

4. **Cluster pass.** Dispatch step 3's subagent again in the foreground; step 4 reads its proposal block:

   ```
   Auto-solve cluster pass, run dir <run>: follow auto-solve-judge.md
   "Cluster pass", then cluster-and-propose.md 3f-3g.
   ```

## Fetch pass (step-3 subagent)

3a also saves its raw `gh api graphql` response as `<run>/gql.json`. 3e's stop on zero items does not apply: always write all three files. After 3a-3e, write three files and return only `items: <count>, candidates: <count>`:

- `<run>/items.json` holds `{"items": [...], "dropped": [...]}`.
  - `items` are the items 3d's gate and 3e's filters kept, with the fields 3f lists.
  - `dropped` are the items 3d dropped as already answered.

- `<run>/pr.diff` holds the output of `gh pr diff <n>`.

- `<run>/candidates.json` holds a JSON list, one object per inline thread that 3e's filters keep and that is unresolved, or resolved with no comment holding this skill's reply signature.
  - Either signature counts: the plain one in `reply-patterns.md`, or the auto-solve one under "Replies and report". So does a `Trace:` line, as `self-ai-gate.md` defines.
  - Leave out a thread whose latest comment is by `ME`.

```json
[
  {
    "thread_id": "PRRT_kwDOAbc123",
    "path": "src/widgets/cart.py",
    "line": 42,
    "url": "https://github.com/acme/widgets/pull/7#discussion_r1234567",
    "comments": [{"author": "alice", "created_at": "2026-01-05T10:00:00Z", "body": "Should this retry on a timeout?"}],
    "diff_hunk": "@@ -40,3 +40,4 @@ ..."
  }
]
```

## Judge brief

You are the auto-solve judge. Rule each candidate thread once; edit, commit and post nothing.

Inputs: `<run>/candidates.json` and `<run>/pr.diff`. Read the code a thread cites in the checkout, which step 0 guarantees equals the PR's head commit, so you see the code the reviewer saw. Use `git log` and the diff too. When a reviewer asks a question, answer it yourself from that code before ruling.

Rule each thread as one of:

- `AI!` - the thread asks for a change, or your answer shows one is needed, that is right, in scope and not done yet.
  - Prefer it whenever the answer leads to an action.
  - `text` is the instruction, written as the PR author would write an `AI!` note.

- `none` - no change is needed, including a question the code answers. `text` is a PT-BR reply for the reviewer.
  - It opens with the case that applies: `Já tratado`, `Não acionável`, `Fora do escopo`, `Incorreto` or `Resposta`.
  - `evidence` lists what backs it, each a bare `path:line`, an `http(s)` URL or a commit SHA - never prose.

- `AI?` - only a question the code cannot answer and only the PR author (`ME`) can decide: intent, a business rule, or a choice between valid options.
  - `text` is that question in PT-BR, written to the PR author, with what the code shows and your recommended option.
  - Never rule `AI?` for something the code answers.

When torn between `AI!` and `none`, rule `AI!` if the change is cheap and inside scope, else `none` with the reason.

Write only `<run>/judge-rulings.json`, then return one line: `AI!: <count>, AI?: <count>, none: <count>`.

```json
{
  "PRRT_kwDOAbc123": {"ruling": "AI!", "text": "Retry the cart fetch once on a timeout"},
  "PRRT_kwDOAbc456": {"ruling": "AI?", "text": "O retry de timeout deve ficar no cart ou no client? O client já repete 1x em get() (src/widgets/client.py:88); recomendo manter só no client."},
  "PRRT_kwDOAbc789": {
    "ruling": "none",
    "text": "Já tratado: o cliente já repete a chamada uma vez no timeout.",
    "evidence": ["src/widgets/client.py:88", "3f9c2a7"]
  }
}
```

## Cluster pass (step-3 subagent)

Read `<run>/items.json`, `<run>/candidates.json` and `<run>/judge-rulings.json`. Then run 3f-3g (`cluster-and-propose.md`) over the items plus every thread the judge ruled `AI!`:

- Each such ruling is the judge's `AI!: <text>` mark on that thread's finding, decided by `ai_judge`, per `../../address-verdicts/references/mark-grammar.md`.

- List it in the proposal as `[judge] (judge) path:line - "AI!: <text>"`, so main tags it judge-marked.
  - The mark itself is never posted to GitHub.

- `none` and `AI?` threads stay out of the proposal; main replies to them.

- Write the answer to every developer-marked `AI?` finding in PT-BR in `reply-patterns.md`'s summary format, into the verdict file, since main posts it as is.

## Replies and report (main)

Step 9 posts one reply per `none` thread, with the inline GraphQL call from `reply-posting-and-pending.md`, following `reply-patterns.md`'s rule for answer replies:

```
<the ruling's text>

Evidência: <each evidence entry, comma-separated, each as a link>

Trace: <KIND> - re: <html_url of the comment this reply answers>
_via Claude Code (`address-pr-comments --auto`, juiz automático)_
```

Render each evidence entry as `reply-patterns.md` says: a `path:line` becomes a permalink to the PR head commit, a SHA a commit URL, a URL stays.

The trace follows `reply-posting-and-pending.md` "Traces": `INVALID` for a `none` ruling with an `Incorreto` case, `SKIPPED` for every other `none`.

Step 9 posts one reply per judge `AI?` thread the same way: `@<ME> <the ruling's text>`, then the signature. `<ME>` is the real login resolved in step 2. The thread stays open, awaiting the user.

That question closes no outcome, so it has no kind to trace and carries no `Trace:` line.

A judge-marked cluster's reply ends with that signature too, so the reviewer knows the AI chose the action. Its trace kind is `APPLIED`.

Step 10 tags each judge-marked cluster `(judge)` and adds:

```
- Judge: <count> threads ruled -> <count> AI!, <count> AI?, <count> none
- None replies: <count> posted (failures under Reply failures)
- Awaiting you (AI? questions posted): <thread URL>, one per line
```
