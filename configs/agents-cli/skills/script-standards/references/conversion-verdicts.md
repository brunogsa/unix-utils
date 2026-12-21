---
# The inventory preserves the original rows for all five conversion batches.
# It needs four times the default word budget and twice the default line budget.
words-budget: 4096
lines-budget: 512
---

# Shell script conversion inventory

Use this snapshot to identify which scripts the five conversion batches covered. Match the paths to the working tree before sizing a batch.

`classify-conversion.py` supplied `Path`, `Verdict` and `Target`. The report's author added `Triggering reason`, `Harness fate` and the notes around the tables.

## Capture command

```bash
python3 configs/agents-cli/skills/script-standards/scripts/classify-conversion.py \
  --tree ~/unix-utils --tree ~/oh-my-zsh
```

The command exited with status 0. Each output line contained a JSON object with `path`, `verdict`, `target_language` and `tree_root`. Passing a single script path instead of `--tree` omits `tree_root`.

## Snapshot provenance

At capture, `unix-utils` was at commit `96fd600bef36a06a4f9b5818f79ba1f5ce300618`. Another Claude Code session was committing changes about once a minute. These four scripts and their four new `test-*.sh` files had uncommitted changes.

- `post-skill-reload-reminder.sh`

- `post-tmux-retitle-reminder-after-compaction.sh`

- `post-tmux-title-reminder.sh`

- `tmux-window-title.sh`

The tables preserve the `py` target that the classifier reported for `stays-sh` scripts. Commit `d012ceb9` changed the classifier to return JSON `null` for every verdict except `convert`.

## Summary

| Repo | Total `.sh` files | Excluded | `convert` | `stays-sh` |
|---|---|---|---|---|
| `unix-utils` (real tree, excludes the stale `worktrees/stacked-prs-pr2` duplicate) | 99 | 1 (`install.sh`) | 87 | 11 |
| `oh-my-zsh` | 29 | 1 (`install.sh`) | 9 | 19 |

The tables omit 54 duplicate files under `.claude/worktrees/stacked-prs-pr2`. The classifier excluded 53 through `STALE_WORKTREE_MARKER` and one through the `install.sh` rule.

Every conversion targeted `py`. Neither repository had a script with a `Requires-npm` header to select `js`.

## The 98 included scripts in `unix-utils`

The `Harness fate` column records conversion updates and the plan for each `test-*.sh` file. The script under test determines what happens to the test file.

- When converting a script, delete its shell test in the same commit. Use the new language's test runner. This includes the three `stays-sh` tests for converted scripts.

- If the script stays in shell, port its tests to pytest and run the script through `subprocess`.

