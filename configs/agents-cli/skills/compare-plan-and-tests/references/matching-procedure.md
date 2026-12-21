
## 5. The matching procedure (pushed into the dispatch)

Check only the task-ids in the handoff. Other `### N.` headings may describe tasks outside this run.

For each id `<N>`, first check that task's plan entry for a `**DECISION:** Skip planned-test check because <reason>` marker.

- **Present** → skip the task entirely and report it as opted out, quoting the stated reason.
  - Reserved for a task whose deliverable has no runtime to test against, such as a prompt-markdown skill or an agent file.

- **Absent** → extract that task's planned-test titles:

Call [read-plan-tasks](../../read-plan-tasks/SKILL.md) with operation `planned-tests PLAN N`.

The script reads the `Automated tests` details block of every criterion. Each test leaf ends with a task tag such as `// T4`. It prints titles tagged for this task.

Use the following exit codes. Never substitute AI judgment for a failed parse.

- **Exit 2** (usage / parse error) → record the failure in the report and mark the whole run inconclusive.
- **Exit 1** means a missing `### N.` heading or an untagged test leaf. Report the failure and mark the run inconclusive. A rerun requires a corrected plan.

- **Exit 0, empty stdout** → no test leaf carries this task's tag, as for a task proven by a review check.
  - Include the task in the N/A list and omit it from findings.

- **Exit 0, non-empty stdout** → titles captured; continue to the grep pass.

For standalone review, search tracked and untracked files for each title:

```bash
git grep -nF --untracked -e "<title>" --
```

For prepared review, use `git grep -nF -e "<title>" <REVIEWED> --` and read matching files from the same Git tree. Remove the commit prefix from the cited path.

In either mode, verify that the hit comes from a test declaration.

Apply an AI semantic check **only** to titles grep missed. Count reworded titles, titles split across lines by a formatter and titles assembled from template strings as present.

Cite `path:line` for each semantic match. Count any match without that evidence as missing.

Classify every title as `found` (with its `path:line`) or `missing`.

For standalone review, list the tests the branch added that the plan never named:

```bash
~/unix-utils/configs/agents-cli/scripts/get-unplanned-tests.py <plan-path> --base <base-ref>
```

The script checks the entire plan even when `--tasks` limits the run. Tests listed under skipped tasks still count as planned.

For prepared review, read the coordinator's whole-branch result. The coordinator captures it once with `--reviewed <REVIEWED>` and `--diff <BASE_SHA-to-REVIEWED patch>`. Reuse the shared patch when its comparison starts at `<BASE_SHA>`.

**Exit 2** means a bad ref, an unreadable plan or a plan with no titles. Record the failure in the report and mark the entire run inconclusive.

Otherwise it prints a JSON array of `{path,line,title,gate}`.

Apply the same semantic check to each listed test. Remove tests that reword a planned title and cite the matching plan title for each.

Describe what each remaining test asserts in one line.

If the reviewer runs a vacuous-test review, include these tests. This skill defines no separate vacuous-test check.

The script matches exact text. Without a semantic check, a reworded title would count as an unplanned test.
