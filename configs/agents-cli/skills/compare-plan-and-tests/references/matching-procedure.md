
## 5. The matching procedure (pushed into the dispatch)

Check only the task IDs the caller supplied. Other `### N.` headings may describe tasks outside this run.

For each id `<N>`, first check that task's plan entry for a `**DECISION:** Skip planned-test check because <reason>` marker.

- **Present** → skip the task entirely and report it as opted out, quoting the stated reason.
  - Only tasks that produce nothing you can run and test may use this marker. Examples include skills made of Markdown prompts and agent files.

- **Absent** → extract the test titles the plan lists for that task.

Call [read-plan-tasks](../../read-plan-tasks/SKILL.md) with operation `planned-tests PLAN N`.

The script reads the `Automated tests` details block of every criterion. Each individual test entry ends with a task tag such as `// T4`. It prints titles tagged for this task.

Use the following exit codes. Never substitute AI judgment for a failed parse.

- **Exit 2** (usage / parse error) → record the failure in the report and mark the whole run inconclusive.
- **Exit 1** means a missing `### N.` heading or a test entry without a task tag. Report the failure and mark the run inconclusive. A rerun requires a corrected plan.

- **Exit 0, empty stdout** → no test entry carries this task’s tag. This can happen when a review verifies the task.
  - Include the task in the N/A list and omit it from findings.

- **Exit 0, non-empty stdout** → use the returned titles in the grep search.

For a standalone review, search tracked and untracked files for each title.

```bash
git grep -nF --untracked -e "<title>" --
```

For prepared review, use `git grep -nF -e "<title>" <REVIEWED> --` and read matching files from the same Git tree. Remove the commit prefix from the cited path.

In either mode, verify that the hit comes from a test declaration.

Have AI compare titles by meaning **only** when grep missed them. Count reworded titles, titles split across lines by a formatter and titles assembled from template strings as present.

Cite `path:line` for each match by meaning. Count any match without that evidence as missing.

Classify every title as `found` (with its `path:line`) or `missing`.

For a standalone review, list the tests the branch added that the plan never named.

```bash
~/unix-utils/configs/agents-cli/scripts/get-unplanned-tests.py <plan-path> --base <base-ref>
```

The script checks the entire plan even when `--tasks` limits the run. Tests listed under skipped tasks still count as planned.

For a prepared review, read the coordinator’s result for the whole branch.

The coordinator captures it once with `--reviewed <REVIEWED>` and `--diff <BASE_SHA-to-REVIEWED patch>`. Reuse the shared patch when its comparison starts at `<BASE_SHA>`.

**Exit 2** means a bad ref, an unreadable plan or a plan with no titles. Record the failure in the report and mark the entire run inconclusive.

Otherwise it prints a JSON array of `{path,line,title,gate}`.

Compare each listed test with the plan by meaning. Remove tests that reword a planned title and cite the matching plan title for each.

Describe what each remaining test asserts in one line.

If the reviewer checks for tests that assert nothing meaningful, include these tests. This skill adds no separate check for that problem.

The script matches exact text. Without comparing meanings, a reworded title would count as an unplanned test.
