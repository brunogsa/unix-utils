
## Fetch pass (step-3 subagent)

3a also saves its raw `gh api graphql` response as `<run>/gql.json`. 3e's stop on zero items does not apply: always write all three files. After 3a-3e, write three files and return only `items: <count>, candidates: <count>`:

- `<run>/items.json` holds `{"items": [...], "dropped": [...]}`.
  - `items` are the items 3d's gate and 3e's filters kept, with the fields 3f lists.
  - `dropped` are the items 3d dropped as already answered.

- `<run>/pr.diff` holds the output of `gh pr diff <n>`.

- `<run>/candidates.json` holds a JSON list, one object per inline thread that 3e's filters keep and that is unresolved, or resolved with no comment holding this skill's reply signature.
  - Count the plain signature in `reply-patterns.md`, the [auto-solve signature](auto-solve-judge.md#replies-and-report-main), or a `Trace:` line defined in `self-ai-gate.md`.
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
