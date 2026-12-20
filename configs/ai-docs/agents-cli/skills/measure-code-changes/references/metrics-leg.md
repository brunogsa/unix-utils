# Metrics Leg

Prepare once before dispatch. [Metrics-review](../../metrics-review/SKILL.md) workers reuse these inputs on retries.

## 1. Choose measurement scope

For source-only runs, follow [source-only execution](source-only.md).

For a quality gate, run `measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only`
with the shared heavy-command lock. Save JSON to `<RUN_DIR>/metrics-report.json`.
Coverage and CRAP read imported LCOV.

For a gate add `--mutation --gate-decision <ABS_JSON>`, using the coordinator's
private decision file, and `--mutation-ranking <ABS_JSON>` when supplied.
Standalone, untrusted and Low-risk runs skip mutation by policy. Trusted Medium
and High runs share one deadline covering forecasts, tests and cleanup (240 and
480 seconds respectively). An explicit `--mutation-budget` can only lower
the limit. The runner tries ranked files whose workload fits the remaining time.

Keep saved reports private outside the checkout (mode 0600). Pass a prior
report as `--reuse-report <ABS_JSON>` with current arguments. The metrics
command validates reuse and measures afresh on mismatch. Save stdout to a
different private file.

An exit 2 for invalid gate input fails the gate before ordinary unavailable-metric
handling. Return stderr to the coordinator for input correction.

Report policy skips from `mutation_skip_reason` separately from budget-excluded
ranges in `mutants_not_run`, with their reason and estimate when available.
Budget skips are advisory and leave measurement incomplete. Preserve survivors,
tool failures and required coverage failures as separate outcomes.

Report `omitted_measurements` separately from findings. [Proof review](../../proof-review/SKILL.md) owns test, lint and build execution. Skip the inspector and test setup.

## 1a. Inspect standalone tools

Main dispatches the read-only Explore inspector only when `/tmp/quality-metrics_<session id>.json` has no entry for this repository and base. Supply [the inspector prompt](metrics-tool-inspector.md) and the base ref.

- Double-check its report before acting: open each cited `<path>:<line>` at the base ref and confirm the quoted text is there.

- Main commits verified detector edits to `quality-metrics-detectors.yaml`. Opt-outs and limits in `quality-metrics.yaml` stay proposals for the human.

- Write each committed detector edit to `<RUN_DIR>/detector-edits.md` as a four-part finding the merge agent takes as a source: `### N. [Done]🟡 [Recommended][metrics] <title>`, naming the commit SHA.

- Give the leg the checked report in its prompt, so its judge findings can cite it.

## 1b. Measure the standalone checkout

For a trusted local run, resolve layers from the declared architecture or infer them from the base with [layer-map.md](layer-map.md). Keep the map in the run directory. Pass it to `--layers` when it carries at least two layers.

Run the shipped measurement script against the real checkout. It can preserve gitignored installed dependencies when it creates its own clean tree. Use the exact pinned range.

```sh
~/unix-utils/configs/ai-docs/agents-cli/scripts/measure-quality-metrics.py \
  --diff <BASE>...<REVIEWED> --layers <LAYER_MAP> \
  --session-id <SESSION_ID> > <RUN_DIR>/metrics-report.json
```

Omit unavailable optional arguments. Outside Git use `--files FILE...` and omit `--diff`.

Take the shared heavy-command lock. Exit 0 or 1 yields JSON for the judge. Other
exit 2 outcomes mean unmeasured. Retain stderr and failure status.

Read the report's `asks` before any judgment. When its coverage source is red, follow [coverage build diagnosis](red-coverage-build.md). Resolve tool and setup failures during preparation. A new invocation is justified when its tool or fixture state changes. Keep the original failed result visible beside the replacement.

## Change coupling

Run this once for the same base and reviewed SHA, including PR mode. The shipped script reads Git history and source attributes. It does not invoke project tools.

```sh
python3 <MEASURE_CODE_CHANGES>/scripts/find-change-coupling.py \
  --repo <REPO_ROOT> --base <BASE> --head <REVIEWED>
```

Save stdout, stderr and the exit status as preparation artifacts. Each finding names a missing file and its co-change counts. Report these as advisory observations only.

- Exit 0 reports findings or `no findings`.

- Exit 3 reports `change coupling: no usable Git history`.

- Any other failure reports `change coupling: FAIL (<stderr>)`.

- Without Git, report `change coupling: unavailable outside Git` without invoking the script.

## PR dependency graph

Run once for the pinned range from the repo root. Mermaid shows changed JS/TS files,
their direct importers and imports, with cycle and layer-breaking edges in red.

```sh
~/unix-utils/configs/ai-docs/agents-cli/scripts/render-pr-dependency-graph.py \
  --range <BASE>..<REVIEWED> --layers <LAYER_MAP> > <RUN_DIR>/pr-dependency-graph.mmd
```

Omit `--layers` without a layer map. Save stderr and the exit status beside the graph.

- Exit 0 reports the graph path.

- Exit 3 reports `PR dependency graph: no dependency edge`.

- Exit 1 reports `PR dependency graph: FAIL (<stderr>)`. A graph over 500 edges is refused, never cut down.

Return the numeric-report path or unavailability reason, layer-map path if produced, the coupling output and status, and the dependency graph path or status. Every judge consumes this same bundle.

## 2. Tooling asks

Read each tooling `ask` record for its `tool`, `metric` and `reason`. Missing or crashed tools and files with no language declaration all produce asks.

Main resolves standalone tooling asks during preparation. It finds the cause, fixes the tool, and refreshes affected measurements before dispatching the judge.

- A fix that fails is investigated again, never turned into a question.

- A file with no language entry gets a proposed entry for the human to apply, since main never edits `quality-metrics.yaml`.

- With no human present, the report carries the proposed entry and the metric reads `not measured: no language entry`, which scores as failing.

- **defer**: only when the user explicitly said to defer that tool. The leg then scores the metric as failing and the batch completes:
  - coverage and CRAP read `pessimistic, tooling deferred` at 0%,
  - a file with no language entry reads `not measured: no language entry`,
  - both score as failing in the report, never neutral and never passing.

- Before measurement resumes, main records a deferral with `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`.

  - Copy `tool` verbatim from the ask, because the map matches it by exact string. Usage is in the script's header.

## 2a. Skipped test setup

A skipped `pre<script>` hook can leave a coverage source red. Main records the setup ask during preparation and follows [skipped-test-setup.md](skipped-test-setup.md) when the checkout is trusted.

## 3. No git

Standalone `/metrics-review` can measure the files the session edited outside a Git worktree. Skip base-ref resolution for this run.

The rendered metrics verdict states which checks it skipped, including removed code and reads from the base ref.

