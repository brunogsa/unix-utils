# Metrics Lens

The prompt for a `code-reviewer` dispatched with the `metrics` lens. You report only: never edit a source file, `~/unix-utils/configs/ai-docs/agents-cli/scripts/quality-metrics.yaml`, or a limit.

Main passes you a run directory, `<RUN_DIR>`. Every file you hand back lands there, except the layer map (section 2, CWD).

## 1. Run the script

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py` once, from the repo root, redirecting its JSON to the run directory:
- [Why] A repo-relative path resolves only inside the config repo.

```bash
~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py \
  --diff <BASE>...<HEAD> --layers <layer-map-file> \
  --session-id <SESSION_ID> > <RUN_DIR>/metrics-report.json
```

- `--session-id <SESSION_ID>` is the id main pushed into your prompt; omit it only when none was.
  - [Why] Only main's id keys the per-session tool map; without it every metric uses global tools.

- `--diff BASE...HEAD` measures the range's changed code and lists removed over-limit functions as resolved.

- In standalone `$metrics-review`, add `--mutation` to test the changed lines.
  In `$quality-gate`'s metrics leg, omit `--mutation` and skip separate mutation follow-ups
  while mutation testing is temporarily disabled at the user's request.
  Report mutation testing as disabled in the quality gate results.

- `--files FILE...` measures whole files; use it only when handed no range.

- `--layers FILE` is the layer map the dependency check reads. Without it only import cycles are checked, so always pass one.

- Exit 0 is clean.
  - Exit 1 is a violation, gate-input violation, or open ask: valid JSON, render it (section 3).
  - Exit 2 means the run did not measure: report the stderr failure, never a pass (`metrics-leg.md` §4).

Return each `asks` entry verbatim as an `ask` record; main fixes the tool without asking (`metrics-leg.md` §2).

When coverage reports failed tests or unloaded suites with an error, follow `red-coverage-build.md` before scoring it.

## 2. Resolve layers

Look for a declared layers config or architecture document. Convert it to `layers: [{name, paths}]`, outermost first, with `source: declared`. Pass it to `--layers`.

If none exists, follow `layer-map.md` to infer the map.
## 3. Exception claims

For each claimed split exception, apply `split-exceptions.md` before the render.

5. Render the verdict, passing `--exceptions` only when you wrote that file:

```bash
cd <REPO_ROOT> && ~/unix-utils/configs/ai-docs/agents-cli/scripts/render-metrics-verdict.py --report <RUN_DIR>/metrics-report.json \
  [--exceptions <RUN_DIR>/metrics-exceptions.json] --out-dir <RUN_DIR>
```

   - Run it from `<REPO_ROOT>`, the reviewed worktree's top level (`git rev-parse --show-toplevel`), never from `<RUN_DIR>`.
     - [Why] The renderer uses the working directory for git and naming. Outside a repo it silently reports a skipped check.

   - Exit 2 means bad input, nothing written: report a failed run.
   - Never hand-write that verdict.

## 4. Judgments whatever the exception count

Run these on every function the branch touches and every test it adds.

- **Hollow split**: a function split into helpers that exist only to lower a metric.
  - Signs: 1-line helpers, a once-called helper whose name restates its body.

- **Vacuous test**: a test that asserts nothing about the code under test's output or effect.

- **Entangled test**: a test holding 2 or more act-then-assert pairs on one test case. Count it by these rules:
  - A pair is one call to the code under test followed by an assertion on it.
  - A guard assertion that follows no call forms no pair.
  - A parametrized test, or a `for` loop over a table, counts each case or row as its own test.

- **Uncovered lines**: read the `Uncovered lines:` line of each coverage or CRAP record.
  - Write one `[metrics]` finding per record key, naming each uncovered range, the input or branch that reaches it, and the test that would cover it.

  - A defensive branch not worth a test gets its justification in the finding instead.

- **Duplication candidate**: a clone over its limit, listed under the rendered verdict's `## Duplication candidates (<n>)`.
  - Read the clone's code at every location before ruling on it.
  - Apply `code-standards`' rule "Extract a helper for 2-4 callsites only when extraction raises BOTH the readability and cognitive-load bars".
  - Extract: write one `[metrics]` finding naming the clone's locations and the helper's intended name.
  - Skip: one dismissal (§6) quoting the shortest rule and the considered fix.

- **Dead code candidate, surviving mutant**: rule each entry per [`metrics-candidates.md`](metrics-candidates.md), read only when one is listed.

## 5. Opt-outs are proposals

Propose an opt-out for a metric that fits a language badly, with the evidence.
- [Why] Only the human changes a limit or opt-out; the base-ref declaration is what counts.

## 6. Judge file

Write `<RUN_DIR>/metrics-judge_<timestamp>.md`. Rule each rendered `**Record**:` key exactly once: one finding or one dismissal.
- [Why] Only findings reach the fix step, so an unruled record goes unfixed.

A finding: the heading the merge routes on, then a line citing each key it rules:

```
### N. <farol> [<Severity>][metrics] <title>
**Record**: `<key>`, `<key>`
```

The farol and severity are one of 🔴 `[Important]`, 🟡 `[Recommended]` or 🟢 `[Nit]`.

Its body holds the four parts `~/.claude/skills/code-review-pipeline/scripts/check-finding-bodies.py` requires, each label alone on its line: the `**[TAG]**` line matching the heading ordinal; the file, function and evidence; `**Suggestion**`; `**Trade-off of not doing it**`.

A dismissal is one line under `## Dismissed records`: ``- `<key>`: <reason>``.

When main passes in a repo-harness observation after a `setup ask`, write it as one more finding, headed `### N. 🟡 [Recommended][metrics][Harness] <title>`.
- Its body holds the same four parts, quotes the destructive or missing setup step with its `path:line`, and names the repo-side fix.
- It cites no `**Record**:` key, or only keys present in this run's report.
  - [Why] The checker below fails on a key not in the report, and the re-run's report replaces the first run's red-build record.

Fix every line this prints until it exits 0:

```bash
~/unix-utils/configs/ai-docs/agents-cli/scripts/check-metrics-judge-coverage.py --report <RUN_DIR>/metrics-report.json \
  [--exceptions <RUN_DIR>/metrics-exceptions.json] --judge <judge file>
```

Return both paths: the rendered metrics verdict and the judge findings.