| Path | Verdict | Target | Triggering reason | Harness fate |
|---|---|---|---|---|
| `configs/agents-cli/hooks/check-agent-contracts-before-stop.sh` | convert | py | awk+jq; 156 lines (>128) | Converted to `check-agent-contracts-before-stop.py` - conversion already done |
| `configs/agents-cli/hooks/claude-comment-format-stop-hook.sh` | convert | py | awk+jq; 270 lines (>128) | - |
| `configs/agents-cli/hooks/post-skill-reload-reminder.sh` | convert | py | jq+sed -E+here-doc | Converted to `post-skill-reload-reminder.py` - conversion already done |
| `configs/agents-cli/hooks/check-repeated-main-session-searches.sh` | convert | py | awk+jq+here-doc | Converted to `check-repeated-main-session-searches.py` - conversion already done |
| `configs/agents-cli/hooks/claude-git-guard.sh` | stays-sh | py | per-call hook exemption (fires every tool call) | Converted to `check-git-commands.py`; the `.sh` shim is deleted |
| `configs/agents-cli/hooks/post-implement-progress-reminder.sh` | convert | py | jq+here-doc; 188 lines (>128) | Converted to `post-implement-progress-reminder.py` - conversion already done |
| `configs/agents-cli/hooks/check-unfinished-implement-units.sh` | convert | py | jq; 159 lines (>128) | Converted to `check-unfinished-implement-units.py` - conversion already done |
| `configs/agents-cli/hooks/claude-markdown-standards-stop-hook.sh` | convert | py | awk+jq; 282 lines (>128) | - |
| `configs/agents-cli/hooks/check-file-removal-recoverability.sh` | stays-sh | py | per-call hook exemption (fires every tool call) | Converted to `check-file-removal-recoverability.py` - conversion already done despite the per-call exemption, since the `.sh` already started python3 for every command naming rm; the `.sh` shim is deleted |
| `configs/agents-cli/hooks/check-spec-and-plan-coverage.sh` | convert | py | jq | Converted to `check-spec-and-plan-coverage.py` - conversion already done |
| `configs/agents-cli/hooks/run-session-stop-checks.sh` | convert | py | jq; 197 lines (>128) | Converted to `run-session-stop-checks.py` - conversion already done |
| `configs/agents-cli/hooks/post-resume-prompt-after-api-error.sh` | convert | py | jq; 193 lines (>128) | Converted to `post-resume-prompt-after-api-error.py` - conversion already done |
| `configs/agents-cli/hooks/post-tmux-attention-notification.sh` | convert | py | jq; 174 lines (>128) | Converted to `post-tmux-attention-notification.py` - conversion already done |
| `configs/agents-cli/hooks/post-tmux-retitle-reminder-after-compaction.sh` | convert | py | jq+here-doc | Converted to `post-tmux-retitle-reminder-after-compaction.py` - conversion already done |
| `configs/agents-cli/hooks/post-tmux-title-reminder.sh` | convert | py | jq+here-doc | Converted to `post-tmux-title-reminder.py` - conversion already done |
| `configs/agents-cli/hooks/check-reviewer-writes.sh` | stays-sh | py | per-call hook exemption (fires every tool call) | Converted to `check-reviewer-writes.py` - conversion already done despite the per-call exemption, since the hook fires only on a reviewer agent's own tool calls; the `.sh` shim is deleted |
| `configs/agents-cli/hooks/tests/test-check-agent-contracts-before-stop.sh` | convert | py | jq; 167 lines (>128) | Delete - subject already converted to `check-agent-contracts-before-stop.py` |
| `configs/agents-cli/hooks/tests/test-claude-comment-format-stop-hook.sh` | convert | py | jq; 255 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/hooks/tests/test-post-skill-reload-reminder.sh` | convert | py | jq | Delete - subject already converted to `post-skill-reload-reminder.py` |
| `configs/agents-cli/hooks/tests/test-check-repeated-main-session-searches.sh` | convert | py | jq; 177 lines (>128) | Delete - subject already converted to `check-repeated-main-session-searches.py` |
| `configs/agents-cli/hooks/tests/test-claude-git-guard.sh` | convert | py | jq+here-doc; 142 lines (>128) | Port to pytest - subject stays `.sh` |
| `configs/agents-cli/hooks/tests/test-post-implement-progress-reminder.sh` | convert | py | jq+here-doc; 313 lines (>128) | Delete - subject already converted to `post-implement-progress-reminder.py` |
| `configs/agents-cli/hooks/tests/test-check-unfinished-implement-units.sh` | convert | py | jq; 248 lines (>128) | Delete - subject already converted to `check-unfinished-implement-units.py` |
| `configs/agents-cli/hooks/tests/test-check-file-removal-recoverability.sh` | convert | py | jq+here-doc; 210 lines (>128) | Delete - subject already converted to `check-file-removal-recoverability.py` |
| `configs/agents-cli/hooks/tests/test-run-session-stop-checks.sh` | convert | py | jq+here-doc; 217 lines (>128) | Delete - subject already converted to `run-session-stop-checks.py` |
| `configs/agents-cli/hooks/tests/test-post-resume-prompt-after-api-error.sh` | convert | py | awk+here-doc; 296 lines (>128) | Delete - subject already converted to `post-resume-prompt-after-api-error.py` |
| `configs/agents-cli/hooks/tests/test-claude-tmux-compact-bump.sh` | convert | py | here-doc; 153 lines (>128) | Delete - subject already converted to `claude-tmux-compact-bump.py` |
| `configs/agents-cli/hooks/tests/test-post-tmux-retitle-reminder-after-compaction.sh` | convert | py | jq | Delete - subject already converted to `post-tmux-retitle-reminder-after-compaction.py` |
| `configs/agents-cli/hooks/tests/test-subagent-disallowed-tools-guard.sh` | convert | py | jq+here-doc; 156 lines (>128) | Delete - subject already converted to `check-subagent-tool-permissions.py` |
| `configs/agents-cli/hooks/tests/test-subagent-model-guard.sh` | convert | py | jq+here-doc | Delete - subject already converted to `check-subagent-dispatch-policy.py` |
| `configs/agents-cli/scripts/resolve-base-ref.sh` | stays-sh | py | no risky construct, <=128 lines | - |
| `configs/agents-cli/scripts/statusline-tier.sh` | convert | py | awk+jq+here-doc; 827 lines (>128) | Converted to `statusline-tier.py`; the `.sh` shim is deleted |
| `configs/agents-cli/scripts/tests/test-resolve-base-ref.sh` | convert | py | 157 lines (>128) | Ported to pytest as `resolve-base-ref.test.py` - port already done |
| `configs/agents-cli/scripts/tests/test-statusline-tier.sh` | convert | py | awk+jq+sed -E+here-doc; 2164 lines (>128) | Ported to pytest as `statusline-tier-{cost,tier,segments}.test.py` - port already done |
| `configs/agents-cli/scripts/tests/test-tmux-window-title.sh` | convert | py | 742 lines (>128) | Delete - subject already converted to `tmux-window-title.py` |
| `configs/agents-cli/scripts/tmux-window-title.sh` | convert | py | awk+sed -E; 526 lines (>128) | Converted to `tmux-window-title.py` - conversion already done |
| `configs/agents-cli/skills/agent-standards/scripts/check-agent-contract.sh` | convert | py | awk; 252 lines (>128) | Converted to `check-agent-contract.py` - conversion already done |
| `configs/agents-cli/skills/agent-standards/scripts/tests/test-check-agent-contract.sh` | convert | py | here-doc; 778 lines (>128) | Delete - subject already converted to `check-agent-contract.py` |
| `configs/agents-cli/skills/review-common/scripts/extract-commentable-lines.sh` | convert | py | awk | Converted to `scripts/review-diff/extract-commentable-lines.py` - conversion already done |
| `configs/agents-cli/skills/review-common/scripts/extract-skipped-files.sh` | convert | py | awk | Converted to `scripts/review-diff/extract-skipped-files.py` - conversion already done |
| `configs/agents-cli/skills/harness-consistency-check/scripts/check-refs.sh` | convert | py | sed -E; 288 lines (>128) | Converted to `check-refs.py` - conversion already done |
| `configs/agents-cli/skills/harness-consistency-check/scripts/gen-shard-manifest.sh` | convert | py | awk+here-doc; 323 lines (>128) | Converted to `gen-shard-manifest.py` - conversion already done |
| `configs/agents-cli/skills/harness-consistency-check/scripts/tests/test-check-refs.sh` | convert | py | 275 lines (>128) | Delete - subject already converted to `check-refs.py` |
| `configs/agents-cli/skills/harness-consistency-check/scripts/tests/test-gen-shard-manifest.sh` | convert | py | awk+here-doc; 522 lines (>128) | Delete - subject already converted to `gen-shard-manifest.py` |
| `configs/agents-cli/skills/harness-consistency-check/scripts/tests/test-verify-quote.sh` | convert | py | here-doc; 182 lines (>128) | Delete - ported to pytest as `verify-quote.test.py` |
| `configs/agents-cli/skills/harness-consistency-check/scripts/verify-quote.sh` | convert | py | no risky construct, <=128 lines | Converted to `verify-quote.py` - conversion already done |
| `configs/agents-cli/skills/create-pr/scripts/check-pr-body-size.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/create-pr/scripts/check-pr-evidence.sh` | convert | py | awk; 463 lines (>128) | Converted to `check-pr-evidence.py` - conversion already done |
| `configs/agents-cli/skills/create-pr/scripts/check-pr-page-fit.sh` | convert | py | awk+sed -E; 245 lines (>128) | Converted to `check-pr-page-fit.py` - conversion already done |
| `configs/agents-cli/skills/create-pr/scripts/extract-md-sections.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/create-pr/scripts/extract-mermaid-blocks.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/create-pr/scripts/tests/test-check-pr-evidence.sh` | convert | py | 819 lines (>128) | Delete - ported to pytest as `check-pr-evidence.test.py` |
| `configs/agents-cli/skills/doc-standards/scripts/check-density.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/doc-standards/scripts/tests/test-check-bullet-gap-fix.sh` | convert | py | here-doc; 131 lines (>128) | Delete - subject already converted to `check-bullet-gap.py` |
| `configs/agents-cli/skills/doc-standards/scripts/tests/test-check-comment-format.sh` | convert | py | awk+here-doc; 296 lines (>128) | Delete - subject already converted to `check-comment-format.js` |
| `configs/agents-cli/skills/doc-standards/scripts/tests/test-check-rule-citations.sh` | convert | py | here-doc; 338 lines (>128) | Delete - subject already converted to `check-rule-citations.py` |
| `configs/agents-cli/skills/doc-standards/scripts/tests/test-fix-density.sh` | convert | py | here-doc; 589 lines (>128) | Delete - subject already converted to `fix-density.py` |
| `configs/agents-cli/skills/implement/scripts/check-pr-dependencies-ready.sh` | convert | py | awk; 218 lines (>128) | - |
| `configs/agents-cli/skills/implement/scripts/get-pr-tasks.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/implement/scripts/implement-loop-state.sh` | convert | py | awk+jq+here-doc; 455 lines (>128) | Converted to `.py` in f8aff54d - conversion already done |
| `configs/agents-cli/skills/implement/scripts/need-git-checkout.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/implement/scripts/parse-pr-breakdown.sh` | convert | py | awk; 138 lines (>128) | - |
| `configs/agents-cli/skills/implement/scripts/tests/test-check-pr-dependencies-ready.sh` | convert | py | 270 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/implement/scripts/tests/test-get-pr-tasks.sh` | stays-sh | py | no risky construct, <=128 lines | Delete - subject `get-pr-tasks.sh` converts (own stays-sh is stale) |
| `configs/agents-cli/skills/implement/scripts/tests/test-implement-loop-state.sh` | convert | py | jq; 773 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/implement/scripts/tests/test-need-git-checkout.sh` | stays-sh | py | no risky construct, <=128 lines | Delete - subject `need-git-checkout.sh` converts (own stays-sh is stale) |
| `configs/agents-cli/skills/implement/scripts/tests/test-parse-pr-breakdown.sh` | convert | py | awk; 213 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/improve-from-user/scripts/tests/test-extract-session-feedback.sh` | convert | py | here-doc; 347 lines (>128) | Delete - subject already converted to `extract-session-feedback.py` |
| `configs/agents-cli/skills/improve-from-user/scripts/tests/test-resolve-repo-targets.sh` | convert | py | 400 lines (>128) | Delete - subject already converted to `resolve-repo-targets.py` |
| `configs/agents-cli/skills/jira-cli/scripts/fetch-jira-review-context.sh` | convert | py | jq | Converted to `scripts/jira/jira.py fetch-jira-review-context` - conversion already done |
| `configs/agents-cli/skills/jira-cli/scripts/jira-utilities.sh` | convert | py | jq; 587 lines (>128) | Converted to `scripts/jira/jira.py` subcommands - conversion already done |
| `configs/agents-cli/skills/jira-cli/scripts/jira.sh` | convert | py | jq | Converted to `scripts/jira/jira.py` subcommands - conversion already done |
| `configs/agents-cli/skills/open-in-tmux/scripts/diffview-in-tmux.sh` | stays-sh | py | no risky construct, <=128 lines | Converted to `diffview-in-tmux.py` - conversion already done |
| `configs/agents-cli/skills/open-in-tmux/scripts/open-in-tmux.sh` | convert | py | awk | Converted to `open-in-tmux.py` - conversion already done |
| `configs/agents-cli/skills/harness-perf-check/scripts/check.sh` | convert | py | awk; 685 lines (>128) | Converted to `check.py` - conversion already done |
| `configs/agents-cli/skills/harness-perf-check/scripts/tests/test-check-missing-why.sh` | convert | py | awk+here-doc; 232 lines (>128) | Delete - subject already converted to `check.py` |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-ac-coverage.sh` | convert | py | awk; 147 lines (>128) | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-coverage-checklists.sh` | convert | py | awk; 224 lines (>128) | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-open-questions.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-pr-dag.sh` | convert | py | awk; 141 lines (>128) | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-sections.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-tasks-dag.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/check-test-distribution.sh` | stays-sh | py | no risky construct, <=128 lines | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/dag-check-helper.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/extract-design-tests.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/extract-planned-tests-for-task.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/normalize-list-breadcrumbs.sh` | convert | py | awk | Script removed in b85f0e47 - nothing left to convert |
| `configs/agents-cli/skills/spec-driven-development/scripts/plan-section.sh` | convert | py | awk | - |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-ac-coverage.sh` | convert | py | 186 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-coverage-checklists.sh` | convert | py | here-doc; 243 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-open-questions.sh` | stays-sh | py | no risky construct, <=128 lines | Delete - subject `check-open-questions.sh` converts (own stays-sh is stale) |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-pr-dag.sh` | convert | py | 192 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-sections.sh` | convert | py | 214 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-tasks-dag.sh` | convert | py | 160 lines (>128) | Delete alongside subject's conversion |
| `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-plan-section.sh` | convert | py | awk | Delete alongside subject's conversion |
| `configs/agents-cli/tests/test-global-config-invariants.sh` | convert | py | awk+jq; 302 lines (>128) | Delete - ported to pytest as `global-config-invariants.test.py` |
| `run-tests.sh` | stays-sh | py | no risky construct, <=128 lines | - |

## All 29 scripts in `oh-my-zsh`

| Path | Verdict | Target | Triggering reason |
|---|---|---|---|
| `commands/ai-changelog.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/ai-request.sh` | convert | py | jq |
| `commands/aiappend.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/aicmd.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/aigitcommit.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/anonymize-txt.sh` | convert | py | sed -E |
| `commands/aws-get-dlq-summary.sh` | convert | py | jq; 235 lines (>128) |
| `commands/compile-gantt-mermaid.sh` | convert | py | awk |
| `commands/compile-mermaid.sh` | convert | py | awk |
| `commands/copy.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/diff-sorted-jsons.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/diff-sorted-txt.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/gen-schema-from-json.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/git-worktree-add.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/git-worktree-clean.sh` | convert | py | awk+jq; 418 lines (>128) |
| `commands/notify.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/render-ascii-mermaid.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/search-replace-vim.sh` | stays-sh | py | no risky construct, <=128 lines |
| `commands/vimreview.sh` | stays-sh | py | no risky construct, <=128 lines |
| `install.sh` | excluded | - | install.sh exemption |
| `lib/aicopy.sh` | stays-sh | py | no risky construct, <=128 lines |
| `lib/aiyank.sh` | stays-sh | py | no risky construct, <=128 lines |
| `lib/command-exists.sh` | stays-sh | py | no risky construct, <=128 lines |
| `lib/detect-os.sh` | stays-sh | py | no risky construct, <=128 lines |
| `lib/estimate_tokens.sh` | stays-sh | py | no risky construct, <=128 lines |
| `lib/list-project-paths.sh` | stays-sh | py | no risky construct, <=128 lines |
| `lib/tmux-pane-words-picker.sh` | convert | py | awk |
| `perf-check.sh` | convert | py | awk; 278 lines (>128) |
| `profiler.sh` | convert | py | awk; 313 lines (>128) |

## Why the earlier count differed

The `unix-utils` scan classified 87 scripts as `convert` and 11 as `stays-sh`. Commit `6ab6ed88` recorded a manual count of 82 scripts in `code-standards/SKILL.md`, with 54 to convert and 28 to keep in shell.

Commit `3e6501fa` introduced the classifier later. The manual count has no corresponding classifier output, so we cannot tell which tests it included.

The scan covered 98 files.

- By commit `6ab6ed88`, the repository already had 93 of those files, including 36 shell tests and the 57 scripts they tested.

- Commit `fbd8480f` added `configs/agents-cli/hooks/tests/test-post-implement-progress-reminder.sh`.

- The scan included four tests that the other session had yet to commit.

  - `configs/agents-cli/hooks/tests/test-post-skill-reload-reminder.sh`

  - `configs/agents-cli/hooks/tests/test-claude-tmux-compact-bump.sh`

  - `configs/agents-cli/hooks/tests/test-post-tmux-retitle-reminder-after-compaction.sh`

  - `configs/agents-cli/skills/spec-driven-development/scripts/tests/test-check-ac-coverage.sh`

The classifier treats shell tests like any other `.sh` file. Tests accounted for 38 of the 87 `convert` verdicts and 3 of the 11 `stays-sh` verdicts.

## Review limits for the five original batches

All five batches exceeded both review limits of about six scripts and 600 changed lines per batch. The table counts existing lines in scripts marked `convert`. A diff also counts the lines in the replacement.

| Batch | Files scope | Convert scripts in scope | Current-line footprint | Vs. cap |
|---|---|---|---|---|
| 16 - unix-utils hooks | `hooks/` (excl. per-call guards) | 14 | 2,172 | over on both axes |
| 17 - gate-owning skills | `doc-standards/`, `spec-driven-development/`, `code-review-pipeline/` scripts | 1 + 11 + 3 = 15 | 76 + 1,208 + 135 = 1,419 | over on both axes |
| 18 - workflow skills | `implement/`, `create-pr/`, `open-in-tmux/`, `jira-cli/` scripts, minus `implement-loop-state.sh` (already converted to Python by the proof-of-concept conversion) | 4 + 4 + 1 + 3 = 12 | 523 + 502 + 113 + 809 = 1,947 | over on both axes |
| 19 - remaining unix-utils | `usage-audit/` + `brag/` (0 scripts) + `configs/agents-cli/scripts/` (2) + remaining marked skill trees (5) | 7 | 1,353 + 1,621 = 2,974 | over on script count (marginal), over on lines |
| 20 - oh-my-zsh | `commands/`, `lib/` | 9 | 1,488 | over on both axes; expected to split into peer batches |

The original directory lists also missed `configs/agents-cli/tests/test-global-config-invariants.sh`. The classifier marked this 302-line script for conversion because it used `awk` and `jq` and exceeded 128 lines.

## How to split a conversion batch

Use the inventory and each batch's directory filter to find the scripts in the working tree. Include a script when it meets all three conditions.

1. The verdict is `convert`.

2. The `Harness fate` entry, if present, does not start with `Delete`.

3. The path matches the batch's directory filter.

Estimate the number of changed lines by doubling each script's line count. Replacing a 300-line shell script with 300 lines of Python uses the whole 600-line review budget.

If a batch exceeds either limit, split it into smaller batches under the same task ID. For each batch, first commit tests that capture the existing behavior, then commit the conversion.

If a single script exceeds the line limit, give it a batch of its own. Explain the exception in the commit body. Keep the limits for other batches so a reviewer can finish each in one sitting.

### Original estimates

The original estimate excluded 33 shell tests marked for deletion from the 96 `convert` rows. The remaining 63 scripts included 54 in `unix-utils` and 9 in `oh-my-zsh`. They totaled 11,448 lines, or about 38 batches after doubling the line count. Nine scripts exceeded 300 lines each.

Recalculate the estimates when the work starts. Three earlier batches rename files in the same directories, so the paths in this inventory can change.
