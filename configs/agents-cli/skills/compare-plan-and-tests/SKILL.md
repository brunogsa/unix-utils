---
name: compare-plan-and-tests
description: "Compare planned tests with the suite and write a verdict listing missing and unplanned tests. Use on /compare-plan-and-tests, 'are the planned tests there?', or a quality-gate dispatch."
---

# Compare plan and tests

Check which plan titles have matching tests and which added tests the plan missed. Write the results to a verdict.

**Report only.** Never write tests, edit source or commit.

Fixes happen separately, by hand or through `/quality-gate`. The gate writes missing tests when the caller's fix policy permits edits. Otherwise it reports the missing tests.

## Usage

```
/compare-plan-and-tests [plan-file] [task-ids] [--base-ref <ref>] [--out-dir <dir>]
```

- `plan-file` selects the plan. Omit it or pass the bare word `plan` to discover `plan_*.md` in CWD.

- `task-ids` accepts comma-separated numeric task prefixes such as `1,2,5`. Omit it to check **every** task in the plan.

- `--base-ref <ref>` selects the comparison point for the unplanned-tests finding (§5, §6). If omitted, run `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`, the same default `/quality-gate` uses.
  - If the base equals HEAD, stop and ask for `--base-ref`. Never report 0 unplanned tests in this case.

- `--out-dir <dir>` selects the standalone output directory. Omit it to use CWD.

Examples:

- `/compare-plan-and-tests` - every task of the one plan in CWD.

- `/compare-plan-and-tests plan_acme-3374.md` - every task of that plan.

- `/compare-plan-and-tests plan_acme-3374.md 1,4` - only tasks 1 and 4.

## When to invoke

Direct `/compare-plan-and-tests` invocation, with phrases like "are the planned tests there?" or "did we write the tests the plan asked for?". Use [testing-review](../testing-review/SKILL.md) to evaluate behavioral coverage and test quality.

## Review scope

Standalone review searches the working tree, including untracked tests. Prepared review searches the entire tree at the supplied commit. Both count tests that predate the change.

When `/quality-gate` calls this skill, the coordinator supplies the [prepared inputs and output path](../prepare-review-context/SKILL.md), the resolved plan and task IDs, and the whole-branch unplanned-test result or its failure.

Before dispatch, run `get-unplanned-tests.py <plan> --base <BASE> --reviewed <REVIEWED> --diff <whole-branch-patch>` once and save stdout to `unplanned-tests.json` in the context directory. Preserve exit 2 and its stderr for the reviewer.

Reuse `diff.patch` when its comparison starts at `<BASE>`. For an incremental run, prepare the complete base-to-reviewed patch once with the same Git diff flags.

Skip this check if no plan resolves. With prepared inputs, the worker uses the supplied task scope, runs steps 5 and 6 directly and returns the artifact for coordinator validation.

## 1. Resolve the plan

Use an explicit readable path as supplied. If it is unreadable, stop and report the path. For an omitted argument or the bare word `plan`, search only CWD's top level.

```bash
ls -1 plan_*.md 2>/dev/null
```

- **Exactly one match**. Use it and print its path without prompting.

- **Multiple matches**. Show a numbered list and ask the user to choose.

- **Zero matches**. Stop and report that no plan matched. A verdict requires a plan.

## 2. Resolve the task-ids

With no `task-ids` argument, the scope is every task heading in the plan:

```bash
grep -nE '^### [0-9]+\.' <plan-file>
```

Match each supplied `task-ids` value exactly against the numeric prefixes in those headings.

- If an ID matches **zero** headings, stop and report the ID. A typo could otherwise skip the check.

- If an ID matches **more than one** heading, stop and report the malformed plan.

Record each resolved task's status marker (`[Done]`, `[Blocked]`, `[Deferred]`, `[Dropped]`, or none) alongside its id.

Check tasks regardless of status. Include markers in the report so readers can distinguish an unwritten test from a postponed one.

## 3. Mint the verdict path

