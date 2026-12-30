# Pack and score the top-down A/B eval

Start once both arms of a pair finish under the [eval protocol](top-down-ab-eval.md). Keep the mode hidden from judges and readers.

## Packing the blind pairs

Use [usage-audit](../../usage-audit/SKILL.md) to save each fixture and run's single-session JSON cost reports as `td-run<k>.json` and `bu-run<k>.json`.

Use the pair's preselected seed from the eval log and pass both usage reports so unblinding has cost data.

```bash
scripts/build-ab-eval-pack.py --repo ~/ab-eval/<fixture>/origin.git --base <base-sha> \
  --top-down ab/<fixture>/top-down/run<k> --bottom-up ab/<fixture>/bottom-up/run<k> \
  --spec <spec> --out ~/ab-eval/packs/<fixture>-p<k> --seed <seed> \
  --usage-top-down td-run<k>.json --usage-bottom-up bu-run<k>.json \
  --answer-key ~/ab-eval/<fixture>/answer-key.md --review-dir ~/ab-eval/review/<fixture>-p<k>
```

The packer writes `judge/X`, `judge/Y` and `judge/spec.md`. It keeps the label-to-mode mapping and each mode's cost in `key.json`.

It drops `plan_*.md` from the diffs and refuses a diff that still says `tdd-mode`.

With `--answer-key`, it also writes `<pack>/questions.md`, the readers' copy of the key with every `Answer:` and `Change:` line removed.

Open `key.json` only after `<pack>/scores.json` is written.

### Neutral review copy

Use a neutral copy per label to assess findings and readability. Branch names and commit messages could reveal the mode.

The packer's `--review-dir` builds them at `~/ab-eval/review/<fixture>-p<k>/X` and `.../Y`.

Each clone contains the base and one commit `candidate <label>` holding that label's `diff.patch`.

Its only branch is `candidate`, and it has no remote or tags.

The packer refuses a review directory whose `X` or `Y` already exists.

## Scoring

**Spec coverage and spec loyalty.** Dispatch a fresh-context `reviewer` per pack with the [judge prompt](top-down-ab-eval-judge.md). Limit evidence to `<pack>/judge`.

Save its reply as `<pack>/scores.md`.

**Findings.** Start a fresh session in each label's neutral copy at `~/ab-eval/review/<fixture>-p<k>/<label>`.

Run the full `/quality-gate` against `<base-sha>`, including `metrics-review` because structural metrics are findings on the delivered code.

Keep each label's validated verdict file for the recording step below. The decision rule counts `[Important]` findings.

**Comprehension.** Dispatch two fresh-context readers per label.

Use the [reader prompt](top-down-ab-eval-reader.md). Limit each reader's evidence to that label's neutral copy and `<pack>/questions.md`.

Save each reply as `<pack>/reader-<label>-<n>.md`. Record each reader's total tokens and tool calls from its Agent completion's usage.

Dispatch one fresh-context comprehension judge per pack with the [comprehension judge prompt](top-down-ab-eval-comprehension-judge.md).

Limit the judge's evidence to four reader replies, the full answer key at `~/ab-eval/<fixture>/answer-key.md` and both labels' `diff.patch`.

Save its reply as `<pack>/comprehension.md`.

This measure tests a fresh agent's understanding of the code. No human calibration is available.

**Cost and wall time.** The packer prints one line per mode with total, main and subagent dollars, `kpis.session_hours`, and compactions from the usage report.

It stores the same fields in `key.json`.

**Recording.** Once every reply above is saved, record the pack's scores.

```bash
scripts/record-ab-eval-scores.py <pack> --verdict-x <X verdict> --verdict-y <Y verdict> \
  --effort X-1=<tokens>,<tool_calls> --effort X-2=<tokens>,<tool_calls> \
  --effort Y-1=<tokens>,<tool_calls> --effort Y-2=<tokens>,<tool_calls>
```

The script reads `<pack>/scores.md`, `<pack>/comprehension.md` and the two verdicts, counting `[Important]` and `[Nit]` findings.

It writes `<pack>/scores.json` without reading `key.json`.

It writes nothing when it finds malformed input or an existing `scores.json`.

## Unblinding

After every pack in the phase is recorded, unblind the phase in one call.

```bash
scripts/build-ab-eval-table.py --phase pilot|full ~/ab-eval/packs/<fixture>-p<k>...
```

The script prints a row per pack, a table of each cell's mean, spread and call per measure, and one `outcome:` line with the deciding clause.

Paste the full output into the eval log.

The script refuses a phase with a pack missing `key.json`, `scores.json` or cost data, a fixture with fewer than 2 packs, or a full phase without `contract-merge`.
