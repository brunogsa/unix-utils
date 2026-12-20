# Proof catalog

The per-delivery-type rows for `proof-standards`. The catalog is a guide, not a row to match: each row gives examples of proof the user accepts, and examples that do not count.

Use the category names and minimum scores in [proof-standards](../SKILL.md). Risk determines whether production verification is also required.

A proof shortfall never blocks delivery. Delivery records use `NOT PROVEN` for a shortfall and `PENDING AFTER DEPLOY` for a check that runs after merge. [PR evidence](../../pr-proof-section/SKILL.md) uses the reached and required levels.

## Rows

| Delivery type | Examples of proof | Does not count |
|---|---|---|
| Backend & integrations | Real run (request/response or log line) + downstream record read back + automated test replaying the captured data, black-box at the caller's boundary and titled by the observable domain behavior, per `test-standards` | CI badges alone; a replaying test titled "replays captured payload" or "matches snapshot" |
| Frontend & design | Before/after screenshots or videos of each state, plus tests | After visuals alone, with no before to show a regression |
| Bug fix | Real prod symptom before the fix; reproducing test RED; same test GREEN; when possible, a local run against prod-like envs or mocks showing the issue gone | A bare "N tests, RED then GREEN" line |
| Infra | Before merge: the infra tool's dry-run or plan output per touched env, verbatim (e.g. `terraform plan`, a CloudFormation change set, `pulumi preview`, `helm diff`, `kubectl diff`), plus a post-apply request or CLI read showing the resource behaves in a pre-prod/UAT/stage environment, or a QA sandbox that is a real environment. An emulator run such as LocalStack can support a score of 5/7. In a repo where stage comes only after merge, the post-apply read is a pending after-deploy item, while the real-account plan earns 6/7 before merge. Fallback on High, or Medium with prod-check intent yes, per the proof-unavailable chain: that read just after deploy | A plan for one of two touched envs alone, e.g. `qa` without `prod` |
| Observability | Before merge: the infra tool's dry-run or plan output, verbatim + a local test emitting the log/metric the alarm keys on + the alarm going to ALARM and back to OK, or a dashboard with a real datapoint, in a pre-prod/UAT/stage environment, or a QA sandbox that is a real environment. A score of 6/7 requires that alarm or dashboard in a real environment. The plan only shows the configuration. An emulator run such as LocalStack can support a score of 5/7. Fallback on High, or Medium with prod-check intent yes, per the proof-unavailable chain: that alarm or dashboard check just after deploy | The emitted log line alone |
| Harness, skills & docs | Flow changes: one flowchart diff diagram of each affected skill's `assets/flowchart.md`, in the unified diff legend. Prose that does not alter a flow: cite the changed `path:line` in the verification summary. A prose-only acceptance criterion names a review check as its Proofs-tree leaf, judged by a fresh-context reader (score 2/7). Daily use afterwards is a follow-up signal, not proof | Daily use alone; two separate before/after images of a flowchart |
| Design docs (ADR/RFC/HLD/LLD) | The doc itself, since the user reads it; its claims carry evidence per the existing Auditable-reasoning rules, e.g. an LLD's "the ERP accepts at most 50 items per call" citing its `path:line` or official doc URL | A docs-preview link alone |
| Learning new software | External: official doc URL per claim + a verbatim snippet from that page. Internal: its docs + snippets, `path:line` code snippets, or tests whose titles describe the behavior (preferred) | A claim with no source |
| Data exploration | Exact query/command + source system + timestamp, verbatim raw-row samples, and checkable counts (N fetched, M after filter) | A bare total with no query |
| Refactor | The same suite passing before and after the change | A passing run after the change alone |
| CI tooling | Output from the run that exercises the changed workflow | A badge without the run output |
| Chore script | The script's output showing the expected effect | The command alone |
