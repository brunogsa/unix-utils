# Step 0 pre-flight interview - candidate questions

At step 0, load this file first in the main session. Gather the following information without changing anything or running the checks.

- `git status --porcelain`.
- Identify lint and test runners using the table in step 1c.
- The PR head branch from GitHub and current branch from Git. Run `git worktree list` to find any other checkout of the PR branch.

- Compare the live PR head with local HEAD. Only offer a preflight commit when leaving a different branch so the PR starts at the exact remote head.

Ask only applicable questions with the [client question tool](../../personal-environment/SKILL.md).

In `--auto`, save `selected_reviews: []` and take the other defaults without prompting. Stop on any unapproved branch switch or dirty tree.

Explain each option's trade-offs. When previews are available, show files with uncommitted changes, candidate commands and check steps in each option's preview.

Otherwise, include those details in the prompt or option text.

## Candidate questions

Ask the applicable questions in priority order. For each group containing rows 5a, 5b or 5c, include the [Review choices](../../review-fix-diff/SKILL.md) notice.

> A fresh LLM judge always checks the findings and fixes, even if you skip every optional review. Optional reviewers only report findings.

Explain that the judge also checks the exact replies before publication. Each optional review covers the batch's changes after the push.

| # | Header | Condition | Question | Options (default first) |
|---|---|---|---|---|
| 0 | `Branch` | `PR_BRANCH != CUR_BRANCH`, and no other worktree holds `PR_BRANCH` (when one does, skip the question - `gh pr checkout` cannot succeed, so 1b aborts naming that worktree's path) | "This checkout is on `<CUR_BRANCH>`, but PR #<n> is on `<PR_BRANCH>` - should I switch this checkout to the PR branch?" | **Switch for me (Rec.)** - 1b runs `gh pr checkout <n>`, after 1a handles the dirty tree on the current branch; preview: both branch names, "this worktree leaves `<CUR_BRANCH>`; untracked files carry over; a tracked change the checkout would overwrite aborts it" / **Stop here** - abort before committing anything, so you switch by hand or use another worktree. |
| 1 | `Dirty tree` | `git status --porcelain` printed output | "Working tree has uncommitted changes - what should I do before clustering?" | **Proceed without committing (Rec.)** - protect these paths from the handoff and hold any overlapping fix / **Stop here** - abort so you can use another checkout or prepare these changes / **Commit before switching** (when leaving a different branch) - commit via `commit-standards` on `<CUR_BRANCH>` first. Each option previews the dirty file list. |
| 2 | `Baseline` | always | "Record a lint+test baseline before any cluster edit, to catch pre-existing breakage?" | **No - skip (Rec.)** - faster, only worth it if the repo might already be red, and step 7 honors your green gate choice / **Yes - capture baseline** - runs 1c's probe now, aborts if red, and previews the runner table from `opt-in-gates.md`. |
| 3 | `Checker cmd` | Baseline is enabled, no command was supplied, and 1c's table matched multiple markers or none | "Which lint/test commands should establish the baseline?" | One option per matched candidate (or best guess when none matched), each previewing its exact command; "Other" always lets the user type a custom command. |
| 4 | `Green gate` | always | "Gate the push on a green full-repo lint+test run, fixing any batch-caused regression?" | **No - skip (Rec.)** - omits the full-repo run while retaining focused proof and the batch judgment / **Yes - gate before push** - blocks push until green, pre-existing red reported; preview: gate mechanics from `opt-in-gates.md`. |
| 5a | `Correctness` | always | "Should a reviewer check whether the fixes introduce bugs or break existing behavior?" | **No** / **Yes** |
| 5b | `Test quality` | always | "Should a reviewer check for missing test cases or tests that would pass even if the fix failed?" | **No** / **Yes** |
| 5c | `Refactoring` | always | "Should a reviewer look for ways to simplify the changed code without changing its behavior?" | **No** / **Yes** |
| 6 | `Watch CI` | no flag pre-answers it, the run has no `--auto`, and no `--in-watch` is passed (under `--auto` it takes the default yes, under `--in-watch` it reads no; neither asks) | "After the last push, watch CI with `watch-pr` on this PR?" | **Yes - watch (Rec.)** - step 9d starts `watch-pr` after the last push, with the auto-solve mode this run used; preview: "a run that pushed nothing starts no watch" / **No - skip** - step 9d starts nothing. |

## Row 4 vs row 2

Row 4 runs independently of row 2. A "yes" to row 4 never repeats step 1c's selected commands.

The pre-push gate needs its own full-repo baseline for comparison. See the "Repo-green gate" section of `opt-in-gates.md`.

Never ask a second baseline question.

## Batching rule

Send eligible rows in table order within the question tool's limit. `AskUserQuestion` allows four questions per call and `request_user_input` allows three.

In the numbered chat fallback, bundle all eligible rows in one message.

After each batch of answers, check which questions now apply. If the developer enables the baseline, ask about the checker command in the next batch when applicable.

If the user declines the baseline, skip that question.

Save each answer as it arrives. Rows 5a, 5b and 5c default independently to No. Save only Yes choices in `selected_reviews` as `correctness`, `testing` and `refactor`, respectively.

Reuse the saved answers without asking again, including when the run resumes.
