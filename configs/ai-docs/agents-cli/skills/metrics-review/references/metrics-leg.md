# Metrics Leg

The coordinator prepares these inputs before dispatch. The review worker follows [the metrics lens](metrics-lens.md) and reads the same inputs on a retry.

## 1. Choose measurement scope

For a PR review, pass `not measured: PR checkout execution disabled` with the diff and coupling result. Skip the inspector, layer inference, setup hooks and numeric measurement.

For a local quality gate, run `measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only` once with the shared heavy-command lock. Save JSON to `<RUN_DIR>/metrics-report.json`. This measures size and function structure. Report the script's `omitted_measurements` separately from its findings. [Proof review](../../proof-review/SKILL.md) owns repository checks. Skip the inspector, layer inference and test setup.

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

Omit unavailable optional arguments. In trusted Git runs add `--mutation`. Outside Git use `--files FILE...` and omit `--diff`.

Take the shared heavy-command lock while measuring. Exit 0 or 1 yields JSON for the judge. Exit 2 means unmeasured. Retain stderr and the failure status in either numeric mode.

Read the report's `asks` before any judgment. When its coverage source is red, follow [coverage build diagnosis](red-coverage-build.md). Resolve tool and setup failures during preparation. A new invocation is justified when its tool or fixture state changes. Keep the original failed result visible beside the replacement.

## Change coupling

Run this once for the same base and reviewed SHA, including PR mode. The shipped script reads Git history and source attributes. It does not invoke project tools.

```sh
python3 <METRICS_REVIEW>/scripts/find-change-coupling.py \
  --repo <REPO_ROOT> --base <BASE> --head <REVIEWED>
```

Save stdout, stderr and the exit status as preparation artifacts. Each finding names a missing file and its co-change counts. Report these as advisory observations only.

- Exit 0 reports findings or `no findings`.

- Exit 3 reports `change coupling: no usable Git history`.

- Any other failure reports `change coupling: FAIL (<stderr>)`.

- Without Git, report `change coupling: unavailable outside Git` without invoking the script.

Return the numeric-report path or unavailability reason, layer-map path if produced, and the coupling output and status. Every judge consumes this same bundle.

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

## 4. A failed leg

An exit 2 from numeric measurement fails that measurement. Retain the failure while judging static performance and reporting coupling. Missing verdict files, an exit 2 from the renderer, or a failed judge coverage check require one retry of judgment against the same inputs. Persistent judge failure fails the leg.

For PR mode, check that both the static verdict and judge files exist and that the verdict records numerical unavailability. The record-coverage checker applies only when an actual numeric report exists.

Merge the other legs with k = 0 and report `metrics: FAIL - leg failed (<reason>)` in §7.

## 5. Entry numbers

The rendered verdict lists every raw record (open and gate-input violations, duplication, dead code, mutants, coverage sources) as an unnumbered `- ` bullet. Only `## Deferred metrics`, `## Tooling asks (<n>)` and `## Exceptions (<n>)` keep numbered `### N.` entries.

Only `[metrics]` judge findings under `## Findings` enter quality-gate's [triage and marker selection](../../quality-gate/references/fix-judge.md#select-candidates).
- [Why] A raw record reaches the fix step only through the finding that cites its key, so the judge's ruling is never bypassed.

In the merged file only the tooling problems, from `tooling_metrics_*.md`, come first, and their numbered entries keep numbers 1 to k, and each judge finding is numbered from k+1.
