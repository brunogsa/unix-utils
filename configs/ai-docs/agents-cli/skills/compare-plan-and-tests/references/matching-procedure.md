
## 5. The matching procedure (pushed into the dispatch)

Iterate exactly the task-ids handed over - never every `### N.` heading in the plan, which may list tasks this run was told to skip.

For each id `<N>`, first check that task's plan entry for a `**DECISION:** Skip planned-test check because <reason>` marker.

- **Present** → skip the task entirely and report it as opted out, quoting the stated reason.
  - Reserved for a task whose deliverable has no runtime to test against, such as a prompt-markdown skill or an agent file.

- **Absent** → extract that task's planned-test titles:

Call [read-plan-tasks](../../read-plan-tasks/SKILL.md) with operation `planned-tests PLAN N`.

The script reads the `Automated tests` details block of every criterion entry, where each test leaf ends with its task tag such as `// T4`, and prints the titles tagged with this task.

Handle its exit codes exactly this way - never fall back to inline AI judgment on a parse failure:

- **Exit 2** (usage / parse error) → record the failure in the report and mark the whole run inconclusive.
- **Exit 1** (plan malformed - missing `### N.` heading, or a test leaf with no task tag) → same treatment; the plan must be fixed before a re-run means anything.

- **Exit 0, empty stdout** → no test leaf carries this task's tag, as for a task proven by a review check.
  - Report it in the N/A list; it is not a finding.

- **Exit 0, non-empty stdout** → titles captured; continue to the grep pass.

For standalone review, search tracked and untracked files for each title:

```bash
git grep -nF --untracked -e "<title>" --
```

For prepared review, use `git grep -nF -e "<title>" <REVIEWED> --` and read matching files from the same Git tree. Remove the commit prefix from the cited path.

In either mode, verify that the hit comes from a test declaration.

Apply an AI semantic check **only** to titles grep did not match - a title reworded, split across lines by a formatter, or assembled from a template string still counts as present.

A semantic match must cite `path:line`; a match nobody can point at is a miss, not a match.

Classify every title as `found` (with its `path:line`) or `missing`.

For standalone review, list the tests the branch added that the plan never named:

```bash
~/unix-utils/configs/ai-docs/agents-cli/scripts/get-unplanned-tests.py <plan-path> --base <base-ref>
```

It runs over the whole plan, whatever `--tasks` narrows, because a test planned under a skipped task is still planned.

For prepared review, read the coordinator's whole-branch result. The coordinator captures it once with `--reviewed <REVIEWED>` and `--diff <BASE_SHA-to-REVIEWED patch>`. Reuse the shared patch when its comparison starts at `<BASE_SHA>`.

**Exit 2** (bad ref, unreadable plan, or a plan with no titles) → record the failure in the report and mark the whole run inconclusive, like the other parse failures.

Otherwise it prints a JSON array of `{path,line,title,gate}`.

Apply the same semantic check as above to each listed test, so a test whose name is a reworded planned title is dropped from the list, citing the plan title it matches.

Then write a one-line design of what each remaining test asserts.

The vacuous-test review applies to these tests too, wherever the reviewer runs one; this skill defines no such check of its own.

Why the semantic pass: the script matches titles textually, so a reworded planned title would otherwise be reported as unplanned noise.
