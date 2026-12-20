# Pilot rerun procedure and raw data

## Appendix (optional reading)

### How to rerun

The eval's working folder was `/Users/brunoagostini/ab-eval`, with `eval-log.md` and the launchers in `scripts/`. All of it was deleted on 2026-12-19, so the steps below describe what the launchers did, and they must be rebuilt under the [execution isolation requirements](../references/top-down-ab-eval.md#execution-isolation).

1. Pin the harness: clone unix-utils into `<ab-eval>/home/unix-utils` at `aa5e75c8d`, and log in once with `HOME=<ab-eval>/home`.

2. Run one arm: `scripts/run-ab.sh <fixture> <mode> <run-label> <base-sha> <plan> <spec>`. It clones the fixture's `origin.git`, runs headless `/implement` and pushes `ab/<fixture>/<mode>/run<label>`.

3. Price each run using the `/usage-audit` single-session cost report with the session ID, inside the isolated environment.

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
