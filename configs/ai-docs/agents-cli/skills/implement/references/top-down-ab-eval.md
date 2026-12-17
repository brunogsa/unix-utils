# Top-down vs bottom-up A/B eval

This protocol decides whether `tdd-mode: top-down` ([`top-down-tdd-dispatch.md`](top-down-tdd-dispatch.md)) is retired, promoted to the default for large plans, or kept opt-in. Each spec goes through `implement` unchanged in both modes. Bottom-up is the three-step TDD chain in [`three-step-dispatch.md`](../../test-driven-development/references/three-step-dispatch.md): `tdd-test-writer`, `tdd-red-verifier`, `tdd-green-coder`, innermost layer first.

Blind judges and fresh-context readers see only the delivered code, never the mode. Fix the decision rule, the seeds and each fixture's answer key before the first run, because a rule or key written after seeing results can be bent to fit them.

## Decision rule

Four quality measures decide the outcome:

1. **Spec coverage** - the blind judge's coverage score ([`top-down-ab-eval-judge.md`](top-down-ab-eval-judge.md)).
2. **Spec loyalty** - the same judge's loyalty score.
3. **`[Important]` findings** - the count from the full `/quality-gate`, lower wins.
4. **Comprehension accuracy** - correct answers over questions asked, per run, against the answer key. When accuracy ties, mean reader tokens per run decide it, lower wins.

Reader tool calls, cost (tokens and dollars) and wall time are recorded and shown beside them. Only dollar cost enters the decision, through the cost clauses below.

A cell is one fixture in one mode. A measure's value per cell is the mean over the cell's runs, and its spread is the maximum minus the minimum over those runs.

Per fixture and measure, a gap smaller than the spread of either cell is a tie, never a win. A gap equal to the wider spread is a win. The reader-token tie-break uses the same rule, and equal tokens leave accuracy a tie.

There are three outcomes:

- **Retire top-down** (remove the mode) when, in every fixture of the phase, bottom-up ties or wins all 4 quality measures.
  - In the full eval, every fixture includes `contract-merge`.
  - The retire also needs top-down's mean cost per run to be less than 25% below bottom-up's.

- **Promote top-down** to the default for plans with 20 or more test cases only after the full eval.
  - The full eval includes the 109-case `contract-merge` fixture.

  - Wins are counted per fixture, never summed across fixtures. In every fixture, top-down must win at least 2 of the 4 quality measures and lose none.

  - Its mean cost per run must be at most 25% above bottom-up's.

- **Otherwise** top-down stays opt-in.

The pilot can only retire top-down. Promotion needs the full eval.

A pack built without a usage report has no cost data, and the unblinding script refuses it, so pass both `--usage-*` files when packing.

## Phases

**Pilot.** Fixtures `widget` and `one-pr-flow`, 2 runs per mode each: 2 fixtures x 2 modes x 2 runs = 8 `/implement` runs. The pilot measures cost per run and applies the retire clause.

**Full eval.** A separate go/no-go after the pilot, decided by the user with the pilot's measured cost per run in hand. It adds the `contract-merge` fixture and a 3rd run in every cell: 3 fixtures x 2 modes x 3 runs = 18 runs, the 8 pilot runs included.

One run per cell is never enough: the same plan in the same mode produces different decompositions and costs on every run, and the spread within a cell is what separates a tie from a win.

## Fixtures

The pilot specs live with their fixtures. Find the `contract-merge` spec by name with `find ~/unix-utils -name <file>`:

| Fixture | Spec file | Test cases | Repo shape | Phase |
|---|---|---|---|---|
| `widget` | `~/ab-eval/widget/spec_widget.md` | 3 | greenfield scratch repo | pilot |
| `one-pr-flow` | `~/ab-eval/one-pr-flow/spec_one-pr-flow-escalation.md` | 32 | Python harness repo | pilot |
| `contract-merge` | `spec_proj-791-2027-contract-merge.md` | 109 | large brownfield service, pinned base | full eval |

Each fixture gets two plans, one per mode:

1. Write the bottom-up plan with `/to-plan`, or reuse `plan_widget.md` and `plan_2027-contract-merge.md`.
2. Copy it, set `tdd-mode: top-down`, and add the `Layers per slice` part the way `/to-plan` writes it for a top-down plan.
3. Run `diff` on the two plans. Only the mode line and the `Layers per slice` part may differ.

### Answer key

Write each fixture's answer key when the fixture is set up, before its first run.

Store it with the fixture at `~/ab-eval/<fixture>/answer-key.md`. It holds 10 to 15 questions about the spec, of two kinds:

- **Behavior questions**, whose answer the spec fixes, such as what the code returns or raises for a given input. The key states the expected answer.

- **Location questions**, such as "where would you change the retry limit?". The key states only what the change is.
  - The right place differs per run, so the comprehension judge grades each answer against that label's diff.

Write each question as one block, numbered `Q1` to `Qn` with no gap or repeat: a `### Q<n> (behavior)` or `### Q<n> (location)` heading, the question text, then exactly one answer line. A behavior question's line starts with `Answer:`, a location question's with `Change:`.

