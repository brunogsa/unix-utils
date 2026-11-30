---
name: test-sdd
description: "USE to check that every planned test a plan_[slug].md declares actually exists in the repo - the standalone form of /implement's planned-test presence gate. Triggers: /test-sdd, 'are the planned tests there?', or another skill's dispatch."
---

# Test-SDD - did the plan's planned tests actually land?

Check every planned test a `plan_<slug>.md` declares - Test Design's `it()` titles annotated to a task, or that task's `**Tests (planned)**: N/A` opt-out - against the tests that exist in the repo right now, and write the misses to a timestamped verdict file.

**Report only** - this skill never writes a test, never edits source, never commits.

Fixing what it finds is a separate step, run by hand or by `/quality-gate`, which writes these misses on every run that dispatches this leg.

## Usage

```
/test-sdd [plan-file] [task-ids] [--base-ref <ref>] [--out-dir <dir>]
```

- `plan-file` - the plan to check. Omit it, or pass the bare word `plan`, to discover `plan_*.md` in CWD.
- `task-ids` - comma-list of numeric task prefixes, `1,2,5`. Omit it to check **every** task in the plan.

- `--base-ref <ref>` - the ref the branch's added tests are measured from, for the unplanned-tests finding (§5, §6). Omit it and run `~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.sh`, the same default `/quality-gate` uses.
  - If that base equals HEAD, stop and ask for `--base-ref` - never report 0 unplanned tests.
  - A caller that already knows its range, as `/quality-gate` does, passes it here, so both skills diff the same range.

- `--out-dir <dir>` - the directory the verdict file is written to. Omit it and it lands in CWD.
  - `/quality-gate` passes its run dir, so the merged quality-gate verdict is the only file left in CWD.

Examples:

- `/test-sdd` - every task of the one plan in CWD.
- `/test-sdd plan_acme-3374.md` - every task of that plan.
- `/test-sdd plan_acme-3374.md 1, 4` - only tasks 1 and 4.

## When to invoke

Direct `/test-sdd` invocation, with phrases like "are the planned tests there?" / "did we write the tests the plan asked for?" / "check the plan's test coverage". Or dispatch from another skill's flow, such as `/quality-gate`'s test leg.

## What it is, and what it is not

The search surface is the **repo's current working tree**, not a commit range.

A planned test written three branches ago still counts as present, because the question this skill answers is "does the repo have it", not "did this batch add it".

It is a **report**, not a gate: nothing halts, nothing retries, no exit code changes anyone's flow.

A caller that needs blocking semantics - a fix loop, a halt on missing titles - builds them around the verdict file this skill produces.

## 1. Resolve the plan

If the argument is a readable file path, use it as-is. Otherwise glob CWD, top-level only:

```bash
ls -1 plan_*.md 2>/dev/null
```

- **Exactly one match** → use it; print the resolved path, no prompt.
- **Multiple matches** → prompt with a numbered list and let the user pick one; never guess which plan was meant.
- **Zero matches** → stop with a clear message. There is nothing to check against, and inventing a plan would fabricate the whole verdict.

## 2. Resolve the task-ids

With no `task-ids` argument, the scope is every task heading in the plan:

```bash
grep -nE '^### [0-9]+\.' <plan-file>
```

With a `task-ids` argument, exact-match each id against those headings' numeric prefixes.

- An id matching **zero** headings → stop and say which id missed; a typo silently checking nothing is worse than no run.
- An id matching **more than one** heading → the plan is malformed. Stop and say so; never pick one.

Record each resolved task's status marker (`[Done]`, `[Blocked]`, `[Deferred]`, `[Dropped]`, or none) alongside its id.

The marker never changes whether a task is checked - it is carried into the report so a reader can tell an unwritten test from a deliberately postponed one.

## 3. Mint the verdict path

Run `git branch --show-current` alone, swap each `/` in the name for `-` yourself, then run `date "+verdict_test-sdd_<branch-slug>_%Y-%m-%d_%H:%M.md"` once with the slug typed in. Set `$VERDICT_PATH` to the output inside `--out-dir` when given, otherwise in CWD.

Standalone (no `--out-dir`), never use `/tmp/`, since the user reads the file alongside the plan in their editor. With `--out-dir` the file lands in quality-gate's `<RUN_DIR>` on purpose, and the user reads the merged quality-gate verdict instead.

The branch name sits before the timestamp so multiple PRs run in series, each on its own branch, produce verdict files that stay distinguishable at a glance. Slashes are swapped for hyphens since a raw `/` in the branch name would create a subdirectory instead of a filename.

The `verdict_` prefix is load-bearing, not cosmetic: `~/unix-utils/configs/ai-docs/agents-cli/hooks/check-reviewer-writes.sh` auto-approves exactly that basename pattern and denies every other write.

One file per invocation; never reuse a prior run's path. Repeated runs accumulate as separate timestamped files, preserving their order.

## 4. Dispatch one test-reviewer

Spawn a single `agent(subAgent=test-reviewer, title=Planned-test presence check)`, in the **background** (the default).

