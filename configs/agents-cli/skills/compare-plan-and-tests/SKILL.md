---
name: compare-plan-and-tests
description: "Compare planned tests with the suite and write a verdict listing missing and unplanned tests. Use on /compare-plan-and-tests, 'are the planned tests there?', or a quality-gate dispatch."
---

# Compare plan and tests

Check which plan titles have matching tests and which added tests the plan missed. Write the results to a verdict.

Give the test reviewer the [reviewer standards](../reviewer-standards/SKILL.md) alongside the matching procedure.

**Report only.** Never write tests, edit source or commit.

Fixes happen separately, by hand or through `/quality-gate`. The gate writes missing tests when the caller's fix policy permits edits. Otherwise it reports the missing tests.

## Usage

```
/compare-plan-and-tests [plan-file] [task-ids] [--base-ref <ref>] [--out-dir <dir>]
```

- `plan-file` selects the plan. Omit it or pass the bare word `plan` to look for `plan_*.md` in the current working directory (CWD).

- `task-ids` accepts comma-separated numeric task prefixes such as `1,2,5`. Omit it to check **every** task in the plan.

- `--base-ref <ref>` selects the Git reference for finding tests the branch added outside the plan (§5, §6). If omitted, run `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`, the same default `/quality-gate` uses.
  - If the base equals HEAD, stop and ask for `--base-ref`. Never report 0 unplanned tests in this case.

- `--out-dir <dir>` selects the standalone output directory. Omit it to use CWD.

These examples show how to select tasks.

- `/compare-plan-and-tests` - every task of the one plan in CWD.

- `/compare-plan-and-tests plan_acme-3374.md` - every task of that plan.

- `/compare-plan-and-tests plan_acme-3374.md 1,4` - only tasks 1 and 4.

## When to invoke

Run `/compare-plan-and-tests` directly for questions like "are the planned tests there?" or "did we write the tests the plan asked for?"

Use [testing-review](../testing-review/SKILL.md) to check which behaviors the tests cover and how well they test them.

## Review scope

For a standalone review, search the working tree, including untracked tests. For a prepared review, search the entire tree at the supplied commit. Both count tests that predate the change.

When `/quality-gate` calls this skill, the coordinator supplies the [prepared inputs and output path](../../internal-skills/prepare-review-context/SKILL.md) and the selected plan and task IDs.

It also supplies the result or error from checking the whole branch for unplanned tests.

Before assigning the review, run `get-unplanned-tests.py <plan> --base <BASE> --reviewed <REVIEWED> --diff <whole-branch-patch>` once and save stdout to `unplanned-tests.json` in the context directory.

If the command exits with 2, keep the exit code and stderr for the reviewer.

Reuse `diff.patch` when its comparison starts at `<BASE>`. For an incremental run, prepare one complete patch from the base to the reviewed commit with the same Git diff flags.

Skip this check if you cannot identify a plan.

With prepared inputs, the worker goes straight to steps 5 and 6 for the supplied tasks and returns the verdict to the coordinator for validation.

## 1. Resolve the plan

Use an explicit readable path as supplied. If it is unreadable, stop and report the path. For an omitted argument or the bare word `plan`, search only CWD's top level.

```bash
ls -1 plan_*.md 2>/dev/null
```

- **Exactly one match**. Use it and print its path without prompting.

- **Multiple matches**. Show a numbered list and ask the user to choose.

- **Zero matches**. Stop and report that no plan matched. A verdict requires a plan.

## 2. Resolve the task-ids

If you omit `task-ids`, check every task heading in the plan.

```bash
grep -nE '^### [0-9]+\.' <plan-file>
```

Match each supplied `task-ids` value exactly against the numeric prefixes in those headings.

- If an ID matches **zero** headings, stop and report the ID. A typo could otherwise skip the check.

- If an ID matches **more than one** heading, stop and report the malformed plan.

Record each resolved task's status marker (`[Done]`, `[Blocked]`, `[Deferred]`, `[Dropped]`, or none) alongside its id.

Check tasks regardless of status. Include markers in the report so readers can distinguish an unwritten test from a postponed one.

## 3. Mint the verdict path

