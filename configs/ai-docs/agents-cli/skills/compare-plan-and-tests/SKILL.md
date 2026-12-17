---
name: compare-plan-and-tests
description: "Compare planned tests with the suite and write a verdict listing missing and unplanned tests. Use on /compare-plan-and-tests, 'are the planned tests there?', or a quality-gate dispatch."
---

# Compare plan and tests

Check which plan titles have matching tests and which added tests the plan missed. Write the results to a verdict.

**Report only** - this skill never writes a test, never edits source, never commits.

Fixing what it finds is a separate step, run by hand or by `/quality-gate`, which writes missing tests when the caller’s fix policy permits edits and otherwise reports the misses.

## Usage

```
/compare-plan-and-tests [plan-file] [task-ids] [--base-ref <ref>] [--out-dir <dir>]
```

- `plan-file` - the plan to check. Omit it, or pass the bare word `plan`, to discover `plan_*.md` in CWD.

- `task-ids` - comma-list of numeric task prefixes, `1,2,5`. Omit it to check **every** task in the plan.

- `--base-ref <ref>` - the ref the branch's added tests are measured from, for the unplanned-tests finding (§5, §6). Omit it and run `~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.py`, the same default `/quality-gate` uses.
  - If that base equals HEAD, stop and ask for `--base-ref` - never report 0 unplanned tests.

- `--out-dir <dir>` selects the standalone output directory. Omit it to use CWD.

Examples:

- `/compare-plan-and-tests` - every task of the one plan in CWD.

- `/compare-plan-and-tests plan_acme-3374.md` - every task of that plan.

- `/compare-plan-and-tests plan_acme-3374.md 1,4` - only tasks 1 and 4.

## When to invoke

Direct `/compare-plan-and-tests` invocation, with phrases like "are the planned tests there?" or "did we write the tests the plan asked for?". Use [testing-review](../testing-review/SKILL.md) to evaluate behavioral coverage and test quality.

## Review scope

Standalone searches the current working tree, including untracked tests. A prepared review searches the full tree at the supplied reviewed commit. Tests already present before the change count in either case.

When `/quality-gate` calls this skill, the coordinator supplies the [prepared inputs and output path](../prepare-review-context/SKILL.md), the resolved plan and task IDs, and the whole-branch unplanned-test result or its failure.

Before dispatch, run `get-unplanned-tests.py <plan> --base <BASE> --reviewed <REVIEWED> --diff <whole-branch-patch>` once and save stdout to `unplanned-tests.json` in the context directory. Preserve exit 2 and its stderr for the reviewer. Reuse `diff.patch` when its comparison starts at `<BASE>`. For an incremental run, prepare the full base-to-reviewed patch once using the same Git diff flags.

Skip this leg when no plan resolved. With prepared inputs the worker uses the supplied task scope, runs steps 5 and 6 directly, and returns the artifact for the coordinator to validate.

## 1. Resolve the plan

If the argument is a readable file path, use it as-is. If an explicit path is unreadable, stop and report that path. Glob CWD, top-level only, for an omitted argument or the bare word `plan`:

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

Reserve a fresh `verdict_test-sdd_<branch-slug>_<timestamp>.md` under `--out-dir` or CWD. Replace branch-name slashes with hyphens. Keep the prefix for `address-verdicts` discovery.

## 4. Dispatch one test-reviewer

Spawn a single `agent(subAgent=test-reviewer, title=Planned-test presence check)`, in the **background** (the default).

The invoking session often wrote the tests under check. [The dispatch rules](../dispatch-and-verify-agents/SKILL.md) require a fresh context to guard against that bias.

Use the [shared report-only contract](../prepare-review-context/SKILL.md) for the dispatch.

Push into the prompt: the resolved plan path, the resolved task-ids with their status markers, the resolved base ref, `$VERDICT_PATH`, the absolute path to §5's matching procedure, and §6's report schema.

## 5. The matching procedure

Give the reviewer the absolute path to [the matching procedure](references/matching-procedure.md).

## 6. Report schema

Use the planned-test variant from [write-review-verdict](../write-review-verdict/SKILL.md) at `$VERDICT_PATH`. Supply the checked tasks and counts, each missing literal title with its search evidence, and any unplanned tests.

Rules the schema depends on:

- Keep a blank line between bullets and every line within the doc-standards caps: `/quality-gate` copies findings verbatim into a checked repo file.

- Severity is fixed at `[Recommended]` for every missing title, since a missing test is that kind.
  - A test the plan declared is not optional, so there is no judgment call to make.

- The unplanned-tests finding is one per run, listing every unplanned test, at fixed severity `[Nit]`.
  - Its title is exactly `Unplanned tests added by the branch`, which `get-test-sdd-dispatch-list.py` matches to keep it away from the [TDD chain](../test-driven-development/SKILL.md).
  - The gate is the `Gate: <name>` trailer value the script returns, and `gate unknown` when it has none.
  - Zero unplanned tests → write no such finding and no learning record.
  - After validating the verdict, the caller or coordinator pipes one JSON record per listed unplanned test to `~/unix-utils/configs/ai-docs/agents-cli/scripts/append-learning-record.py` on stdin.

  - The record is this object:

    `{"kind":"unplanned_test","finding_id":"unplanned-test:<path>::<title>","catch_position":"unplanned-test","test_path":"<path>","test_title":"<title>","target_phases":["to-spec","to-plan"],"written_by":"compare-plan-and-tests","captured_at":"<ISO time>","session_id":"<id>"}`

  - `<path>` carries no `:line`, so a test that moves within its file keeps one `finding_id`.

  - `implement` writing the same path and title yields the same `finding_id`, so the later batch learning run counts it once.

  - The record has no severity and no developer note.

  - The batch learning run reads each unplanned test from the store record alone, never from the verdict file, and queues one learning aimed at the to-spec and to-plan phases.

  - A failed append (exit 1 or 2) is reported in the run's printed summary; the run keeps going and the verdict is still written.

  - `[Done]` on it means the developer reviewed the tests, not that anything was fixed.

- Findings are numbered from `1`, sequentially, with the number in the heading.

- Keep that exact heading shape - `### N. 🟡 [Recommended] <title>`, with the farol of the finding's own severity.

  `/quality-gate`'s apply step stamps `[Done]` right after the number, giving `### 1. [Done]🟡 [Recommended] …`. This follows the same prefix-after-the-number convention `task-status-markers` defines for plan headings.

- **Both checks complete with zero findings** → write the file anyway, with `None - every planned test is present.` under `## Findings`.

  A run that produces no artifact leaves nothing to point at later.

- **Inconclusive check** → name the failed input or command and its error. Report only counts supported by the completed checks.

The subagent's return message must carry only the counts, the file path, and one title line per finding - return messages are capped and truncate long lists.

## 7. Present the report, then stop

After the agent returns:

1. `Read` `$VERDICT_PATH` end-to-end - the return summary is truncated by design, so never report from it.

2. Print the resolved plan path, the checked task-ids, the found/missing/unplanned counts, and one line per finding.

3. Tell the user the full report is at `$VERDICT_PATH`.

If the file is missing or empty after the agent returns, treat the run as failed and re-dispatch once with the same context and a fresh verdict path; do not report from the truncated return alone.

**Stop here.** Writing the missing tests is not part of this flow - that is `/quality-gate`, or a direct ask.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