The invoking session often wrote the tests under check. [The dispatch rules](../session-work/references/dispatch.md) require a fresh context to guard against that bias.

Lead the prompt with the report-only preamble from [`code-review-pipeline/references/code-reviewer-tail-pair.md`](../code-review-pipeline/references/code-reviewer-tail-pair.md), substituting `$VERDICT_PATH`. That file is the single source of truth for the contract wording.

Push into the prompt: the resolved plan path, the resolved task-ids with their status markers, the resolved base ref, `$VERDICT_PATH`, the absolute path to §5's matching procedure, and §6's report schema.

## 5. The matching procedure

Give the reviewer the absolute path to [the matching procedure](references/matching-procedure.md).

## 6. Report schema

Write the complete report to `$VERDICT_PATH`. Every missing title is one numbered finding.

```markdown
# Test-SDD Verdict: <plan-file>

- **Plan:** `<plan-file>`
- **Tasks checked:** <ids>, of <total> in the plan
- **Result:** <M> of <T> planned tests present - <K> missing
- **Unplanned tests:** <U> added by the branch that match no planned title

## Summary

| Task | Status | Planned | Found | Missing |
|------|--------|---------|-------|---------|
| 3    | [Done] | 4       | 3     | 1       |

Tasks with zero planned tests (no annotated `it()` carries the task's token, or a legacy `**Tests (planned)**: N/A`): <ids, or "none">.
Tasks opted out via `**DECISION:** Skip planned-test check`: <ids with reasons, or "none">.

## Findings

### 1. 🟡 [Recommended] Missing planned test - task <N>: "<planned title>"

- **Task:** <N> - <task heading title> <status marker, or "no status marker">

- **Planned title:** the title verbatim, as `extract-planned-tests-for-task.sh` printed it

- **Searched:** the grep command run, and what the semantic pass looked for after it

- **Nearest existing test:** `path:line` of the closest match, or `none found`

- **Why it is a miss:** why the nearest match does not cover the planned title

### 2. 🟢 [Nit] Unplanned tests added by the branch

- `path:line` - gate: <changed-line coverage | CRAP | entangled-test split | gate unknown>

  "<title>" - <one-line design of what it asserts>
```

Rules the schema depends on:

- Keep a blank line between bullets and every line within the doc-standards caps: `/quality-gate` copies findings verbatim into a checked repo file.

- Severity is fixed at `[Recommended]` for every missing title, since a missing test is that kind.
  - A test the plan declared is not optional, so there is no judgment call to make.

- The unplanned-tests finding is one per run, listing every unplanned test, at fixed severity `[Nit]`.
  - Its title is exactly `Unplanned tests added by the branch`, which `get-test-sdd-dispatch-list.py` matches to keep it away from `tdd-coder`.
  - The gate is the `Gate: <name>` trailer value the script returns, and `gate unknown` when it has none.
  - Zero unplanned tests → write no such finding and no learning record.
  - For each unplanned test it lists, also pipe one JSON record on stdin to `~/unix-utils/configs/ai-docs/agents-cli/scripts/append-learning-record.py`.

  - The record is this object:

    `{"kind":"unplanned_test","finding_id":"unplanned-test:<path>::<title>","catch_position":"unplanned-test","test_path":"<path>","test_title":"<title>","target_phases":["to-spec","to-plan"],"written_by":"test-sdd","captured_at":"<ISO time>","session_id":"<id>"}`

  - `<path>` carries no `:line`, so a test that moves within its file keeps one `finding_id`.

  - `implement` writing the same path and title yields the same `finding_id`, so the later batch learning run counts it once.

  - The record has no severity and no developer note.

  - The batch learning run reads each unplanned test from the store record alone, never from the verdict file, and queues one learning aimed at the to-spec and to-plan phases.

  - A failed append (exit 1 or 2) is reported in the run's printed summary; the run keeps going and the verdict is still written.

  - `[Done]` on it means the developer reviewed the tests, not that anything was fixed.

- Findings are numbered from `1`, sequentially, with the number in the heading.

- Keep that exact heading shape - `### N. 🟡 [Recommended] <title>`, with the farol of the finding's own severity.

  `/quality-gate`'s apply step stamps `[Done]` right after the number, giving `### 1. [Done]🟡 [Recommended] …`. This follows the same prefix-after-the-number convention `plan-status-markers` defines for plan headings.

- **Zero findings of either kind** → write the file anyway, with a `## Findings` section reading `None - every planned test is present.`

  A run that produces no artifact leaves nothing to point at later.

The subagent's return message must carry only the counts, the file path, and one title line per finding - return messages are capped and truncate long lists.

## 7. Present the report, then stop

After the agent returns:

1. `Read` `$VERDICT_PATH` end-to-end - the return summary is truncated by design, so never report from it.
2. Print the resolved plan path, the checked task-ids, the found/missing/unplanned counts, and one line per finding.
3. Tell the user the full report is at `$VERDICT_PATH`.

If the file is missing or empty after the agent returns, treat the run as failed and re-dispatch once; do not report from the truncated return alone.

**Stop here.** Writing the missing tests is not part of this flow - that is `/quality-gate`, or a direct ask.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
