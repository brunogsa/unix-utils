# Final validation and fix verification handoff

`/address-verdicts` reviews committed fixes once and returns the verification result in its ledger. Read the ledger before quality-gate runs final validation.

- On `failed`, keep the reported local commits and their evidence. Block publication and record the unresolved finding and reason. Successful final checks cannot settle an unresolved fix judgment.

- On `passed` or `corrected`, use the final commit and checks from [shared validation](shared-validation.md#final-commit) before publication. Report original and corrective SHAs when the ledger lists both.

- When no fixes were committed, report `fix verification: not applicable`. A missing result for a committed fix counts as a failure and blocks publication.

Set the caller-visible `Publication gate` to `held (<reason>)` when fix verification remains unresolved or any required final proof failed or is missing. Otherwise set it to `clear`.
A clear gate confirms readiness. Check authorization and PR state separately in §6.2.

Add any Scouts returned during triage, application, fix review or correction to the session TaskList. Report their IDs without adding them to the verdict or reopening the Scout leg.
