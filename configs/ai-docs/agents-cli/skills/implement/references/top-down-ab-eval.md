# Top-down vs bottom-up A/B eval

This protocol decides whether `tdd-mode: top-down` ([`top-down-tdd-dispatch.md`](top-down-tdd-dispatch.md)) should become the default for large plans. Each spec goes through `implement` unchanged in both modes, and a blind judge scores only the final branch diff.

Fix the decision rule and the seeds before the first run. A rule written after seeing results can be bent to fit them.

## Decision rule

Top-down becomes the recommended default for plans with at least 20 TACs only if both hold:

- It wins or ties on TAC coverage and on spec loyalty in at least 2 of the 3 fixtures. A fixture's score is the mean of its 3 paired runs.

- Its mean total cost per run is at most 25% above bottom-up's, summed over all fixtures.

Otherwise bottom-up stays the default and top-down stays opt-in. Review findings and wall time are reported beside the result but do not decide it.

## Fixtures

Use 3 specs of different shapes:

| Fixture | Spec | TACs | Repo shape |
|---|---|---|---|
| `widget` | `skills/check-spec-and-plan/scripts/tests/fixtures/gate-task/spec_widget.md` | 3 | greenfield scratch repo |
| `contract-merge` | `skills/to-spec/references/spec_proj-791-2027-contract-merge.md` | 109 | large brownfield service, pinned base |
| `one-pr-flow` | `spec_one-pr-flow-escalation.md` at the unix-utils root | 32 | Python harness repo |

Each fixture gets two plans, one per mode:

1. Write the bottom-up plan with `to-plan`, or reuse `scripts/tests/fixtures/plan_widget.md` and `skills/to-plan/references/plan_2027-contract-merge.md`.
2. Copy it, set `tdd-mode: top-down`, and add the `Layers per slice` part per `skills/to-plan/references/plan-top-down-layers.md`.
3. Run `diff` on the two plans. Only the mode line and the `Layers per slice` part may differ.

## Runs per cell

Run 3 runs per cell, giving 3 fixtures x 2 modes x 3 runs = 18 implement runs.

One run is not enough because the same plan in the same mode produces different decompositions and different costs on every run. 3 runs give each fixture a mean and a visible spread. A gap smaller than the spread within a cell counts as a tie, never a win.

## Running one cell

Hold these constant across both arms and record them in the eval log:

- The harness commit, from `git -C ~/unix-utils rev-parse HEAD`.
- The model and effort.
- The implement answers: PR no, watch no, quality-gate tail no, repo-green yes.

Alternate which arm runs first for each run number, so a machine or API slowdown does not hit one arm.

Per fixture, once:

```bash
git clone --bare <fixture repo> ~/ab-eval/<fixture>/origin.git
```

Per run `k` of mode `<mode>`:

```bash
git clone ~/ab-eval/<fixture>/origin.git ~/ab-eval/<fixture>/<mode>-run<k>
git -C ~/ab-eval/<fixture>/<mode>-run<k> switch -c ab/<fixture>/<mode>/run<k> <base-sha>
cp <plan for mode> <spec> ~/ab-eval/<fixture>/<mode>-run<k>/
```

Then start a fresh `claude` session in that clone, run `/implement plan_<slug>.md`, and write the session id into the eval log. Implement pushes to the bare `origin.git`, never to the real remote.

A fresh clone isolates each run better than a worktree: no run can see another run's branches, stashes or local config.

## Packing the blind pairs

Pick a seed for every pair before any run, for example 101 to 109, and write them in the eval log.

For each fixture and run `k`, read each arm's cost, then pack the pair:

```bash
skills/usage-audit/scripts/claude-usage-report.py --session <sid> --json > td-run<k>.json
scripts/build-ab-eval-pack.py --repo ~/ab-eval/<fixture>/origin.git --base <base-sha> \
  --top-down ab/<fixture>/top-down/run<k> --bottom-up ab/<fixture>/bottom-up/run<k> \
  --spec <spec> --out ~/ab-eval/packs/<fixture>-p<k> --seed <seed> \
  --usage-top-down td-run<k>.json --usage-bottom-up bu-run<k>.json
```

The packer writes `judge/X`, `judge/Y` and `judge/spec.md`, and keeps the label-to-mode mapping in `key.json`. It drops `plan_*.md` from the diffs and refuses a diff that still says `tdd-mode`.

Never open `key.json` until every judge score is written.

## Scoring

**TAC coverage and spec loyalty.** Dispatch a fresh-context `reviewer` per pack. Give it only `<pack>/judge` and the prompt in [`top-down-ab-eval-judge.md`](top-down-ab-eval-judge.md). Save its reply as `<pack>/scores.md`.

**Review findings.** Branch names and commit messages can reveal the mode, so review a neutral copy. For each label:

```bash
git -C <fixture clone> switch -c ab-review/<fixture>-p<k>-<label> <base-sha>
git -C <fixture clone> apply --index <pack>/judge/<label>/diff.patch
git -C <fixture clone> commit -m "candidate <label>"
```

In fresh sessions, run `/correctness-review`, `/testing-review` and `/security-review` on that branch against `<base-sha>`. Count the findings in each validated verdict by `[Important]` and `[Nit]` label.

**Cost and wall time.** The packer prints one line per mode from `claude-usage-report.py`: total, main and subagent dollars, `kpis.session_hours`, and compactions. The same fields are stored in `key.json`.

## Unblinding

After all 9 packs are scored, open each `key.json`, map X/Y to modes, and fill one row per pack: fixture, run, coverage and loyalty per mode, findings per mode, cost and hours per mode. Apply the decision rule to the means.

## Not measured

- Structure metrics (function length, complexity, CRAP) and frozen-hash violations, by decision: they score the process, not the delivered result.
- Commit order and how readable the history is.
- PR creation, CI and review-thread behaviour, since the eval stops at the branch.
- Human review time.
- Plans under 20 TACs beyond the `widget` fixture.
