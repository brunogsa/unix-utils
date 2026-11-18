# Auto-solve: a judge marks the threads, the run addresses them

Main loads this file at skill start only under `--auto-solve`, and reloads it after a compaction. The step-3 subagent and the judge read only their prompt's section.

The flag is the user's approval: no step asks anything. The run never resolves a thread; the user does, after reviewing the replies and commits.

## Step overrides (main)

These win over the matching steps of `SKILL.md`:

- Step 0: ask nothing, and persist these answers.
  - Abort off the PR branch or on a dirty tree.
  - No baseline, no repo-green gate, no tails.

- Step 3: run the four passes of the next section.

- Step 5: no debate.
  - Each `AI?` posts its `Draft answer` as its reply.
  - Each `AI!` is applied with its Planned change, Rule and Sites as proposed.
  - Each `Dropped as already answered` item stays dropped.

- Step 6: no Plan subagent; persist the proposal's cluster order and reply texts to the run-state file as the plan.

- Steps 7-10 run as written; a rejected push aborts, with no rebase.
  - Steps 9 and 10 also follow "Replies and report".

- Zero clusters but a `none` ruling: skip steps 4-8, then run step 9's `none` replies and step 10.
  - Zero clusters and no `none` ruling: stop before step 4.

## Step 3 under the flag

Create the run dir with `mktemp -d /tmp/address-pr-comments.XXXXXX` and persist its path, `<run>`, to the run-state file. A code-reviewer may write only under `/tmp`, so the judge's file lives there.

1. **Fetch pass.** Dispatch step 3's subagent in the foreground, appending this to its prompt:

   ```
   Auto-solve fetch pass, run dir <run>: run fetch-cluster-propose.md 3a-3e,
   then auto-solve-judge.md "Fetch pass". Return only its counts line.
   ```

   Then run `~/.claude/scripts/check-auto-solve-fetch-candidates.py --threads <run>/gql.json --candidates <run>/candidates.json --me <ME>`, plus the parsed `--by`/`--in` filters, and handle a non-zero exit as pass 3 does.

2. **Judge.** Skip to pass 4 when `<run>/candidates.json` is `[]`. Otherwise dispatch `agent(subAgent=code-reviewer, title=Rule each unresolved PR review thread)` in the foreground, with no `model=` (it is pinned):

   ```
   Read ~/.claude/skills/address-pr-comments/references/auto-solve-judge.md
   and follow its "Judge brief" for run dir <run>.
   ```

3. **Coverage check.** Run `~/.claude/scripts/check-auto-solve-judge-coverage.py --candidates <run>/candidates.json --rulings <run>/judge-rulings.json`.
   - On a non-zero exit, re-dispatch the checked pass once with the checker's output in its prompt, then re-run the check.
   - A second non-zero exit stops the run and prints that output; nothing is committed or posted yet.

4. **Cluster pass.** Dispatch step 3's subagent again in the foreground; step 4 reads its proposal block:

   ```
   Auto-solve cluster pass, run dir <run>: follow auto-solve-judge.md
   "Cluster pass", then fetch-cluster-propose.md 3f-3g.
   ```

## Fetch pass (step-3 subagent)

3a also saves its raw `gh api graphql` response as `<run>/gql.json`. 3e's stop on zero items does not apply: always write all three files. After 3a-3e, write three files and return only `items: <count>, candidates: <count>`:

- `<run>/items.json` holds `{"items": [...], "dropped": [...]}`.
  - `items` are the items 3d's gate and 3e's filters kept, with the fields 3f lists.
  - `dropped` are the items 3d dropped as already answered.

- `<run>/pr.diff` holds the output of `gh pr diff <n>`.

- `<run>/candidates.json` holds a JSON list, one object per unresolved inline thread that 3e's filters keep.
  - Leave out a thread whose latest comment is by `ME`.
  - Leave out a thread holding a marked note of `ME`'s, since the user's marker wins over the judge.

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

Inputs: `<run>/candidates.json` and `<run>/pr.diff`. Read the code a thread cites at HEAD, and `git log` when it may already be handled.

Rule each thread as one of:

- `AI!` - the thread asks for a change that is right, inside this PR's scope and not done yet.
  - `text` is the instruction, written as the PR author would write an `AI!` note.

- `AI?` - the thread asks something the code can answer, or a change whose right call depends on an answer first.
  - `text` is the question. When torn between `AI!` and `none`, rule `AI?`.

- `none` - no action. `text` is a PT-BR reason, written for the reviewer.
  - It opens with the case that applies: `Já tratado`, `Não acionável`, `Fora do escopo` or `Incorreto`.
  - `evidence` lists what backs it, each a bare `path:line`, an `http(s)` URL or a commit SHA - never prose.

Write only `<run>/judge-rulings.json`, then return one line: `AI!: <count>, AI?: <count>, none: <count>`.

```json
{
  "PRRT_kwDOAbc123": {"ruling": "AI!", "text": "Retry the cart fetch once on a timeout"},
  "PRRT_kwDOAbc456": {"ruling": "AI?", "text": "Does the client already retry inside get()?"},
  "PRRT_kwDOAbc789": {
    "ruling": "none",
    "text": "Já tratado: o cliente já repete a chamada uma vez no timeout.",
    "evidence": ["src/widgets/client.py:88", "3f9c2a7"]
  }
}
```

## Cluster pass (step-3 subagent)

Read `<run>/items.json`, `<run>/candidates.json` and `<run>/judge-rulings.json`. Then run 3f-3g over the items plus every thread the judge ruled `AI!` or `AI?`:

- Each such ruling counts as a marked note of `ME`'s: a `command` (`AI!`) or `question` (`AI?`) marker whose message is the ruling's `text`.

- List it in the proposal as `[judge] (judge) [kind: ...] path:line - "AI!: <text>"`, so main tags it judge-marked.
  - The note itself is never posted to GitHub.

- `none` threads stay out of the proposal; main replies to them.

- Write every `Draft answer` in PT-BR in `reply-patterns.md`'s summary format, since main posts it as is.

## Replies and report (main)

Step 9 posts one reply per `none` thread, with the inline GraphQL call from `reply-patterns.md`:

```
<the ruling's text>

Evidência: <each evidence entry, comma-separated>

_via Claude Code (`address-pr-comments --auto-solve`, juiz automático)_
```

A judge-marked cluster's reply ends with that signature too, so the reviewer knows the AI chose the action.

Step 10 tags each judge-marked cluster `(judge)` and adds:

```
- Judge: <count> threads ruled -> <count> AI!, <count> AI?, <count> none
- None replies: <count> posted (failures under Reply failures)
```