```markdown
### Q1 (behavior)
What does `merge_contracts` return when both inputs are empty?
Answer: an empty list.

### Q2 (location)
Where would you change the retry limit?
Change: the constant or argument that caps retries.
```

The packer refuses a malformed key and then writes no pack. Never edit the key after a fixture's first run.

## Running one cell

Hold these constant across both arms and record them in the eval log at `~/ab-eval/eval-log.md`:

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

For each fixture and run `k`, save each arm's session cost as `td-run<k>.json` and `bu-run<k>.json`, using the `usage-audit` skill's single-session cost report in JSON. Then pack the pair:

```bash
scripts/build-ab-eval-pack.py --repo ~/ab-eval/<fixture>/origin.git --base <base-sha> \
  --top-down ab/<fixture>/top-down/run<k> --bottom-up ab/<fixture>/bottom-up/run<k> \
  --spec <spec> --out ~/ab-eval/packs/<fixture>-p<k> --seed <seed> \
  --usage-top-down td-run<k>.json --usage-bottom-up bu-run<k>.json \
  --answer-key ~/ab-eval/<fixture>/answer-key.md --review-dir ~/ab-eval/review/<fixture>-p<k>
```

The packer writes `judge/X`, `judge/Y` and `judge/spec.md`, and keeps the label-to-mode mapping and each mode's cost in `key.json`. It drops `plan_*.md` from the diffs and refuses a diff that still says `tdd-mode`.

With `--answer-key`, it also writes `<pack>/questions.md`, the readers' copy of the key with every `Answer:` and `Change:` line removed.

Never open `key.json` until `<pack>/scores.json` is written.

### Neutral review copy

Branch names and commit messages can reveal the mode, so the findings and readability measures read a neutral copy per label. The packer's `--review-dir` builds them at `~/ab-eval/review/<fixture>-p<k>/X` and `.../Y`.

Each copy is a clone on branch `candidate`: the base plus one commit `candidate <label>` holding that label's `diff.patch`, with no remote and no other branch or tag. The packer refuses a review directory whose `X` or `Y` already exists.

## Scoring

**Spec coverage and spec loyalty.** Dispatch a fresh-context `reviewer` per pack. Give it only `<pack>/judge` and the prompt in [`top-down-ab-eval-judge.md`](top-down-ab-eval-judge.md). Save its reply as `<pack>/scores.md`.

**Findings.** In a fresh session in each label's neutral copy, `~/ab-eval/review/<fixture>-p<k>/<label>`, run the full `/quality-gate` against `<base-sha>`, including its `metrics-review` leg. Structure metrics are findings on the delivered code, so they count. Keep each label's validated verdict file for the recording step below. Only `[Important]` enters the decision rule.

**Comprehension.** Dispatch two fresh-context reader agents per label, each with the prompt in [`top-down-ab-eval-reader.md`](top-down-ab-eval-reader.md), that label's neutral copy and `<pack>/questions.md`. A reader never gets the spec, the plan, the rest of the pack, commit messages or the full answer key. Save each reply as `<pack>/reader-<label>-<n>.md`.

Note each reader's total tokens and tool calls from its Agent completion's usage.

Then dispatch one fresh-context comprehension judge per pack with the prompt in [`top-down-ab-eval-comprehension-judge.md`](top-down-ab-eval-comprehension-judge.md). It gets all four reader replies, the full answer key `~/ab-eval/<fixture>/answer-key.md` and both labels' `diff.patch`, never `key.json`. Save its reply as `<pack>/comprehension.md`.

This readability measure is not calibrated against a human reader: no human reviews the code in this eval, so it measures how well a fresh agent understands it.

**Cost and wall time.** The packer prints one line per mode from the usage report: total, main and subagent dollars, `kpis.session_hours`, and compactions. The same fields are stored in `key.json`.

**Recording.** Record the pack's scores once every reply above is saved:

```bash
scripts/record-ab-eval-scores.py <pack> --verdict-x <X verdict> --verdict-y <Y verdict> \
  --effort X-1=<tokens>,<tool_calls> --effort X-2=<tokens>,<tool_calls> \
  --effort Y-1=<tokens>,<tool_calls> --effort Y-2=<tokens>,<tool_calls>
```

It reads `<pack>/scores.md`, `<pack>/comprehension.md` and the two verdicts, counting `[Important]` and `[Nit]` findings, and writes `<pack>/scores.json` without reading `key.json`. It refuses malformed input and an existing `scores.json`, writing nothing, so a pack is recorded once.

## Unblinding

After every pack in the phase is recorded, unblind the phase in one call:

```bash
scripts/build-ab-eval-table.py --phase pilot|full ~/ab-eval/packs/<fixture>-p<k>...
```

It prints a row per pack, a table of each cell's mean, spread and call per measure, and one `outcome:` line with the clause that decided it. Paste the full output into the eval log.

It refuses a phase with a pack missing `key.json`, `scores.json` or cost data, a fixture with fewer than 2 packs, or a full phase without `contract-merge`.

## Not measured

- Commit order and how readable the history is.
- PR creation, CI and review-thread behaviour, since the eval stops at the branch.
- Human review time, since no human reviews the code in this eval.
- Plans under 20 test cases beyond the `widget` fixture.
