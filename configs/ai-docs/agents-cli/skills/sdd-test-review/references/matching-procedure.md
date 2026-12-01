
## 5. The matching procedure (pushed into the dispatch)

Iterate exactly the task-ids handed over - never every `### N.` heading in the plan, which may list tasks this run was told to skip.

For each id `<N>`, first check that task's plan entry for a `**DECISION:** Skip planned-test check because <reason>` marker.

- **Present** → skip the task entirely and report it as opted out, quoting the stated reason.
  - Reserved for a task whose deliverable has no runtime to test against, such as a prompt-markdown skill or an agent file.

- **Absent** → extract that task's planned-test titles:

```bash
~/.claude/skills/spec-driven-development/scripts/extract-planned-tests-for-task.sh <plan-path> <N>
```

The script auto-detects the plan's Test Design form: today's plans annotate `it()` titles with a trailing `// AC-N T<task-N>` comment, and the script filters to the titles carrying this task's token.

A legacy plan whose Test Design has no annotated `it()` at all falls back to that task's own `**Tests (planned)**:` bullet list, still accepted for older plans.

Handle its exit codes exactly this way - never fall back to inline AI judgment on a parse failure:

- **Exit 2** (usage / parse error) → record the failure in the report and mark the whole run inconclusive.
- **Exit 1** (plan malformed - missing `### N.` heading, or, on a legacy plan, missing `**Tests (planned)**:` bullet) → same treatment; the plan must be fixed before a re-run means anything.

- **Exit 0, empty stdout** → no annotated `it()` carries this task's token, or, on a legacy plan, the task declared `**Tests (planned)**: N/A`.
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