Reserve a fresh `verdict_test-sdd_<branch-slug>_<timestamp>.md` under `--out-dir` or CWD. Replace branch-name slashes with hyphens. Keep the prefix for `address-verdicts` discovery.

## 4. Dispatch one test-reviewer

Spawn a single `agent(subAgent=test-reviewer, title=Planned-test presence check)`, in the **background** (the default).

The invoking session often wrote the tests under check. [The dispatch rules](../dispatch-and-verify-agents/SKILL.md) require a fresh context to guard against that bias.

Use the [shared report-only contract](../prepare-review-context/SKILL.md) for the dispatch.

Include the resolved plan path, task-ids with status markers, base ref, `$VERDICT_PATH`, absolute path to §5's matching procedure and §6's report schema in the prompt.

## 5. The matching procedure

Give the reviewer the absolute path to [the matching procedure](references/matching-procedure.md).

## 6. Report schema

Use the planned-test variant from [write-review-verdict](../write-review-verdict/SKILL.md) at `$VERDICT_PATH`. Supply the checked tasks and counts, each missing literal title with its search evidence, and any unplanned tests.

Rules the schema depends on:

- Leave a blank line between bullets and keep every line within the doc-standards caps. `/quality-gate` copies findings verbatim into a checked repo file.

- Give every missing title severity `[Recommended]`.
  - Every planned test is required.

- The unplanned-tests finding is one per run, listing every unplanned test, at fixed severity `[Nit]`.
  - Its title is exactly `Unplanned tests added by the branch`, which `get-test-sdd-dispatch-list.py` matches to keep it away from the [TDD chain](../test-driven-development/SKILL.md).
  - The gate is the `Gate: <name>` trailer value the script returns, and `gate unknown` when it has none.
  - If no unplanned tests exist, omit the finding and the learning record.
  - After validating the verdict, the caller or coordinator pipes one JSON record per listed unplanned test to `~/unix-utils/configs/agents-cli/scripts/append-learning-record.py` on stdin.

  - The record is this object:

    `{"kind":"unplanned_test","finding_id":"unplanned-test:<path>::<title>","catch_position":"unplanned-test","test_path":"<path>","test_title":"<title>","target_phases":["to-spec","to-plan"],"written_by":"compare-plan-and-tests","captured_at":"<ISO time>","session_id":"<id>"}`

  - `<path>` carries no `:line`, so a test that moves within its file keeps one `finding_id`.

  - `implement` writing the same path and title yields the same `finding_id`, so the later batch learning run counts it once.

  - The record has no severity and no developer note.

  - For each unplanned test, the batch learning run reads only the store record and queues one learning for to-spec and to-plan.

  - If an append fails with exit 1 or 2, report it in the printed summary. Continue the run and write the verdict.

  - `[Done]` on it means the developer reviewed the tests, not that anything was fixed.

- Findings are numbered from `1`, sequentially, with the number in the heading.

- Keep that exact heading shape - `### N. 🟡 [Recommended] <title>`, with the farol of the finding's own severity.

  `/quality-gate`'s apply step stamps `[Done]` right after the number, giving `### 1. [Done]🟡 [Recommended] …`. This follows the same prefix-after-the-number convention `task-status-markers` defines for plan headings.

- **Both checks complete with zero findings** → write the file anyway, with `None - every planned test is present.` under `## Findings`.

  A run that produces no artifact leaves nothing to point at later.

- **Inconclusive check** → name the failed input or command and its error. Report only counts supported by the completed checks.

The subagent returns only counts, the file path and one title line per finding. The message limit truncates long lists.

## 7. Present the report, then stop

After the agent returns:

1. `Read` all of `$VERDICT_PATH`. Never report from the return summary because it can be truncated.

2. Print the resolved plan path, the checked task-ids, the found/missing/unplanned counts, and one line per finding.

3. Tell the user the full report is at `$VERDICT_PATH`.

If the file is missing or empty, treat the run as failed. Re-dispatch once with the same context and a fresh verdict path. Never report from the truncated return alone.

**Stop here.** Only write missing tests through `/quality-gate` or on direct request.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) is for human readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
