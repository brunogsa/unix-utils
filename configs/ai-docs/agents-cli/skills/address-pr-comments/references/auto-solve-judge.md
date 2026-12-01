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

- Step 6: project the plan from run state, preserving the proposal's cluster order and reply texts.

- Steps 7-10 run as written, fix verification included (it also covers each `none` and `AI?` reply); a rejected push aborts, with no rebase.
  - Steps 9 and 10 also follow "Replies and report".

- With zero apply or answer clusters and reply-only work, verify the reply targets in step 7, then run steps 9 and 10 for the verified replies. Step 8 skips the push.
  - Step 9c runs even with zero clusters, and it reports `not stacked` when the PR has no children.
  - Zero clusters and neither ruling: stop before step 4.

## Step 3 under the flag

Create the run dir with `mktemp -d /tmp/address-pr-comments.XXXXXX` and persist its path, `<run>`, to the run-state file. A code-reviewer may write only under `/tmp`, so the judge's file lives there.

1. **Fetch pass.** Dispatch step 3's subagent in the foreground, appending this to its prompt:

   ```
   Auto-solve fetch pass, run dir <run>: run fetch-cluster-propose.md 3a-3e,
   then candidate-and-judge-contracts.md "Fetch pass". Return only its counts line.
   ```

   Then run `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-auto-solve-fetch-candidates.py --threads <run>/gql.json --candidates <run>/candidates.json --me <ME>`, plus the parsed `--by`/`--in` filters, and handle a non-zero exit as pass 3 does.

2. **Judge.** Skip to pass 4 when `<run>/candidates.json` is `[]`. Otherwise dispatch `agent(subAgent=code-reviewer, title=Rule each open or unreplied PR review thread)` in the foreground, with no `model=` (it is pinned):

   ```
   Read ~/.claude/skills/address-pr-comments/references/candidate-and-judge-contracts.md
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

Follow the “Fetch pass” in `candidate-and-judge-contracts.md`.

## Judge brief

Send the “Judge brief” in `candidate-and-judge-contracts.md` directly to the judge.
## Cluster pass (step-3 subagent)

Read `<run>/items.json`, `<run>/candidates.json` and `<run>/judge-rulings.json`. Then run 3f-3g (`cluster-and-propose.md`) over the items plus every thread the judge ruled `AI!`:

- Each such ruling is the judge's `AI!: <text>` mark on that thread's finding, decided by `ai_judge`, per `../../address-verdicts/references/mark-grammar.md`.

- List it in the proposal as `[judge] (judge) path:line - "AI!: <text>"`, so main tags it judge-marked.
  - The mark itself is never posted to GitHub.

- `none` and `AI?` threads stay out of the proposal; main replies to them.

- Write the answer to every developer-marked `AI?` finding in PT-BR in `reply-patterns.md`'s summary format, into the verdict file, since main posts it as is.

## Replies and report (main)

Step 9 posts one reply per verified `none` thread, with the inline GraphQL call from `reply-posting-and-pending.md`, following `reply-patterns.md`'s rule for answer replies:

```
<the ruling's text>

Evidência: <each evidence entry, comma-separated, each as a link>

Trace: <KIND> - re: <html_url of the comment this reply answers>
_via Claude Code (`address-pr-comments --auto`, juiz automático)_
```

Render each evidence entry as `reply-patterns.md` says: a `path:line` becomes a permalink to the PR head commit, a SHA a commit URL, a URL stays.

The trace follows `reply-posting-and-pending.md` "Traces": `INVALID` for a `none` ruling with an `Incorreto` case, `SKIPPED` for every other `none`.

Step 9 posts one reply per verified judge `AI?` thread the same way: `@<ME> <the ruling's text>`, then the signature. `<ME>` is the real login resolved in step 2. The thread stays open, awaiting the user.

That question closes no outcome, so it has no kind to trace and carries no `Trace:` line.

A judge-marked cluster's reply ends with that signature too, so the reviewer knows the AI chose the action. Its trace kind is `APPLIED`.

Step 10 tags each judge-marked cluster `(judge)` and adds:

```
- Judge: <count> threads ruled -> <count> AI!, <count> AI?, <count> none
- None replies: <count> posted (failures under Reply failures)
- Awaiting you (AI? questions posted): <thread URL>, one per line
```
