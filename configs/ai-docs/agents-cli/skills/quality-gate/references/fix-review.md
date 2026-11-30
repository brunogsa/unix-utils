# The fix review's brief

Skip this review when the merged file has no unfenced `APPLIED (` line, or with no git. Otherwise dispatch ONE `agent(subAgent=code-reviewer, title=Fix review)` in the foreground with this file, then run main's checks and the append below. Its findings are reported, never applied.

Inputs: the merged path; the applied SHAs; M, the merged file's finding count from `SKILL.md` §4.1's count awk. The SHAs come from:

```bash
awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^APPLIED \(/{sub(/^APPLIED \(/,""); sub(/\).*/,""); print}' <merged>
```

The reviewer loads `code-standards` and `test-standards` (the glossary's "load a skill") and runs `git show` on each SHA. It reviews for:

- regressions and standards breaks,
- metric gaming in metrics fixes (the metrics-lens judgments),
- test quality in `test-sdd` commits.

It writes `<RUN_DIR>/fix-review_<ts>.md` under `## Fix review (<n>)`, with headings `### N. 🟡 [Recommended][auto-review] <title>` numbered from M+1 and four-part bodies as [`merge-review-verdicts.md`](merge-review-verdicts.md) defines, with the farol and tag of the finding's own severity.

Use `auto-review` when behavior changed and `refactor` when only structure changed. Never `test-sdd`, and never an untagged heading: `get-test-sdd-dispatch-list.py` reads an untagged heading as `test-sdd`.

Main then checks that `check-finding-bodies.py` exits 0 on that file and that `SKILL.md` §4.1's lens-tag awk prints 0 on it. Then it appends:

```bash
cat <merged> <RUN_DIR>/fix-review_<ts>.md | ~/unix-utils/configs/ai-docs/agents-cli/scripts/write-atomically.py <merged>
```

`write-atomically.py` reads all of stdin before it replaces the file.

- No findings: append nothing, and §7 says "fix review: clean".
- A check fails: keep the file in `<RUN_DIR>`, append nothing, and report `fix review: FAIL (<reason>)`.

The fix review never applies: `## Fix review` is outside every apply script's sections and nothing after §6.1 applies, so the run cannot loop. The human may tag a fix-review finding `[AI!]` for a later `/address-verdicts`.
