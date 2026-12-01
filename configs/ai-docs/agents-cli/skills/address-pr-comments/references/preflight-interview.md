# Step 0 pre-flight interview - candidate questions

Loaded by main at Step 0, before any other step. Probe read-only - run nothing yet:

- `git status --porcelain`.
- Lint/test runners, with 1c's table.
- The PR head branch from GitHub and current branch from Git. Run `git worktree list` to find any other checkout of the PR branch.

- The live PR head and local HEAD. A preflight commit is available only when leaving a different branch, so the PR starts at the exact remote head.

Then ask the user (the glossary's "ask me") only the questions whose condition
holds. Use AskUserQuestion in Claude Code and the numbered chat options in
Codex, with a question last so tmux signals a wait. In `--auto` use defaults
without prompting and stop on any unapproved branch switch or dirty tree.

Each option gets a `description` (what picking it does) and a `preview` (the detail behind "what you mean" - dirty-file list, runner candidates, what the gate runs) so the user checks detail without a round trip. Recommended option always first, labeled "(Recommended)".

## Candidate questions

Candidate questions, in priority order (only those whose condition holds are sent):

| # | Header | Condition | Question | Options (default first) |
|---|---|---|---|---|
| 0 | `Branch` | `PR_BRANCH != CUR_BRANCH`, and no other worktree holds `PR_BRANCH` (when one does, skip the question - `gh pr checkout` cannot succeed, so 1b aborts naming that worktree's path) | "This checkout is on `<CUR_BRANCH>`, but PR #<n> is on `<PR_BRANCH>` - should I switch this checkout to the PR branch?" | **Switch for me (Rec.)** - 1b runs `gh pr checkout <n>`, after 1a handles the dirty tree on the current branch; preview: both branch names, "this worktree leaves `<CUR_BRANCH>`; untracked files carry over; a tracked change the checkout would overwrite aborts it" / **Stop here** - abort before committing anything, so you switch by hand or use another worktree. |
| 1 | `Dirty tree` | `git status --porcelain` printed output | "Working tree has uncommitted changes - what should I do before clustering?" | **Proceed without committing (Rec.)** - protect these paths from the handoff and hold any overlapping fix / **Stop here** - abort so you can use another checkout or prepare these changes / **Commit before switching** (when leaving a different branch) - commit via `commit-standards` on `<CUR_BRANCH>` first. Each option previews the dirty file list. |
| 2 | `Baseline` | always | "Record a lint+test baseline before any cluster edit, to catch pre-existing breakage?" | **No - skip (Rec.)** - faster, only worth it if the repo might already be red, and step 7 honors your green gate choice / **Yes - capture baseline** - runs 1c's probe now, aborts if red, and previews the runner table from `opt-in-gates.md`. |
| 3 | `Checker cmd` | 1c's table matched multiple markers or none | "Which lint/test commands should establish the baseline?" | One option per matched candidate (or best guess when none matched), each previewing its exact command; "Other" always lets the user type a custom command. Sent regardless of Q2's answer, consumed only if Q2 is "Yes". |
| 4 | `Green gate` | always | "Gate the push on a green full-repo lint+test run, fixing any batch-caused regression?" | **No - skip (Rec.)** - omits the full-repo run while retaining focused proof and the batch judgment / **Yes - gate before push** - blocks push until green, pre-existing red reported; preview: gate mechanics from `opt-in-gates.md`. |
| 5 | `Tails` | always | "After pushing, run the structure, correctness, and test-quality reviews over this batch's commit range?" | **No - skip (Rec.)** - goes straight to optional merge and watch follow-up / **Yes - run tails** - dispatches the shared review tails in report-only mode; preview: `code-reviewer-tail-pair.md`'s scope. |
| 6 | `Watch CI` | no flag pre-answers it, the run has no `--auto`, and no `--in-watch` is passed (under `--auto` it takes the default yes, under `--in-watch` it reads no; neither asks) | "After the last push, watch CI with `watch-pr` on this PR?" | **Yes - watch (Rec.)** - step 9d starts `watch-pr` after the last push, with the auto-solve mode this run used; preview: "a run that pushed nothing starts no watch" / **No - skip** - step 9d starts nothing. |

## Row 4 vs row 2

Row 4 is independent of row 2 - a "yes" here never re-runs row 2's file-scoped 1c baseline. It captures its own full-repo baseline internally (see `opt-in-gates.md`'s "Repo-green gate" section) purely so the pre-push gate has something to diff against; that internal capture is never surfaced as a second baseline question.

## Batching rule

The ask-me call caps at 4 questions per call. Send the first 4 rows whose condition holds, in the table's order, in one call; send the rest as an immediate second call, before doing anything else.

Rows 2, 4 and 5 always hold, and row 6 holds unless it is skipped. A second call happens whenever 1 or more of rows 0, 1 and 3 hold, or, when row 6 is skipped, whenever 2 or more of them hold.

Persist the answers the moment they arrive; steps 1a-1d consume them and never ask again.
