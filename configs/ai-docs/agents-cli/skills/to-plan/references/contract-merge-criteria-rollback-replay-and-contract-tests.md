# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Rollback replay and contract tests

### UTAC-58: Where a brand's rollback deploy is live, the replay shall post fake webhook upserts that produce REMOVE for the teacher SKUs once the cache TTL has expired
<details>
<summary>Scenario</summary>

- **Given** a brand was enabled, then rolled back by reverting the deploy, TTL expired
- **When** the replay runs for that brand
- **Then** the events published make `ProductChanged` REMOVE the teacher and coordinator SKUs

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post one upsert per agreement after a rollback so the consumer diff emits REMOVE for teacher SKUs"); // T18`
- `Stage rehearsal, run by hand against the stage account (not CI), evidence pasted in the enablement PR description`
  - `it("should make ProductChanged REMOVE the teacher SKUs when the replay runs after a rollback and the cache TTL ended"); // T20`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
- Manual stage replay with ALFA enablement deployed (step 6 of 7): script unit tests cannot prove that consumers leave v1 when the enablement constant flips.

### UTAC-59: When the replay is re-run after a crash midway, the re-run shall be safe because a re-post re-diffs against the snapshot
<details>
<summary>Scenario</summary>

- **Given** a run that crashed after posting some of its fake webhook upserts
- **When** the replay runs again for the same brand
- **Then** already-posted agreements are posted again and the re-diff against the stored snapshot produces no duplicate ProductChanged changes

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should re-run safely after a crash because a re-post re-diffs against the snapshot"); // T18`
- `Stage rehearsal, run by hand against the stage account (not CI), evidence pasted in the enablement PR description`
  - `it("should yield no duplicate ProductChanged changes when the replay is re-run after a crash"); // T20`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
- Manual stage replay with ALFA enablement deployed (step 6 of 7): script unit tests cannot prove that consumers leave v1 when the enablement constant flips.

### UTAC-60: Where the cache TTL has not ended after an enablement or rollback, the replay run shall be an operator-owned step that the replay does not check
<details>
<summary>Scenario</summary>

- **Given** an enablement or rollback deploy whose cache TTL has not ended
- **When** the operator runs the replay
- **Then** the replay does not check the TTL, and the runbook tells the operator to wait the TTL first

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post without checking the cache TTL"); // T18`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-61: If the GET for one CNPJ times out or returns 5xx, then agreements by CNPJ shall report it, continue with the rest and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** a list of CNPJs, and the GET for one CNPJ times out (or returns 5xx)
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as failed, the remaining CNPJs are processed, and the exit code is non-zero

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should report a CNPJ whose GET times out or returns 5xx, continue with the rest and exit non-zero"); // T16`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-62: If CNPJs by brand finds no Account for the brand with the post flag set, then the replay shall post nothing and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** the post flag and a brand that no CRM Account's ContractedBrands includes
- **When** the replay runs
- **Then** CNPJs by brand finds no Account, no webhook request is posted and the exit code is non-zero

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post nothing and exit non-zero when CNPJs by brand finds no Account and the post flag is set"); // T15`
  - `it("should post nothing and exit non-zero when CNPJs by brand finds no Account and the post flag is set"); // T18`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-63: If CNPJs by brand fails or times out on the CRM query, then the replay shall post nothing, report the error and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** the post flag and a brand
- **When** the CRM query of CNPJs by brand fails or times out
- **Then** no webhook request is posted, the error is reported, and the exit code is non-zero

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post nothing, report the error and exit non-zero when the CRM query fails or times out"); // T15`
  - `it("should post nothing, report the error and exit non-zero when the CRM query fails or times out"); // T18`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-64: The contract tests shall cover the OpenAPI `isBonification` wording, the `bonused` wording for GAMA and the new error shapes
<details>
<summary>Scenario</summary>

- **Given** the OpenAPI spec with the "true only if 100% bonified" wording, the `bonused` wording for GAMA and the new `errorCode`s and 422 shapes
- **When** the contract tests run in `docs/`
- **Then** they cover the wordings and the new error shapes and pass

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should describe isBonification as true only when 100 percent bonified and bonused as counting every targetUser for GAMA"); // T1`
  - `it("should reject a SKU response that omits bonused on a grade"); // T1`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
