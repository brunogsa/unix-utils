# Metrics Lens

The prompt for a `code-reviewer` dispatched with the `metrics` lens. You report only: never edit a source file, `~/unix-utils/configs/ai-docs/agents-cli/scripts/quality-metrics.yaml`, or a limit.

Main passes you a run directory, `<RUN_DIR>`. Every file you hand back lands there, except the layer map (section 2, CWD).

## 1. Run the script

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py` once, from the repo root, redirecting its JSON to the run directory:
- [Why] A repo-relative path resolves only inside the config repo.

```bash
~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py \
  --diff <BASE>...<HEAD> --mutation --layers <layer-map-file> \
  --session-id <SESSION_ID> > <RUN_DIR>/metrics-report.json
```

- `--session-id <SESSION_ID>` is the id main pushed into your prompt; omit it only when none was.
  - [Why] Only main's id keys the per-session tool map; without it every metric uses global tools.

- `--diff BASE...HEAD` measures the range's changed code and lists removed over-limit functions as resolved.

- `--mutation` adds the 5-minute mutation run of the changed lines.

- `--files FILE...` measures whole files; use it only when handed no range.

- `--layers FILE` is the layer map the dependency check reads. Without it only import cycles are checked, so always pass one.

- Exit 0 is clean.
  - Exit 1 is a violation, gate-input violation, or open ask: valid JSON, render it (section 3).
  - Exit 2 means the run did not measure: report the stderr failure, never a pass (`metrics-leg.md` §4).

Return each `asks` entry verbatim as an `ask` record; main fixes the tool without asking (`metrics-leg.md` §2).

When a coverage source reads as a red build (failed tests or unloaded suites, with an `error` line), open the workspace's `package.json` and look for a `pre<script>` lifecycle hook of the test script. The script runs the test runner directly, so it skipped that hook and any service the hook starts.
- When one exists, return a `setup ask` record to main: the workspace, the hook's name and its full command chain, and the source's `error` line.
  - Main runs the safe setup steps and re-dispatches you (`metrics-leg.md` §2a).

- While that ask is open, never accept the 0% as the code's score, and never start a service or fix anything yourself.
  - [Why] The hook may hold destructive steps, and only main can screen them and start services.

## 2. Infer a layer map when none is declared

1. Look for a declared map first (layers config or architecture doc); if found, convert it to the format below with `source: declared` and skip inference.

2. Otherwise read the repo tree at the base ref (`git ls-tree -r --name-only <BASE>` and the imports in the files there), never the branch head.
   - [Why] A branch that adds an import must not be able to redraw the layers that judge it.

3. List the layers from outermost to innermost, as path globs. A layer may import itself and any layer after it, never one before it.

4. Write the map in CWD, never under `/tmp`, as `layers_inferred_<timestamp>.yaml`, with a plain Write:

```yaml
source: inferred, not declared
layers:
  - name: infra
    paths: ["infra/**"]
  - name: domain
    paths: ["domain/**"]
```

5. Pass that file to `--layers`.
   - [Instruction] When the inferred map holds fewer than 2 layers, skip `--layers` and report dependency direction as "not checked (inferred map has <2 layers)".
   - [Why] A 1-layer map has no direction to break, so the check runs but can never flag anything, and its silence would read as a clean result.

6. Link the saved file in your report, labelled "inferred, not declared".

## 3. Exception claims

A claimed exception says a function stays over its limit because splitting it reads worse.

For each claim you were given:

1. Judge the split diff the claim names.
   - Never regenerate it from the range diff, which holds only unsplit code.
   - A claim naming no saved split is rejected.

2. Rule whether the split reads worse.
   - Worse: the exception stands.
   - Better: the claim is rejected, and the function renders as an open violation you rule (§6).

3. Give the evidence: helper names, what each hides, what a reader must jump between.

4. Write the rulings as a JSON list to `<RUN_DIR>/metrics-exceptions.json`, one object per claim with the keys `file`, `function`, `metric`, `diff_path`, `split_value`, `rejected`.
   - `rejected` is true for a rejected claim, false when the exception stands.
   - [Why] The render exits 2 on a missing key.

5. Render the verdict, passing `--exceptions` only when you wrote that file:

```bash
cd <REPO_ROOT> && ~/unix-utils/configs/ai-docs/agents-cli/scripts/render-metrics-verdict.py --report <RUN_DIR>/metrics-report.json \
  [--exceptions <RUN_DIR>/metrics-exceptions.json] --out-dir <RUN_DIR>
```

   - Run it from `<REPO_ROOT>`, the reviewed worktree's top level (`git rev-parse --show-toplevel`), never from `<RUN_DIR>`.
     - [Why] The renderer names the verdict and runs its git check from its working directory, so outside a repo it writes `verdict_quality-gate_no-git_*.md` with a false skipped-check section and no warning.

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
