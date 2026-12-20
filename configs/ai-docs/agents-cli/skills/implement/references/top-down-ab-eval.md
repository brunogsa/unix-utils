# Top-down vs bottom-up A/B eval

Run each spec unchanged through `implement` in both modes. The [top-down arm](top-down-tdd-dispatch.md) uses `tdd-mode: top-down`.

Bottom-up runs the [TDD chain](../../test-driven-development/SKILL.md) inside out: `tdd-test-writer`, `tdd-red-verifier`, then `tdd-green-coder`.

Fix the decision rule, pair seeds, and answer keys before the first run so results cannot influence them.

## Execution isolation

Before fixture setup, provision a disposable isolated VM or sandbox with no access to the host home, writable host mounts, or host control sockets.

Use normal permission checks throughout. Never enable bypass permissions.

Resolve every path in this protocol, including `~`, inside that environment. Git clones separate repository state, and changing `HOME` changes path defaults. Neither restricts filesystem access.

Use only harmless shell-expansion test payloads, even if the code executes them by mistake. For example, pass the literal text `$(printf eval-marker)` to test command substitution.

Verify the isolation and permission settings before setup and stop if any requirement cannot be confirmed.

Inside the isolated environment, run unix-utils' `./install.sh` from its clone before fixture setup, so uv, the pinned metric node tools and the metrics' Python packages exist there.

Before the first run, confirm `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-machine-headroom.py` prints `HEADROOM=GO` or `HEADROOM=NO-GO`, not `UNKNOWN`. Also confirm `~/unix-utils/configs/ai-docs/agents-cli/scripts/quality_metrics/node_tools/node_modules/.bin/` holds `stryker`, `knip`, `eslint` and `pyright`.

Stop if either check fails. A pinned home without these tools lost the headroom check and 3 metric tools in the 2026-12-18 pilot, and a metric the tools never measured cannot decide the eval.

## Decision rule

Four quality measures decide the outcome:

1. **Spec coverage** - the blind judge's coverage score ([`top-down-ab-eval-judge.md`](top-down-ab-eval-judge.md)).
2. **Spec loyalty** - the same judge's loyalty score.
3. **`[Important]` findings** - the count from the full `/quality-gate`, lower wins.
4. **Comprehension accuracy** - correct answers over questions asked, per run, against the answer key. When accuracy ties, mean reader tokens per run decide it, lower wins.

Record reader tool calls, tokens, cost in dollars, and wall time beside quality measures.

A cell is one fixture in one mode. Use the mean of its runs for each measure and the maximum minus the minimum for its spread.

Within a fixture, the better mean wins when the gap is nonzero and meets or exceeds both cells' spreads.

Smaller or zero gaps tie, including in the reader-token tiebreaker.

- **Retire top-down** by removing the mode when bottom-up ties or wins all 4 quality measures in every fixture in the phase.

  - Top-down's mean cost per run must also be less than 25% below bottom-up's.

- **Promote top-down** to the default for plans with 20 or more test cases only after the full eval, including `contract-merge`.

  - Top-down must win at least 2 of the 4 quality measures and lose none in every fixture.

  - Its mean cost per run must be at most 25% above bottom-up's.

- **Otherwise** top-down stays opt-in.

## Phases

**Pilot.** Run `widget` and `one-pr-flow` twice per mode for 8 `/implement` runs. Measure cost per run and apply the retire clause.

**Full eval.** The user decides whether to proceed after seeing the pilot's measured cost per run.

Add `contract-merge` and run each cell 3 times for 18 total runs, including the 8 pilot runs.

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

Before any run, choose a seed for each pair, such as 101 to 109, and save it in `~/ab-eval/eval-log.md`.

Also log these settings and hold them constant across arms.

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

Before launching each session, verify [execution isolation](#execution-isolation) again and stop if it cannot be confirmed.

Then, from inside that clone, start a fresh headless session with `claude -p --settings ~/unix-utils/configs/ai-docs/agents-cli/sandbox/headless-strict.settings.json`, run `/implement plan_<slug>.md`, and write the session id into the eval log. Implement pushes to the bare `origin.git`, never to the real remote.

A plain `claude` launch is not enough, because the global settings make `bypassPermissions` the default mode. The strict settings file turns on the OS sandbox, which confines every program a Bash command starts, and the headless-launch guard hook refuses any other headless launch.

A fresh clone separates each run's branches, stashes and local config.

After both arms of a pair finish, [pack and score the pair](top-down-ab-eval-scoring.md).

## Not measured

- Commit order and how readable the history is.

- PR creation, CI and review-thread behaviour, since the eval stops at the branch.

- Human review time, since no human reviews the code in this eval.

- Plans under 20 test cases beyond the `widget` fixture.
