# Experiment: does implement's top-down TDD mode beat the bottom-up default? (pilot)

## Executive summary

implement writes code test-first in one of two modes: bottom-up, the default, builds the innermost layer first, while the opt-in top-down mode starts each slice from its outermost layer. This pilot ran both modes headless on the same specs.

It compared spec coverage, spec loyalty, `[Important]` findings from `/quality-gate`, and how accurately fresh readers answered fixed questions about the code. A rule fixed before the first run says to retire top-down if bottom-up ties or wins all 4 measures in every fixture while top-down is not at least 25% cheaper.

Only 3 of the 4 planned pairs finished: the pilot's last run deleted the eval's working folder on 2026-12-19, so the 4th pair was never scored. On the 3 that finished, bottom-up tied top-down on every measure in the `widget` fixture. In the single `one-pr-flow` pair, it tied on coverage, loyalty and reader accuracy, and had 12 `[Important]` findings to top-down's 16.

Top-down cost more in every comparison: $15.29 against $10.87 mean per run on `widget` (41% more), and $116.72 against $69.78 on `one-pr-flow` (67% more).

On this incomplete data, the rule's outcome is **retire top-down**, and this report recommends it, pending the user's review. The recommendation is provisional because `one-pr-flow` has 1 run per mode instead of 2, so its spreads are unmeasured. Removing the mode, or rerunning the missing pair first, is the user's decision.

## Glossary

- **Arm**: one of the two compared modes, bottom-up or top-down.

- **Bottom-up**: implement's default mode. The three-step TDD chain (test writer, RED verifier, GREEN coder) builds the innermost layer first, then works outward.

- **Cell**: one fixture run in one mode. Each cell has 2 runs in the pilot.

- **Comprehension accuracy**: correct reader answers over all answers, for one label, graded against the fixture's answer key.

- **Fixture**: a spec plus a repo at a fixed base commit that both arms implement. The pilot uses `widget` and `one-pr-flow`.

- **Label X / Y**: the blind names a pack gives the two arms. A seeded shuffle picks which arm is X; `key.json` maps them back.

- **Pack**: one pair's blinded bundle of both arms' diffs, reviewed copies and usage, built by `build-ab-eval-pack.py`.

- **Spread**: a cell's maximum minus its minimum across runs, for one measure.

- **Top-down**: the opt-in mode `tdd-mode: top-down`, which starts each slice from its outermost layer.

## Question and decision rule

Does implement's opt-in top-down TDD mode produce better code than the bottom-up default, at an acceptable cost? The pilot ran from 2026-12-17 to 2026-12-19.

Hypothesis: we expect top-down to cover the spec at least as well, because it starts from the behaviour the spec states. We expect it to cost more, because it adds layers per slice.

The decision rule was fixed before the first run, in the eval protocol at harness commit `aa5e75c8d` ([`top-down-ab-eval.md`](../references/top-down-ab-eval.md), section "Decision rule"). It is quoted here in short.

- Four quality measures decide: spec coverage, spec loyalty, `[Important]` findings from a full `/quality-gate` (lower wins), and comprehension accuracy (ties broken by lower mean reader tokens).

- Within a fixture, the better mean wins a measure only when the gap is nonzero and at least as large as both cells' spreads. Any smaller gap is a tie.

- **Retire top-down** when bottom-up ties or wins all 4 measures in every fixture, and top-down's mean cost per run is not 25% or more below bottom-up's.

- **Promote top-down** to the default for plans with 20 or more test cases only after the full eval, which adds the `contract-merge` fixture. The pilot can retire but never promote.

- **Otherwise** top-down stays opt-in, and the user decides whether to run the full eval, using the pilot's measured cost per run.

This report applies the rule, records its outcome line and states the decision it supports. That decision takes effect only after the user's review of this report.

## Method

What was compared: 8 headless `/implement` runs, 2 per cell, on 2 fixtures.

| Fixture | Spec test cases | Repo shape | Pair seeds |
|---|---|---|---|
| `widget` | 3 | greenfield TypeScript repo, pre-scaffolded | 101, 102 |
| `one-pr-flow` | 51 | Python harness repo | 103, 104 |

Each fixture had two plans, identical except the `tdd-mode` line and the top-down `Layers per slice` part. The arm that ran first alternated per run number, so a slow API hour would not hit one arm only.

Held fixed across arms:

- Harness: an isolated `HOME` (`/Users/brunoagostini/ab-eval/home`) holding a unix-utils clone pinned at `aa5e75c8d`. Each launcher logged the pin's commit and dirty count before and after the run.

- Model `claude-opus-5-5` at effort `medium`, via `claude -p` with `--permission-mode bypassPermissions`.

- implement's pre-flight answers: PR no, watch no, quality-gate tail no, repo-green gate yes, worktree no.

- A fresh clone of the fixture's bare `origin.git` per run, branched at the fixture's base commit.

How results were judged, per pair (protocol: [`top-down-ab-eval-scoring.md`](../references/top-down-ab-eval-scoring.md)):

1. The packer blinds the two arms as X and Y and copies each branch into a neutral review folder.

