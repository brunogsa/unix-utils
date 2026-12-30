# Metrics Leg

Prepare inputs once before dispatch. [Metrics-review](../../../skills/metrics-review/SKILL.md) workers reuse them on retries.

## 1. Choose measurement scope

For source-only runs, follow [source-only execution](source-only.md).

For a quality gate, run `measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only` with the shared heavy-command lock. Save JSON to `<RUN_DIR>/metrics-report.json`.

Import LCOV for coverage and CRAP, which combines complexity and coverage.

For a gate, add `--mutation --gate-decision <ABS_JSON>` with the coordinator's private decision file and `--mutation-ranking <ABS_JSON>` when supplied.

Policy skips mutation testing for standalone, untrusted and Low-risk runs. Trusted runs share one deadline across estimates, tests and cleanup. Medium runs get 240 seconds and High runs get 480 seconds.

An explicit `--mutation-budget` can only lower the limit. The runner tries ranked files whose estimated work fits the remaining time.

Keep saved reports private outside the checkout with mode 0600. Pass a prior report as `--reuse-report <ABS_JSON>` with the current arguments.

The command checks report compatibility and remeasures as needed. Save stdout to a separate private file.

On exit 2 for invalid gate input, fail the gate immediately. Return stderr to the coordinator for correction.

Report checks skipped by policy in `mutation_skip_reason` separately from ranges skipped for lack of time in `mutants_not_run`. Include reasons and estimates when available.

Budget skips are advisory and leave measurement incomplete. Report surviving mutants, tool failures and required coverage failures separately.

Report `omitted_measurements` separately from findings. [Proof review](../../../skills/proof-review/SKILL.md) runs tests, lint checks and builds. Skip the inspector and test setup.

## 1a. Inspect standalone tools

The main session assigns the read-only Explore inspector only when `/tmp/quality-metrics_<session id>.json` has no entry for this repository and base. Supply [the inspector prompt](metrics-tool-inspector.md) and the base ref.

- Verify each quote at its cited `<path>:<line>` at the base ref before acting.

- Report verified gaps with evidence. Only the main session can commit `quality-metrics-detectors.yaml` during an explicitly requested trusted repair run.

- Leave opt-outs and limits in `quality-metrics.yaml` to the human.

- Record each committed detector edit in `<RUN_DIR>/detector-edits.md` as a four-part finding for the merge agent. Use `### N. [Done]🟡 [Recommended][metrics] <title>` and name the commit SHA.

- Include the verified report in the prompt for reviewers to cite.

## 1b. Measure the standalone checkout

For a trusted local run, use the declared architecture or infer layers from the base with [layer-map.md](layer-map.md).

Keep the map in the run directory. Pass it to `--layers` when it contains at least two layers.

Run the shipped script on the real checkout for the exact commit range. Its clean tree can then retain Git-ignored dependencies.

```sh
~/unix-utils/configs/agents-cli/scripts/measure-quality-metrics.py \
  --diff <BASE>...<REVIEWED> --layers <LAYER_MAP> \
  --session-id <SESSION_ID> > <RUN_DIR>/metrics-report.json
```

Omit unavailable optional arguments. Outside Git use `--files FILE...` and omit `--diff`.

Take the shared heavy-command lock. Exit 0 or 1 produces JSON for the reviewer. Other exit 2 outcomes mean measurement was unavailable. Keep stderr and the failure status.

Read the report’s `asks` before judging. If the coverage build failed, follow [coverage build diagnosis](red-coverage-build.md). Resolve tool and setup failures during preparation.

Rerun when the tool or fixture state changes. Keep the original failed result visible beside the replacement.

## Change coupling

Run once per base and reviewed SHA, including PR mode. The script reads Git history and source attributes without invoking project tools.

```sh
python3 ~/unix-utils/configs/agents-cli/internal-skills/measure-code-changes/scripts/find-change-coupling.py \
  --repo <REPO_ROOT> --base <BASE> --head <REVIEWED>
```

Save stdout, stderr and exit status. Each advisory finding names an omitted file and counts how often the files changed together.

- Exit 0 reports findings or `no findings`.

- Exit 3 reports `change coupling: no usable Git history`.

- Any other failure reports `change coupling: FAIL (<stderr>)`.

- Without Git, report `change coupling: unavailable outside Git` without invoking the script.

## PR dependency graph

Run once from the repo root for the exact commit range. Mermaid shows changed JS/TS files, their direct imports and the files that import them.

Red lines mark cycles and imports that break layer rules.

```sh
~/unix-utils/configs/agents-cli/scripts/render-pr-dependency-graph.py \
  --range <BASE>..<REVIEWED> --layers <LAYER_MAP> > <RUN_DIR>/pr-dependency-graph.mmd
```

Omit `--layers` without a layer map. Save stderr and the exit status beside the graph.

- Exit 0 reports the graph path.

- Exit 3 reports `PR dependency graph: no dependency edge`.

- Exit 1 reports `PR dependency graph: FAIL (<stderr>)`. A graph over 500 edges is refused, never cut down.

Give every reviewer the same results. Include the numeric report path or why it is unavailable, any layer map path, coupling output and status, and the dependency graph path or status.

## 2. Tooling asks

Read each tooling `ask` record for its `tool`, `metric` and `reason`. Missing or crashed tools and files with no language declaration all produce asks.

Before standalone review, the main session investigates and fixes each tool problem and repeats affected measurements.

- If a fix fails, investigate again. Never turn the failure into a question.

- If a file lacks a language entry, propose one for the human to apply. The main session never edits `quality-metrics.yaml`.

- With no human present, the report carries the proposed entry and the metric reads `not measured: no language entry`, which scores as failing.

- **defer** only when the user explicitly asks to defer that tool. Mark the metric as failing and finish the batch.
  - coverage and CRAP read `pessimistic, tooling deferred` at 0%,
  - a file with no language entry reads `not measured: no language entry`,
  - both score as failing in the report, never neutral and never passing.

- Before measurement resumes, the main session records a deferral with `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`.

  - Copy `tool` exactly from the ask. Matching is literal. See the script header for usage.

## 2a. Skipped test setup

Skipping a `pre<script>` hook can cause a coverage build to fail. The main session records the setup request during preparation and follows [skipped-test-setup.md](skipped-test-setup.md) when the checkout is trusted.

## 3. No git

Standalone `/metrics-review` can measure the files the session edited outside a Git worktree. Skip base-ref resolution for this run.

The rendered metrics verdict states which checks it skipped, including removed code and reads from the base ref.

