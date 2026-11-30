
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
