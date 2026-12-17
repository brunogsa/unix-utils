# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Order errors, replay, shadow testing, and CNPJ lookup

### UTAC-52: If a rejected agreement is read by an Lojix ALFA order, then the order flow shall follow the same business-error policy
<details>
<summary>Scenario</summary>

- **Given** an Lojix ALFA order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ

</details>

**Automated tests**

- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should follow the same business-error policy when an Lojix ALFA order reads a rejected agreement"); // T13`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-53: When the fake webhook upsert script runs without the post flag, it shall print the exact webhook requests and post nothing
<details>
<summary>Scenario</summary>

- **Given** a brand, a CNPJ, a `collectionYear` and the Venda's contract number
- **When** the script runs without the post flag
- **Then** it prints the webhook URL and the body for the Venda, and no request is posted to any webhook

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should print the exact webhook requests and post nothing when run without the post flag"); // T17`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-54: When the replay runs with the post flag after an enablement, it shall post one fake webhook upsert per 2027 B2C agreement to the brand's webhook, matching the shadow test report's ADD/UPDATE counts
<details>
<summary>Scenario</summary>

- **Given** ALFA enabled and the shadow test report listing N ADD and M UPDATE changes, one agreement of them rejected
- **When** the replay runs with the post flag
- **Then** the brand's webhook receives one fake webhook upsert per agreement
- **And** the resulting ProductChanged counts equal N and M
- **And** the rejected agreement is posted too and yields one business error callback

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post one fake webhook upsert per 2027 B2C agreement, taking ids from successes and errors, when run with the post flag"); // T18`
- `Stage rehearsal, run by hand against the stage account (not CI), evidence pasted in the enablement PR description`
  - `it("should post one upsert per 2027 B2C agreement and yield ProductChanged counts equal to the shadow report"); // T20`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
- Manual stage replay with ALFA enablement deployed (step 6 of 7): script unit tests cannot prove that consumers leave v1 when the enablement constant flips.

### UTAC-55: When the shadow test runs, it shall produce a per-agreement report with the success or rejection code, the ADD/UPDATE/REMOVE counts against the stored snapshot, and each call's HTTP status and duration
<details>
<summary>Scenario</summary>

- **Given** every CRM Account whose ContractedBrands includes ALFA, BETA or GAMA
- **When** the shadow test reads their 2027 agreements via the GET with `contractMerge2=true&dataQualityErrors=true`, and without `contractMerge2` for the diff base
- **Then** the report lists each agreement with its success or rejection code and the ADD/UPDATE/REMOVE counts
- **And** a 504 with `contractMerge2=true` where the call without it succeeds is flagged as a regression
- **And** a 504 on both calls is listed as a timeout that exists without the merge
- **And** the Backoffice and Meu Acme B2C validate it, and every remaining rejection has a named business owner

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should write a per-agreement report with outcome, ADD, UPDATE, REMOVE counts, HTTP status and duration"); // T19`
  - `it("should list every SKU whose student bonusedQuantity changes between the two reads"); // T19`
  - `it("should list every supplementary SKU found in a Bonificado when FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is on"); // T19`
  - `it("should list the inferred class of each bonified student SKU when FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is off"); // T19`
  - `it("should list the GAMA CNPJ 11222333000181 duplicate-contract rejection and every 2027 ALFA contract with a blank tipoContrato and null modeloNegocio as known findings"); // T19`
  - `it("should mark the report not clean when a call with contractMerge2 returns 504 and the same call without it succeeds"); // T19`
  - `it("should list a 504 on both calls as a timeout that exists without the merge and not mark the report not clean for it"); // T19`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-56: If a CNPJ from CNPJs by brand has no 2027 B2C agreement, then agreements by CNPJ shall report it and skip it
<details>
<summary>Scenario</summary>

- **Given** CNPJs by brand returns CNPJs for the brand, one of them with no 2027 B2C agreement
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as skipped and the other CNPJs are processed

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should report a CNPJ without a 2027 B2C agreement and skip it"); // T16`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-57: When agreements by CNPJ runs with a given concurrency, it shall never have more GETs in flight than that concurrency
<details>
<summary>Scenario</summary>

- **Given** 50 CNPJs and a concurrency of 2
- **When** agreements by CNPJ runs
- **Then** at most 2 GETs are in flight at any moment, and every CNPJ is read once

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should never have more GETs in flight than the given concurrency"); // T16`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
