# Final validation and fix verification handoff

`/address-verdicts` owns the one-pass review of landed fixes. It returns fix verification status in its ledger. Read the ledger before quality-gate runs final validation.

- On `failed`, keep the reported local commits and their evidence. Block publication and record the unresolved finding and reason. Successful final checks cannot settle an unresolved fix judgment.

- On `passed` or `corrected`, use the final commit and checks from [shared validation](shared-validation.md#final-commit) before publication. Report original and corrective SHAs when the ledger lists both.

- When no fixes landed, report `fix verification: not applicable`. A missing result for a landed fix is a failing outcome and holds publication.

Set the caller-visible `Publication gate` to `held (<reason>)` when fix verification is unresolved or any required final proof failed or is missing. Otherwise set it to `clear`. A clear gate confirms readiness; authorization and PR state are checked separately in §6.2.

Carry any Scouts returned by triage, apply, fix review or correction to the session TaskList. Report their IDs without appending them to the verdict or reopening the Scout leg.
