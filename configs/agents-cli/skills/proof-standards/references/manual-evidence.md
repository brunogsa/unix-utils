# Manual evidence in a checkout

## Record a check

For multi-step, environment-dependent or irreversible checks, keep `proof_<slug>.md` untracked in the current working directory through handoff, even if a delivery report exists.

Use the [template](../assets/manual-proof-template.md) to append each dated check and its redacted evidence under the task. Leave existing files for the human to clean up.

When automating a check, follow the manual checklist in [test standards](../../test-standards/SKILL.md).

## Find existing records

From the skill directory, run the [collector](../scripts/get-manual-evidence.py) with `python3 scripts/get-manual-evidence.py <checkout>`. Return the JSON array of root-relative filenames.

It lists `proof_*.md` first, then legacy `evidence_*.md` and `manual-tests-evidences.md` files. The [tests](../scripts/tests/) show which files qualify. Select only evidence for the current change.
