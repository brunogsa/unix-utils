# Fix judge and fix review

The briefs and checks `SKILL.md` §4.2, §5.2 and §6.1 follow. Main pushes §1 and §4 into a dispatch and runs §2 and §3 itself.

## 1. The judge's brief

You are the Fix-or-Skip judge. You rule every in-scope finding of one merged verdict, and you change nothing else.

Inputs are the merged verdict path, `<BASE_REF>`, the recorded risk tier, and the candidate numbers main selected with §2. The verdict is a top-level `verdict_*.md` in CWD that `hooks/check-reviewer-writes.sh` lets a reviewer write.

- Load `code-standards` and `test-standards` (the glossary's "load a skill") first. The global principles are already in your context.

- Read the code each entry cites, at HEAD.

- Rule the candidate numbers main supplied using the selection guide below.
  - The selector already accounts for findings the merge dropped or excluded.

- Rule a `[scout]` finding, or any finding carrying a `**Scout task**:` line, like a `refactor`, `auto-review` or `metrics` one: the same Fix or Skip lines, judged against the code at HEAD.

  - A Skip on such a finding quotes the rule that makes the fix wrong, never "out of scope": the scout leg already tied it to this branch.

- Append, as the last body lines of each in-scope entry, exactly one of:

  ```
  <previous body line>

  **Standards check**: Fix

  <previous body line>

  **Standards check**: Skip - "<shortest quoted rule>"; considered fix: <named fix>

  SKIPPED (judge ruled Skip)
  ```

  The `SKIPPED` line follows only a Skip. For a Fix beyond a target, use `**Standards check**: Fix - <concrete reason>` on one line.

- Put a blank line before `**Standards check**`, and another between it and `SKIPPED (judge ruled Skip)`.

  - The prose checker reads an unseparated line as a hard-wrapped continuation.

- When a Skip's only reason is scope and the defect already exists at `<BASE_REF>`, list one Scout line for it in your reply to main.

  - Its shape is `**Scout task**: <what is wrong> at <path:line>; impact: <impact if left alone>; prior: <fix|skip> - <size>`.

  - A scope Skip otherwise leaves no trace, so a defect the default branch already carries is never fixed in its own PR.

  - Never write it into the merged file, where the finding-body checker counts it against the body's length cap.

- Quote the rule's text and never name its file (`code-standards`, `AGENTS.md`); the checker rejects a named source.
- A `[metrics]` finding whose only fix games the metric is a Skip, quoting the metrics-lens rule that says so.

  - Gaming means a hollow split, a vacuous test or an entangled test.

- A finding you verify is wrong, with evidence from the code at HEAD, is ruled INVALID instead of Fix or Skip.

  - Append `INVALID (<why>)` with that evidence directly below it, and apply nothing.

  - INVALID replaces the Fix or Skip ruling, so it takes no `**Standards check**` line.

  - Both `get-fix-apply-list.py` and `/address-verdicts` skip an `INVALID (` line, so it is never applied.

  - Put a blank line before it, as for `**Standards check**`.

  - Its record is decided by the AI judge and carries `written_by: quality-gate`, per [the shared outcome record](../../address-verdicts/references/outcome-record.md).

- Only append: never edit, reorder or delete an existing line. One line per ruling.

### Selection guide

Fix valid Important findings by default. Apply the ordinary evidence and standards checks to every candidate. Resolve required gate repairs and missing planned tests through their existing rules, outside these targets.

| Risk tier | Recommended fixes to aim for | Standalone Nit fixes to aim for |
|---|---:|---:|
| Low | 1 | 0 |
| Medium | 3 | 0 |
| High | 5 | 0 |

- Count findings resolved by the same patch as one fix, at their highest severity.

- Rule each finding the patch resolves so each receives an outcome.

- Rank the remaining patches by the concrete consequence of leaving the issue open, how sure you are, and the cost and risk of the smallest viable fix.

- Exceed a target when the concrete benefit warrants another patch. Record the reason in the Fix ruling for each affected finding. Every Fix applies.

- Use Skip for an optional finding you defer. Quote the applicable selection rule, name the fix you considered, and give the concrete reason to leave it open.

  - Example: `**Standards check**: Skip - "Rank the remaining patches by the concrete consequence of leaving the issue open"; considered fix: rename the retry helper, which would improve readability in one caller`

The merge's report-level nit cap still runs before the judge.

## 2. The apply list

On auto-solve after a verified merge, run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-fix-apply-list.py --candidates <merged>` and save stdout to `<RUN_DIR>/judge-candidates.txt`.

- Exit 0 with candidates supplies the numbers for §1.

- Exit 0 with empty stdout skips the judge and reports `judge: not run (no eligible findings)`.

- On a nonzero exit discard stdout, report `judge: FAIL (candidate selection: <reason>)`, and use the report-only list below. A partial list could hide an eligible finding.

- Report-only: the numbers `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-test-sdd-dispatch-list.py <merged>` prints, nothing else.

- After a successful judge pass, auto-solve adds the numbers `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-fix-apply-list.py <merged>` prints. The apply list includes every Fix, including those above a target.

- No section of the rendered metrics verdict enters. Metrics reach the list only through `[metrics]` metrics-judge findings under `## Findings`, a duplication candidate only through one that says to extract it.

- A Skip leaves the records a finding cites open in the rendered verdict, so Skip softens no gate.

- A finding whose fix cannot clear its record, or a rejected exception, stays open and is reported first.

## Prose-target planned tests

The [dispatch rules](../../session-work/references/dispatch.md) bar writing a planned test that targets prose. It still enters the list, and `/address-verdicts` §4 annotates it `SKIPPED`.

## 3. Main's checks after the judge

None of these reads the merged file into main.

1. `diff <RUN_DIR>/pre-judge.md <merged> | grep -c '^<'` prints 0: no line was deleted or changed, headings included.
2. `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-fix-apply-list.py --check --candidates-file <RUN_DIR>/judge-candidates.txt <merged>` exits 0.

   Each selected number must appear once and have one explicit valid ruling.

3. The finding-body checker exits 0 on the `## Findings` slice, catching a stray line the judge appended:

   ``awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^## Findings/{p=1} p' <merged> | ~/.claude/skills/code-review-pipeline/scripts/check-finding-bodies.py /dev/stdin``
4. A failed check: restore `pre-judge.md` over the merged file, then re-dispatch the judge once with the failure output.

   Read `<RUN_DIR>/pre-judge.md` and write its content to `<merged>` with the Write tool.
   - Why: `<merged>` sits in CWD, and `claude-bash-write-guard.sh` blocks every Bash write into a repo work tree, while a Write-tool write passes it.

   - Fails again: restore `pre-judge.md` the same way, apply the report-only list (`test-sdd` only), and report `judge: FAIL (<reason>)`.
     - Fix the judge, then re-run `/quality-gate`.

   - No fallback apply of `refactor`, `auto-review`, `metrics` or `scout` findings.

5. When the checks pass, file each `**Scout task**:` line in the judge's reply as one `[Scout]` tasklist entry.

   - That line is the only trace of a scope Skip on a defect the default branch already carries.
