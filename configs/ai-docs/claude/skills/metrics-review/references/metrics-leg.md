# Metrics Leg

What main does around the metrics lens that the `metrics-review` skill dispatches, standalone or from `/quality-gate` §3. The leg's own prompt is [`metrics-lens.md`](metrics-lens.md); this file covers only the steps a subagent cannot take.

## 1. Inspector

Main dispatches the read-only inspector before the leg, never the leg itself.
- Reason: the leg is a `code-reviewer` that never spawns a nested reviewer, so the dispatch has to come from main.

`metrics-lens.md` names no inspector trigger, so the one trigger is the per-session tool map: dispatch only when `/tmp/quality-metrics_<session id>.json` has no entry for this repo and base ref (`quality_metrics/tool_map.py` builds it).

- Dispatch `agent(subAgent=Explore, title=Metrics tool inspector)` with [`metrics-tool-inspector.md`](metrics-tool-inspector.md) and `<BASE_REF>` pushed in.

- Double-check its report before acting: open each cited `<path>:<line>` at the base ref and confirm the quoted text is there.

- A tool it reports that no detector matches becomes a detector edit in `quality-metrics-detectors.yaml`, which main commits in the global config repo.
  - Main never edits `quality-metrics.yaml`: opt-outs and limits stay proposals the human rules on.

- Write each committed detector edit to `<RUN_DIR>/detector-edits.md` as a four-part finding the merge agent takes as a source: `### N. [Done]🟡 [Recommended][metrics] <title>`, naming the commit SHA.

- Give the leg the checked report in its prompt, so its judge findings can cite it.

## 2. Tooling asks

A subagent never asks the human. The leg returns each tooling problem as an `ask` record (`tooling_ask` in `quality_metrics/failures.py`): the `tool`, its `metric`, the `reason`, and `choices` of `fix now` and `defer`. A missing or crashed global tool and a changed code file whose language has no declaration entry both arrive this way.

Every mode works the same way, whether or not a human is present (a `--report-only` or `--auto` flag, or a non-cli `CLAUDE_CODE_ENTRYPOINT`): main never asks fix-or-defer. It finds the cause, fixes the tool (or dispatches the fix), then re-runs or re-dispatches the leg.
- The leg resumes only after the fixed tool runs, and the metric then reports its measured value.

- A fix that fails is investigated again, never turned into a question.

- A file with no language entry gets a proposed entry for the human to apply, since main never edits `quality-metrics.yaml`.

- With no human present, the report carries the proposed entry and the metric reads `not measured: no language entry`, which scores as failing.

- **defer**: only when the user explicitly said to defer that tool. The leg then scores the metric as failing and the batch completes:
  - coverage and CRAP read `pessimistic, tooling deferred` at 0%,
  - a file with no language entry reads `not measured: no language entry`,
  - both score as failing in the report, never neutral and never passing.

- Before the leg re-runs, main records a deferral with `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`.

  - Copy `tool` verbatim from the ask, because the map matches it by exact string. Usage is in the script's header.

## 2a. Skipped test setup

The script runs each workspace's test runner directly, so it skips npm/yarn lifecycle hooks such as `pretest`. When the tests need a service that hook starts, every test fails and the coverage source reads as a red build at 0%, a false score.

The leg returns this as a `setup ask` record: the workspace, the `pre<script>` hook's name and its full command chain, and the source's `error` line. Main handles it, since a subagent never starts services and never asks.
- [Why] Running the hook as is can be destructive: a cleanup step such as `docker volume prune -f` deletes other projects' volumes too.

1. Expand the hook's chain recursively, through each `yarn <x>` and `npm run <x>` it calls.

2. Check first whether each service is already running (for example `docker compose ps`), and start only what is not.

3. Run only the safe steps: a service start (for example `docker compose up -d <service>`) and the wait or health-check steps.
   - Wrap each heavy step as `check-machine-headroom.py --wait && <cmd>`, never with `;`, which starts the command even on a NO-GO.

4. Skip every step that deletes state - `prune`, `down`, `--volumes`, `rm`, `clean` - and any command that reaches resources outside the workspace's own compose project. Record each skipped step.

5. Re-dispatch the lens, so the script itself re-measures with the services up.
   - Never run the test runner by hand, and never substitute a figure the script did not produce.
   - [Why] The gate measures main's own branch, so only the script's own figure is one main cannot shape.

6. Tear down, at the end, only what main started, scoped to that compose project, never with a global prune.

7. If the source still reads as a red build, the coverage scores 0% as a red build, with the reason naming the service or step - never `not measured`.

8. Pass a repo-harness observation into the re-dispatched lens prompt, so the lens writes it into the judge file as a `[Harness]` finding (`metrics-lens.md` §6).
   - It quotes the destructive or missing setup step with its `path:line`, and names the repo-side fix.
   - Pass it whenever the skipped hook had to be worked around, even when the re-run measures fine.
   - [Why] Main's workaround fixes one run; only the repo-side fix makes the next run measure without it.
   - [Example] A `pretest` of `yarn localstack:clean && yarn localstack:up && yarn localstack:wait`, where `localstack:clean` runs `docker volume prune -f`.
   - [Example] Repo-side fixes: split a non-destructive `pretest` from the cleanup, or scope the cleanup to the project's own volumes.

## 3. No git

When no git repo encloses CWD (`git rev-parse --is-inside-work-tree` fails), skip base-ref resolution. Dispatch only the metrics lens, since the other `/quality-gate` legs diff against a base.

The scout leg is not dispatched either, since it needs `git diff`, and `/quality-gate` §7 reports `scout leg: not run (no git)`.

The rendered metrics verdict states which checks it skipped (the removed-code check and base-ref reads), and a `/quality-gate` caller's merged file is `verdict_quality-gate_no-git_<ts>.md`.

## 4. A failed leg

Each of these, still there after one re-dispatch, is not a clean run:
- an exit 2 from the script or the verdict render;
- no rendered file;
- a non-zero exit from the judge coverage check (`metrics-review/SKILL.md` §1 step 4), since an unruled record never reaches the fix step.

Merge the other legs with k = 0 and report `metrics: FAIL - leg failed (<reason>)` in §7.

## 5. Entry numbers

The rendered verdict lists every raw record (open and gate-input violations, duplication, dead code, mutants, coverage sources) as an unnumbered `- ` bullet. Only `## Deferred metrics`, `## Tooling asks (<n>)` and `## Exceptions (<n>)` keep numbered `### N.` entries.

None of them enters the apply list: `~/.claude/scripts/get-fix-apply-list.py` takes only the `[metrics]` judge findings under `## Findings`, per `quality-gate/SKILL.md` §5.2 and [`fix-judge.md`](../../quality-gate/references/fix-judge.md) §2.
- [Why] A raw record reaches the fix step only through the finding that cites its key, so the judge's ruling is never bypassed.

In the merged file only the tooling problems, from `tooling_metrics_*.md`, come first, and their numbered entries keep numbers 1 to k, and each judge finding is numbered from k+1.
