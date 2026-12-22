# Proof catalog

Each `proof-standards` row gives examples of evidence the user accepts or rejects for that delivery type. Use them as guidance without requiring an exact match.

Use the category names and minimum scores in [proof-standards](../SKILL.md). Risk determines whether production verification is also required.

Delivery can proceed even when evidence falls short. `NOT PROVEN` records a shortfall. `PENDING AFTER DEPLOY` identifies a check that can run only after merge.

[PR evidence](../../pr-proof-section/SKILL.md) shows the actual and required levels.

## Rows

| Delivery type | Examples of proof | Does not count |
|---|---|---|
| Backend & integrations | Show a real request and response or log line. Read back the downstream record. Replay the captured data in an automated test through the caller’s interface. Follow `test-standards` and name the test for the behavior the caller observes. | CI badges alone or a replay test titled "replays captured payload" or "matches snapshot" |
| Frontend & design | Show each state before and after the change in screenshots or videos. Include tests. | Images of the result alone leave no way to spot a regression. |
| Bug fix | Show the original symptom in production and the test that reproduces it, first RED and then GREEN. When possible, show it is gone in a local run with production-like environments or mocks. | A bare "N tests, RED then GREEN" line |
| Infra | Before merge, include the exact dry-run or plan output for each affected environment (e.g. `terraform plan`, a CloudFormation change set, `pulumi preview`, `helm diff`, `kubectl diff`). After applying the change, show a request or CLI read that verifies the resource in preproduction, UAT, staging or a real QA sandbox. An emulator such as LocalStack can support 5/7. If staging comes only after merge, leave that read pending until after deployment. The plan against the real account earns 6/7 before merge. For High, or for Medium when prod-check intent is yes, follow the proof-unavailable chain and use that read immediately after deployment as the fallback. | A plan for just one of two affected environments, e.g. `qa` without `prod` |
| Observability | Before merge, include the exact dry-run or plan output and a local test that emits the log or metric that triggers the alarm. Show the alarm going to ALARM and back to OK, or a dashboard with a real data point. A score of 6/7 requires that alarm or dashboard in preproduction, UAT, staging or a real QA sandbox. The plan alone shows only the configuration. An emulator such as LocalStack can support 5/7. For High, or for Medium when prod-check intent is yes, follow the proof-unavailable chain and check the alarm or dashboard immediately after deployment as the fallback. | The emitted log line alone |
| Harness, skills & docs | When the workflow changes, show one diagram of the differences in each affected skill’s `assets/flowchart.md` using the unified diff legend. For prose that leaves the workflow unchanged, cite the changed `path:line` in the verification summary. For a prose-only acceptance criterion, name a review check at the end of its Proofs tree. Have a reader with fresh context judge it (2/7). Daily use provides feedback later. | Daily use alone or two separate before and after images of a flowchart |
| Design docs (ADR/RFC/HLD/LLD) | Use the document itself because the user reads it. Support its claims under the existing Auditable-reasoning rules. For example, an LLD that says "the ERP accepts at most 50 items per call" cites its `path:line` or official documentation URL. | A docs-preview link alone |
| Learning new software | For external software, cite an official documentation URL and quote the page for each claim. For internal software, use its documentation with excerpts, code excerpts with `path:line`, or preferably tests whose titles describe the behavior. | A claim with no source |
| Data exploration | Include the exact query or command, source system, timestamp, verbatim samples of raw rows and counts readers can verify (N fetched, M after filtering). | A bare total with no query |
| Refactor | The same suite passing before and after the change | A passing run after the change alone |
| CI tooling | Output from the run that exercises the changed workflow | A badge without the run output |
| Chore script | The script's output showing the expected effect | The command alone |

## Reporting gaps

- A missing sandbox leaves a gap even after the local test passes. `NOT PROVEN: Protheus readback - actual 4/7, required 6/7 - no Protheus sandbox reachable`.

- If staging deploys only after merge, a Low risk alarm check can require 6/7 and remain `PENDING AFTER DEPLOY`. Without a later check, report the best pre-merge proof as `NOT PROVEN`.

- An unscored action uses `PENDING AFTER DEPLOY: <action> - <who, when>`. A human applying Terraform owns that action.
