# Review history

One JSON object holds the current `assignment`, an ordered `rounds` list and optional [legacy attempts](#legacy-attempts). Use unique keys, nonblank text and unique names. Empty lists start as `[]` and empty maps as `{}`.

## Assignment and rounds

Limits are one round for `single` and four for `automatic`. Older records retain evidence and verified approvals beyond round four without granting extra rounds.

The `assignment` object contains `review_id`, `scope`, `revision`, `base`, `mode` (`single` or `automatic`) and three nonempty lists of names, `criteria`, `reviewers` and `checks`.

Each round records `review_id`, `scope`, `criteria` and `revision` as assessed. The latest round matches the current assignment. The first round and each change of scope or criteria require `comparison` set to `full`. Focused coverage uses `delta`.

- The local `index` starts at one and advances by one per distinct round. Consecutive identical copies count once. Each nested `round` or `ruling_round` equals that index.

- The first round has JSON null for `prior_revision` and `previous_verdict`. Later rounds copy the preceding round's `revision` and `verdict`.

- The `verdict` is `pending`, `pass`, `fail` or `blocked`. Only a fully assessed `fail` can precede another round.

## Dispatch

Each new repair round includes a `focus` object. Older rounds without it remain valid.

- `changed_paths` lists the unique paths changed since `prior_revision`. Use both names of a rename. Use `[]` only for a verified empty delta.

- `affected_reviewers` lists required reviewers covering those changes, affected callers and assigned IDs. Include uncertain matches.

- On a `delta` with unchanged scope and criteria, optional `unchanged_inputs` maps skipped specialists to nonblank explanations of why their inputs stayed the same.

- `applied_advisories` lists original IDs of confirmed suggestions addressed by authorized work. Keep them separate from attempted blockers. These IDs grant no repair authority.

- `disputes` maps original IDs to material reasons for reassessment. Wording, shifts in line numbers and a new revision alone do not change evidence.

For a pending round the decision includes `dispatch` with the pinned `assignment`, `prior_revision`, `changed_paths`, `open_ids`, `selected_ids` and `reviewers` by name.

An older pending repair round without `focus` returns null for `changed_paths` under unchanged scope and criteria. Restore `focus` before saving new confirmations with `severity`.

Selected IDs include attempted blockers and applied advisories. On `pass` or `fail`, add `advisory_evidence` for applied advisories to the round.

Map each original advisory ID to its local `round`, matching `revision` and independent `evidence` of the outcome. Hold unverified work.

Each reviewer has a mode. `full` covers initial or reset scope. `delta` covers affected behavior. `confirm` requires evidence of no impact.

Only unaffected specialists who passed the preceding round qualify for `skip`. Always dispatch specialists who require fresh approval every round.

Omit skipped reviewers from this round's `specialists` list. The previous pass retains its original round, revision and evidence.

`judge_ids` lists submitted IDs requiring independent rulings. Every pending delta, including one without `focus`, excludes unchanged claims under their original ID or an alias unless a material dispute applies.

For every delta, require `severity` of `Important` for repair regressions, explicit unmet requirements and serious safety risks. Use `regression`, `requirement` and `safety` respectively. Skip new suggestions and unrelated findings.

## Findings and repairs

Each round contains the following fields.

- Each entry in `candidates` carries `id`, an `aliases` list, `evidence` and `category` (`regression`, `requirement`, `safety`, `suggestion` or `unrelated`). An alias identifies the same defect across rounds.

  Only a pending round can lack a ruling. Each ruling requires `ruling` (`confirmed`, `rejected` or `duplicate`), `reason`, `ruling_id` equal to the exact submitted `id`, `ruling_round` and `ruling_revision` equal to the round's revision.

- `attempted` lists attempted open IDs. `repairs` maps each to the chosen approach. Copy accepted and reserved approaches exactly.

  The `closed` list records verified closures of attempted IDs. The `remaining` list contains every outstanding blocker. The two lists are disjoint.

- The `specialists` and `checks` lists contain entries with `round`, matching `revision`, required `name`, `evidence` and `outcome` (`pass`, `fail`, `blocked`, `baseline` or `pending`). Specialist names come from `reviewers`.

  Both `pass` and `fail` verdicts require a ruling for every candidate. Approval requires current passes from every check and every specialist assigned to run, with no open defects.

- For a `fail` verdict, specialists may pass or fail. A failed check can support repair only when its `finding_ids` list identifies the confirmed blockers that explain the whole failure.

  Save the IDs, failed result and evidence together when the round closes. Each ID must identify a distinct open blocker confirmed this round or a previously confirmed blocker whose attempted repair failed again. Hold unexplained failures and incomplete checks.

## Challenges and recoveries

Both `challenges` and `recoveries` allow one entry per defect per round with known `id`, `round` and `reason`.

- Challenges add `prior_diagnosis`, `revised_diagnosis`, `revised_approach`, `decision` (`accepted`, `rejected` or `pending`) and `decision_reason`.

- Recoveries add `status` (`open` or `pending`), a nonnegative integer `attempts` and `evidence`. A pending handoff can change only its status to `open`. Keep the original ID, reason and evidence.

The first stall per ID triggers a challenge. Acceptance binds the next attempt to `revised_approach`.

After the second stall, one independent investigation requires the current `revision` on the open record. Hold unbound records. Save against the exact prior record.

1. Add `investigator` to reserve the investigation.

2. Wait for repair authorization and independent confirmation of the cause. Save the new `cause`, `causal_evidence` and `approach` together with `confirmation`, `authorized: true` and `repair_reserved: false`.

   Check that the verifier's `confirmation` includes their `name` and matches the record's `revision` and `cause`. Its `evidence` must match `causal_evidence` exactly.

3. While permission still holds, claim the repair once in a separate save. Change only `repair_reserved` to `true`.

The defect stays open until independent verification closes it on the new revision.

## Legacy attempts

Each entry in `legacy_attempts` has `result: fail` and either a nonblank `signature` or a `review` with a 40-character lowercase hexadecimal `head`, a nonempty `open` ID list and a `resolved` ID list. Each resolution closes a previously open ID on a different head.

Decision `round` counts legacy attempts and distinct rounds, including pending work. The first local `index` stays one. Preserve legacy open IDs and verified closures.