Reserve a fresh `review_test-sdd_<branch-slug>_<timestamp>.md` under `--out-dir` or CWD. Replace branch-name slashes with hyphens. Keep the prefix so `address-verdicts` can find the file.

## 4. Dispatch one test-reviewer

Spawn a single `agent(subAgent=test-reviewer, title=Planned-test presence check)`, in the **background** (the default).

The session requesting the review often wrote the tests. [The dispatch rules](../dispatch-and-verify-agent/SKILL.md) require a fresh context to guard against that bias.

Use the [shared report-only contract](../../internal-skills/prepare-review-context/SKILL.md) for the dispatch.

Include the resolved plan path, task-ids with status markers, base ref, `$VERDICT_PATH`, absolute path to §5's matching procedure and §6's report schema in the prompt.

## 5. The matching procedure

Give the reviewer the absolute path to [the matching procedure](references/matching-procedure.md).

## 6. Report schema

Use the [planned-test variant](../../formats/finding/finding-variants.md#planned-test-report) at `$VERDICT_PATH`. Supply the checked tasks and counts, each missing literal title with its search evidence, and any unplanned tests.

Follow these rules so the tools can read the report.

- Leave a blank line between bullets and keep every line within the doc-standards caps. `/quality-gate` copies findings verbatim into a checked repo file.

- Give every missing title severity `[Recommended]`.
  - Every planned test is required.

- List all unplanned tests in one finding per run. Always use severity `[Nit]`.
  - Its title is exactly `Unplanned tests added by the branch`, which `get-test-sdd-dispatch-list.py` uses to exclude it from the [TDD chain](../test-driven-development/SKILL.md).
  - Use the `Gate: <name>` trailer value the script returns. If it returns none, use `gate unknown`.
  - If no unplanned tests exist, omit the finding and the learning record.
  - After validating the verdict, the caller or coordinator pipes one JSON record per listed unplanned test to `~/unix-utils/configs/agents-cli/scripts/append-learning-record.py` on stdin.

  - Use this object for each record.

    `{"kind":"unplanned_test","finding_id":"unplanned-test:<path>::<title>","catch_position":"unplanned-test","test_path":"<path>","test_title":"<title>","target_phases":["to-spec","to-plan"],"written_by":"compare-plan-and-tests","captured_at":"<ISO time>","session_id":"<id>"}`

  - `<path>` carries no `:line`, so a test that moves within its file keeps one `finding_id`.

  - When `implement` records the same path and title, it generates the same `finding_id`. The later batch learning run counts the test once.

  - The record has no severity and no developer note.

  - For each unplanned test, the batch learning run reads only the stored record and queues one lesson for to-spec and to-plan.

  - If an append fails with exit 1 or 2, report it in the printed summary. Continue the run and write the verdict.

  - `[Done]` means the developer reviewed the tests. It says nothing about whether anyone fixed anything.

- Findings are numbered from `1`, sequentially, with the number in the heading.

- Use the exact heading format `### N. 🟡 [Recommended] <title>`. Match the colored circle to the finding’s severity.

  When applying findings, `/quality-gate` puts `[Done]` immediately after the number, giving `### 1. [Done]🟡 [Recommended] …`. This follows the placement rule `task-status-markers` defines for plan headings.

- **Both checks complete with zero findings** → write the file anyway, with `None - every planned test is present.` under `## Findings`.

  Readers still need a record of what the review checked.

- **Inconclusive check** → name the failed input or command and its error. Report only counts supported by the completed checks.

The subagent returns only counts, the file path and one title line per finding. The message limit truncates long lists.

## 7. Present the report, then stop

Once the agent finishes, report from the file.

1. `Read` all of `$VERDICT_PATH`. Never report from the return summary because it can be truncated.

2. Print the resolved plan path, the checked task-ids, the found/missing/unplanned counts, and one line per finding.

3. Tell the user the full report is at `$VERDICT_PATH`.

If the file is missing or empty, treat the run as failed. Retry the review once with the same context and a fresh verdict path. Never report from the truncated return alone.

**Stop here.** Only write missing tests through `/quality-gate` or on direct request.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
