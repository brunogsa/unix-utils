# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Offer cache, shadow testing, kits, and detail

### UTAC-79: A v2 SKU request with `contractMerge2=true` and one without it shall never share a cache entry
<details>
<summary>Scenario</summary>

- **Given** both v2 GETs cached, with `contractMerge2` among their cache-key parameters
- **When** the same agreement's v2 listing is called with `contractMerge2=true` and without it
- **Then** each request is cached under its own entry and neither serves the other's response

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should list contractMerge2 in the cacheKeyParameters of both v2 SKU GET routes"); // T29`
- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should not share a v2 SKU route cache entry between a request with contractMerge2=true and one without it"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-80: If a v2 SKU route is called for a non-Protheus ERP, then it shall answer exactly as today, with and without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** an agreement of an ERP other than Protheus
- **When** the v2 listing and the v2 detail are called with `contractMerge2=true`, and again without it
- **Then** core raises `SalesAgreementSkusV2NotImplementedError` (501) on every call, exactly as today

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer 501 as today on both v2 routes for a non-Protheus ERP, with and without contractMerge2"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
  - `it("should throw SalesAgreementSkusV2NotImplementedError (501) for a non-Protheus ERP, with and without the opt-in"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-81: When the shadow test runs, its report shall list each agreement's v2 offers diff between the v2 listing with and without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** the v2 routes deployed in Stage for ALFA, BETA and GAMA
- **When** the shadow test runs over the 2027 agreements
- **Then** the report shows, per agreement, the offers added, removed and changed by `contractMerge2=true` on the v2 listing

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should list the offers diff of the v2 /skus listing with and without contractMerge2 for each agreement"); // T19`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-82: When a Bonificado bonifies a SKU, the v2 listing with `contractMerge2=true` shall give that SKU's offer the Venda's legacy id
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C agreement with Venda V, a Remessa and Bonificado B, where B bonifies standard student SKU S in grade G
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offer of S has offerId `V:G:STUDENT:<S's product legacyId>`, never one carrying B's id

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should set salesContractLegacyId to the Venda's id on every offer built from the merged agreement, never one carrying the Bonificado's id for a SKU bonified only in the Bonificado"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-83: When the v2 listing is called with `contractMerge2=true`, it shall explode every kit into offers whatever the brand's unpacking flags
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement with kit K, and the brand's unpacking flag off
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** K's children are returned as offers

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should ask Protheus for nested kit child details, whatever the unpacking and KIT_CHILD_DETAILS flags, when the query forces them"); // T29`
- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should explode every kit into offers even with the brand's unpacking and KIT_CHILD_DETAILS flags off"); // T29`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should set the ContractQuery field that forces nested kit child details when it loads the merged offer sources"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`, `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-84: When a standalone SKU is sold in the Venda with one grade and bonified in the Bonificado with another, the v1 SKU routes shall still reject the agreement
<details>
<summary>Scenario</summary>

- **Given** standalone standard student SKU S, sold in the Venda with grade X and bonified in the Bonificado with grade Y
- **And** the flag off, and S in the Remessa at or above its Venda quantity
- **When** the v1 `/skus` is called with `contractMerge2=true`
- **Then** it answers 422 with `AGREEMENT_SKU_LINES_CONFLICT`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should still reject with the lines conflict code, on /skus, a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should still reject the whole agreement on a SKU-level violation for the v1 routes"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-85: If one SKU of the merged agreement breaks a SKU-level rule, then the v2 detail of that SKU shall answer 400
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where Venda student SKU Z is absent from the Remessa
- **When** the v2 detail of Z is called with `contractMerge2=true`
- **Then** it answers 400

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(SKU_LEVEL_CODES)("should answer 400 on the detail of a SKU rejected with %s, and 200 on the detail of another SKU W that breaks no rule"); // T31`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
  - `it("should pass the merged skuViolations through to data.errors on the listing and to a 400 on the detail"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
