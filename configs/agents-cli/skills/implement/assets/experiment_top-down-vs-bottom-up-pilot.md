# Experiment: does implement's top-down TDD mode beat the bottom-up default? (pilot)

## Executive summary

implement writes code test-first in one of two modes: bottom-up, the default, builds the innermost layer first, while the opt-in top-down mode starts each slice from its outermost layer. This pilot ran both modes headless on the same specs.

It compared spec coverage, spec loyalty, `[Important]` findings from `/quality-gate`, and how accurately fresh readers answered fixed questions about the code. A rule fixed before the first run says to retire top-down if bottom-up ties or wins all 4 measures in every fixture while top-down is not at least 25% cheaper.

Only 3 of the 4 planned pairs finished: the pilot's last run deleted the eval's working folder on 2026-12-19, so the 4th pair was never scored. On the 3 that finished, bottom-up tied top-down on every measure in the `widget` fixture. In the single `one-pr-flow` pair, it tied on coverage, loyalty and reader accuracy, and had 12 `[Important]` findings to top-down's 16.

Top-down cost more in every comparison: $15.29 against $10.87 mean per run on `widget` (41% more), and $116.72 against $69.78 on `one-pr-flow` (67% more).

On this incomplete data, the rule's outcome is **retire top-down**, and this report recommended it. The outcome is provisional because `one-pr-flow` has 1 run per mode instead of 2, so its spreads are unmeasured.

**Decision (user, 2026-12-19): retire top-down**, to keep implement simple, without rerunning the missing pair. Removing the mode from implement is a separate change.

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

Recommendation: retire top-down as an implement mode. The cost evidence alone is strong: 41% and 67% more per run, with nothing in quality bought for it.

Decision: on 2026-12-19 the user reviewed this report and decided to retire top-down, to keep implement simple. They accepted the provisional outcome rather than rerunning `one-pr-flow-p2` first.

## Supporting evidence

- [Glossary, decision rule and method](experiment_top-down-vs-bottom-up-pilot_method.md)

- [Data loss, limitations and next steps](experiment_top-down-vs-bottom-up-pilot_limitations.md)

- [Rerun procedure and raw data](experiment_top-down-vs-bottom-up-pilot_rerun.md)

- [Raw results for each pair](experiment_top-down-vs-bottom-up-pilot_data.json)
