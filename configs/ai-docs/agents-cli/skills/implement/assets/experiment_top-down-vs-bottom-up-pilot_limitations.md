# Pilot data loss, limitations and next steps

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

- **Unblinding without `key.json`**: the keys were deleted unopened.

  Labels were mapped back to modes by rerunning `get_modes_by_label(seed)` from the packer at `aa5e75c8d`: seed 101 gives X bottom-up, 102 gives X top-down, 103 gives X bottom-up.

- **Raw artifacts lost**: diffs, verdicts, reader answers and `eval-log.md` were deleted. The scores survive only in the eval session's transcript, copied into the data file beside this report.

- **Usage-limit voids**: runs that hit the subscription limit were stopped, voided and rerun under a new label. The voids and their cost are in the raw data.

- **Assumptions taken for the user**: the widget repo was pre-scaffolded, and implement's interview answers were fixed in the prompt. Plan headings used `AC`, not `UTAC`.

- **Not measured** (from the protocol): commit history quality, PR and CI behaviour, human review time, and plans under 20 test cases other than `widget`.

## Next steps

All are the user's decision:

1. Decided 2026-12-19: the user accepted the retire recommendation. Removing `tdd-mode: top-down` from implement and its plan template is a separate change.

2. Before any more headless evals, run them inside an isolated sandbox or container, not under the user's home with `bypassPermissions`.

3. Optionally, rerun `one-pr-flow-p2` in that sandbox to measure `one-pr-flow` spreads.

   That costs about $190 (sum of pair 1's two runs) and could only weaken bottom-up's single win to a tie.
