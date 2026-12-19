# Pilot glossary, decision rule and method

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
