# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Request logging, supplementary SKUs, and BKO access

### UTAC-65: When the v2 algorithm serves a listing or v1 SKU route request, the endpoint shall log one info line after extending the log context with `transactionId`, `cnpj` and `agreementId`
<details>
<summary>Scenario</summary>

- **Given** a listing or v1 SKU route request the v2 algorithm serves
- **When** it is served
- **Then** the log context holds `transactionId`, `cnpj` and `agreementId`, and exactly one info line is logged for the request

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should log one info line after extending the log context with transactionId, cnpj and agreementId"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-66: While the flag is off, the v2 algorithm's B2C 2027+ merge shall infer `isSupplementary` from where the student SKU is bonused, output that value and skip the misplaced-SKU validation
<details>
<summary>Scenario</summary>

- **Given** the flag is off (the default), and a 2027 B2C agreement with student SKUs, all in the Remessa with enough quantity
- **And** SKU A bonused only in the Venda, sent with `isSupplementary=false`
- **And** SKU B bonused only in the Bonificado, sent with `isSupplementary=true`
- **And** SKU C bonused in neither, sent with `isSupplementary=true`
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** A is output with `isSupplementary=true`, B with `isSupplementary=false` and C with `isSupplementary=true`
- **And** the agreement is not rejected for placement
- **And** a 2026 agreement and a B2B Venda keep the value Protheus sent, whatever the flag state

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
  - `it("should mark every line of a student SKU bonified only in the Venda as supplementary, whatever Protheus sent"); // T5`
  - `it("should mark every line of a student SKU bonified only in the Bonificado as standard, whatever Protheus sent"); // T5`
  - `it("should keep the value Protheus sent on every line of a student SKU bonified in neither contract"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should accept a student SKU bonified in the Venda or in the Bonificado, whatever isSupplementary Protheus sent"); // T5`
  - `it("should not report a lines conflict when the isSupplementary Protheus sent differs between the Venda and the Bonificado lines of one SKU"); // T5`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`
  - `it("should read FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED through configService and pass true or false to the pure functions"); // T7`
  - `it("should output the classified isSupplementary on every B2C SKU and the value Protheus sent on every B2B SKU"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-67: While the flag is off, if a student SKU is bonused in both the Venda and the Bonificado, then the agreement shall be rejected with `AGREEMENT_SKU_LINES_CONFLICT`
<details>
<summary>Scenario</summary>

- **Given** the flag is off and a 2027 B2C agreement with a student SKU bonused in both the Venda and the Bonificado
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry under the Venda's id with `AGREEMENT_SKU_LINES_CONFLICT`, naming the SKU and both contracts
- **And** with the flag on, the same agreement is rejected with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` instead

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
  - `it("should mark the Venda bonified line supplementary and the Bonificado line standard when a student SKU is bonified in both"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject with the misplaced code, not the lines conflict code, a student SKU bonified in both the Venda and the Bonificado"); // T5`
  - `it("should reject with the lines conflict code a student SKU bonified in both the Venda and the Bonificado, naming both contracts"); // T5`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-68: Where BKO calls the sales-agreement GETs with its own API key, the API Gateway shall authorize the request, and the existing serverless caller key shall keep working unchanged
<details>
<summary>Scenario</summary>

- **Given** a dedicated BKO API key, created by terraform, with its value handed to the BKO team
- **When** BKO calls the 3 sales-agreement GETs (the agreements listing, the SKUs of an agreement and one SKU) with that key
- **Then** the request is authorized
- **And** a request from the existing serverless caller with its current key is still authorized, with no change on its side

</details>

**Automated tests**

- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should create the backoffice key, accept it on a sales-agreement GET and reject a call with no key, while the serverless caller key still works"); // T14`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-69: If BKO's API key exceeds its usage-plan rate or burst limit, then the API Gateway shall answer 429 for BKO only
<details>
<summary>Scenario</summary>

- **Given** the BKO key has a usage plan with the configured rate and burst limits
- **When** BKO calls the sales-agreement GETs above those limits
- **Then** the API Gateway answers 429 to BKO
- **And** other callers, on their own keys, are unaffected

</details>

**Automated tests**

- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should answer 429 on the excess of a burst above 10 concurrent requests with the BKO key and no 429 with another key"); // T27`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