2. A spec judge (a fresh `reviewer` agent) scores coverage and loyalty, 0 to 3 each. The caller spot-checks 2 rows against the diff.

3. A full `/quality-gate --auto --report-only`, metrics leg included, runs headless in each review copy; its `[Important]` findings are counted.

4. 2 fresh `Explore` readers per label answer the fixture's fixed questions from the code alone: 10 for `widget`, 15 for `one-pr-flow`. Their tokens and tool calls are recorded.

5. A comprehension judge grades every answer against the answer key and the label's diff; the caller spot-checks 2 rows.

6. `record-ab-eval-scores.py` writes `scores.json` before anyone opens `key.json`. `build-ab-eval-table.py --phase pilot` then unblinds and builds the table.

## Results

3 of 4 pairs were scored. `build-ab-eval-table.py` never ran, because its inputs were deleted. The table below applies the same rule by hand to the scores the recorder wrote. Labels are unblinded from the pack seeds; the method is in the Limitations section.

Per run (BU = bottom-up, TD = top-down; comprehension = correct answers over all answers):

| Pair | Mode | Coverage | Loyalty | `[Important]` | Comprehension | Cost |
|---|---|---|---|---|---|---|
| widget-p1 | BU | 3 | 3 | 2 | 20/20 | $12.31 |
| widget-p1 | TD | 3 | 3 | 3 | 20/20 | $11.85 |
| widget-p2 | BU | 1 | 1 | 6 | 14/20 | $9.42 |
| widget-p2 | TD | 3 | 3 | 7 | 20/20 | $18.72 |
| one-pr-flow-p1 | BU | 1 | 2 | 12 | 28/30 | $69.78 |
| one-pr-flow-p1 | TD | 1 | 2 | 16 | 28/30 | $116.72 |

Per fixture, applying the rule (mean, spread in brackets):

| Fixture | Measure | BU | TD | Gap vs spreads | Result |
|---|---|---|---|---|---|
| widget | coverage | 2.0 [2] | 3.0 [0] | 1 < 2 | tie |
| widget | loyalty | 2.0 [2] | 3.0 [0] | 1 < 2 | tie |
| widget | `[Important]` | 4.0 [4] | 5.0 [4] | 1 < 4 | tie |
| widget | comprehension | 85% [30] | 100% [0] | 15 < 30 | tie |
| one-pr-flow | coverage | 1 | 1 | 0 | tie |
| one-pr-flow | loyalty | 2 | 2 | 0 | tie |
| one-pr-flow | `[Important]` | 12 | 16 | 4, spreads unmeasured | BU wins |
| one-pr-flow | comprehension | 28/30 | 28/30 | 0 | tie |

The `one-pr-flow` comprehension tie goes to the reader-token tiebreak. Top-down's readers used 87,320 tokens on average and bottom-up's 92,757, a 5,437-token gap. That gap is smaller than the spread between each mode's 2 readers: 5,564 for top-down and 12,298 for bottom-up. So the tiebreak is a tie as well.

Mean cost per run: `widget` BU $10.87, TD $15.29; `one-pr-flow` BU $69.78, TD $116.72. The `one-pr-flow` top-down run took 2.5 h with 15 compactions; bottom-up took 1.8 h with 6.

## Conclusions and decision

Outcome line: bottom-up ties or wins all 4 measures in both fixtures, and top-down is never cheaper, so **the rule says retire top-down**.

The only measure that separated the modes favoured bottom-up: 4 fewer `[Important]` findings on `one-pr-flow`. Top-down's higher `widget` means come from one bad bottom-up run, widget-p2, whose export never called its cap check. That single run is why the spreads are wide enough to make every `widget` gap a tie.

The outcome is provisional for 2 reasons:

- `one-pr-flow` has 1 run per mode, so its spreads are zero by construction.

- A second pair could turn the `[Important]` win into a tie, but no measure can flip to a top-down win unless that pair reverses the coverage, loyalty or accuracy ties.

- The reader-token tiebreak treats the spread between readers as the spread for that measure. The protocol does not say which spread applies there; that is this report's reading.

Recommendation: retire top-down as an implement mode. The cost evidence alone is strong: 41% and 67% more per run, with nothing in quality bought for it. The mode stays in the skill until the user decides.

## Data loss on 2026-12-19

At about 22:51Z, during top-down run 2b of `one-pr-flow`, `/Users/brunoagostini/ab-eval` was deleted, along with `~/.zshrc`, and for a time `~/.local` and `~/.config`.

That run had written a test whose input was the string `"$(rm -rf ~); echo ..."`, at `configs/ai-docs/agents-cli/scripts/tests/send-escalation-alert.test.py:135` in its clone. Its last log, `/tmp/r2b-3b-broken-1.txt`, is empty and was created at 22:51Z. The most likely cause is that a broken implementation passed that string to a shell; this was not confirmed.

The run used `--permission-mode bypassPermissions` on the user's machine, so no guard stopped the deletion. Any rerun needs an isolated sandbox first; see Next steps.

## Limitations

