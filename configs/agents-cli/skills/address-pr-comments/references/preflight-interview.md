# Step 0. Preflight interview

In the main session, read this file first. Gather the following information without making changes or running lint or tests.

- Run `git status --porcelain` to find uncommitted changes.

- Identify lint and test commands with the [step 1c table](opt-in-gates.md).

- Compare the PR's branch and head on GitHub with the current branch and local HEAD. Use `git worktree list` to find other checkouts of the PR branch.

With `--auto`, save `selected_reviews: []` and use the other defaults without asking. Stop if the working tree has uncommitted changes or a branch switch lacks approval.

## Questions in priority order

In manual mode, ask only the questions that apply. Use the [client question tool](../../personal-environment/SKILL.md).

Include the [shared judge notice](../../../internal-skills/review-fix-diff/SKILL.md) with every group containing row 5a, 5b or 5c. Ask each review question as written, including the skill name.

Explain that the judge also checks the exact replies before publication. Each optional review covers the batch's changes after the push.

| # | Header | When to ask | Question | Options with the default first |
|---|---|---|---|---|
| 0 | `Branch` | Branches differ and no other worktree holds the PR branch | This checkout is on `<CUR_BRANCH>`. Should I switch to `<PR_BRANCH>` for PR #<n>? | Switch for me / Stop here |
| 1 | `Dirty tree` | `git status --porcelain` returned changes | How should I handle uncommitted changes before grouping fixes? | Proceed without committing / Stop here / Commit before switching if leaving another branch |
| 2 | `Baseline` | Always | Should I run lint and tests before editing to catch existing failures? | No / Yes |
| 3 | `Checker cmd` | Row 2 is Yes, no command was supplied and the table matched zero or multiple markers | Which lint and test commands should I run for the baseline? | One option per match or the best guess if none match / Other |
| 4 | `Green gate` | Always | Should I require full-repo lint and tests to pass before pushing and fix regressions this batch introduces? | No / Yes |
| 5a | `Correctness` | Always | Should I run `$correctness-review` to check whether the fixes introduce bugs or break existing behavior? | No / Yes |
| 5b | `Test quality` | Always | Should I run `$testing-review` to find missing test cases or tests that would pass even if the fix failed? | No / Yes |
| 5c | `Refactoring` | Always | Should I run `$refactor-check` to find ways to simplify the changed code without changing its behavior? | No / Yes |
| 6 | `Watch CI` | No flag answers it and neither `--auto` nor `--in-watch` applies | Should I watch CI on this PR with `watch-pr` after the last push? | Yes / No |

## Options and previews

List the default first. Recommend it for rows 0, 1, 2, 4 and 6. Explain each choice in its preview or, if previews are unavailable, in the prompt or option text.

- **Branch.** Show both branch names. Step 1a handles uncommitted changes before step 1b runs `gh pr checkout <n>`. Untracked files carry over. Git stops if switching would overwrite a tracked change.

  "Stop here" ends the run before any commit so the developer can switch manually or use another worktree. If another worktree holds the PR branch, skip the question. Step 1b stops and names that worktree.

- **Dirty tree.** Show the changed files for each option. Proceeding excludes those paths from the handoff and holds overlapping fixes. Stopping lets the developer prepare the changes or use another checkout.

  Offer to commit only when leaving another branch. Use `commit-standards` on `<CUR_BRANCH>` before switching so the PR starts at the remote head.

- **Baseline.** Skipping saves time. Yes runs step 1c and stops on existing failures. Show the runner table.

- **Checker cmd.** Show each exact command. Always offer Other for a custom command.

- **Green gate.** Show the [full-repo checks](opt-in-gates.md). No keeps only focused checks and mandatory judgment. Yes blocks the push until checks pass and reports existing failures.

  Row 4 requires focused checks and a complete inventory before edits, then full lint and tests before pushing. Explain this even if row 2 is declined. Never repeat step 1c or ask another baseline question.

- **Watch CI.** Yes runs `watch-pr` in step 9d with this run's auto-solve setting. No skips it. Default to Yes with `--auto`. Explain that `--in-watch` or no push always skips it.

## Ask in groups

Send questions in table order. `AskUserQuestion` allows four per call and `request_user_input` allows three. In the numbered chat fallback, send all applicable questions in one message.

After each group, check which questions now apply. Ask row 3 in the next group only if the developer enabled the baseline and row 3's other conditions hold.

Save each answer as it arrives. Rows 5a, 5b and 5c each default to No. Save only Yes choices in `selected_reviews` as `correctness`, `testing` and `refactor`, respectively.

Reuse the saved answers without asking again, including when the run resumes.
