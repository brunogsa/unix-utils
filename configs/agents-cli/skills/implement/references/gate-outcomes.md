# Enabled gate results for the review package

Group results by PR branch, base and final SHA. Report wall time per gate and checks run or reused per commit. Link reused metrics and receipts. List deferred checks with their final outcomes or pending reasons. Explain each rerun.

## Quality gate (§8.2)

- **Every verdict file path** `/quality-gate` produced (the merged `review_quality-gate_<branch>_<ts>.md`, carrying the metrics and planned-test entries, or the separate leg files when its merge failed).
  - Plus any leg it flagged as failed.

- **The quality-gate outcome** - one line per finding, never a bare id or count, plus its outcome and a one-line recap.
  - A merged finding reads `quality-gate#N [<lens>] (<file>:<lines>)`.

  - A finding on the fallback path reads `<lens>#N (<file>:<lines>)`.

  - Include the outcome, the commit SHA if any, and the reason or proof needed to retry if skipped, invalid or unresolved.

- **Missing planned tests**. On each run, list tests `compare-plan-and-tests` found missing on a separate line outside the finding list.

## Repo-green gate (§8.3)

- **"Unexpected extras"** - §8.3's runner's Fixed list: each commit it produced to reach green, with the failure that commit closed.
- **Repo-green result** - carries §8.3's verdict, its log path, and final pass/fail counts into the package.
  - Its Scout list of failures left unfixed because the batch didn't cause them.
  - List Unclassifiable failures separately when the suite inventory changed since baseline. Counting these as pre-existing could conceal a regression.

## Scout notes

- **Every recorded `[Scout]` note** for pre-existing issues (§4.3, §8.3). Mark off-goal findings open. For in-goal findings, include the gate's recorded decision.
  - Leave items outside the goal in the tasklist for the human. The gate converts each item within the goal to a `[scout]` finding.
  - Locate the finding by `**Scout task**: #<id>` in the merged verdict. The gate may apply it and delete the task.