- **Sample size**: 2 runs per cell, so each spread rests on 2 values. One noisy run can widen a spread enough to turn a real gap into a tie.

- **Comprehension re-counts spec gaps**: answer keys state the specified behaviour, not what the code does.

  In widget pair 2, Y's export never calls its cap check, so its readers lost Q2 and Q5 for describing that code correctly.

- **Metrics-leg tooling differed between review sessions**: in widget pair 1, X's mutation run chose the jest runner on a vitest repo.

  Y's pinned home had no Stryker, knip or eslint. Only `[Recommended]` findings differ.

- **Missing tools inflated one `[Important]` count**: in widget pair 2, 2 of label X's 7 `[Important]` findings report missing tools.

  Both name eslint and knip, absent from the pinned home. Label Y's review of the same home raised none for it.

- **Findings outside `## Findings` go uncounted**: the recorder counts only headings under `## Findings`.

  In widget pair 2, X's 2 `[Nit]` findings sat under `## Rollout`, so X's nit count is 0.

- **Packer deviation on `one-pr-flow`**: the pinned packer refused pair 1 because an unchanged context line in the diff, ` tdd-mode: bottom-up|top-down`, names both modes.

  Both `one-pr-flow` packs used a copy that checks only added and removed lines; `eval-log.md` records the deviation.

- **Incomplete pilot**: pair `one-pr-flow-p2` was never scored, so `one-pr-flow` has 1 run per mode, and its spreads are zero by construction.

- **Unblinding without `key.json`**: the keys were deleted unopened. Labels were mapped back to modes by rerunning `get_modes_by_label(seed)` from the packer at `aa5e75c8d`: seed 101 gives X bottom-up, 102 gives X top-down, 103 gives X bottom-up.

- **Raw artifacts lost**: diffs, verdicts, reader answers and `eval-log.md` were deleted. The scores survive only in the eval session's transcript, copied into the data file beside this report.

- **Usage-limit voids**: runs that hit the subscription limit were stopped, voided and rerun under a new label. The voids and their cost are in the raw data.

- **Assumptions taken for the user**: the widget repo was pre-scaffolded, and implement's interview answers were fixed in the prompt. Plan headings used `AC`, not `UTAC`.

- **Not measured** (from the protocol): commit history quality, PR and CI behaviour, human review time, and plans under 20 test cases other than `widget`.

## Next steps

All are the user's decision:

1. Accept or reject the retire recommendation. If accepted, removing `tdd-mode: top-down` from implement and its plan template is a separate change.

2. Before any more headless evals, run them inside an isolated sandbox or container, not under the user's home with `bypassPermissions`.

3. Optionally, rerun `one-pr-flow-p2` in that sandbox to measure `one-pr-flow` spreads.

   That costs about $190 (sum of pair 1's two runs) and could only weaken bottom-up's single win to a tie.

## Appendix (optional reading)

### How to rerun

The eval's working folder was `/Users/brunoagostini/ab-eval`, with `eval-log.md` and the launchers in `scripts/`. All of it was deleted on 2026-12-19, so the steps below describe what the launchers did, and they must be rebuilt inside a sandbox first.

1. Pin the harness: clone unix-utils into `<ab-eval>/home/unix-utils` at `aa5e75c8d`, and log in once with `HOME=<ab-eval>/home`.

2. Run one arm: `scripts/run-ab.sh <fixture> <mode> <run-label> <base-sha> <plan> <spec>`. It clones the fixture's `origin.git`, runs headless `/implement` and pushes `ab/<fixture>/<mode>/run<label>`.

3. Price each run: `HOME=<ab-eval>/home claude-usage-report.py --session <session-id> --json`, from `skills/usage-audit/scripts/`.

4. Pack a pair:

   ```bash
   build-ab-eval-pack.py --repo <fixture>/origin.git --base <base-sha> \
     --top-down <branch> --bottom-up <branch> --spec <spec> --out packs/<pack> \
     --seed <seed> --usage-top-down <json> --usage-bottom-up <json> \
     --answer-key <fixture>/answer-key.md --review-dir review/<pack>
   ```

   `one-pr-flow` packs used `scripts/build-ab-eval-pack-changed-lines.py`, a copy whose mode-leak check reads only added and removed diff lines.

5. Score per the scoring reference: spec judge, `scripts/run-qg.sh <pack> <X|Y> <base-sha> <spec>` once per label, 4 readers, comprehension judge.

6. Record and unblind:

   ```bash
   record-ab-eval-scores.py packs/<pack> --verdict-x <path> --verdict-y <path> \
     --effort X-1=<tokens>,<tool_calls> --effort X-2=... --effort Y-1=... --effort Y-2=...
   build-ab-eval-table.py --phase pilot packs/widget-p1 packs/widget-p2 \
     packs/one-pr-flow-p1 packs/one-pr-flow-p2
   ```

### Raw data

[`experiment_top-down-vs-bottom-up-pilot_data.json`](experiment_top-down-vs-bottom-up-pilot_data.json): per-label scores, reader effort, costs and the seed-to-label mapping for the 3 scored pairs.
