# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Listing and SKU errors

### UTAC-40: When an agreement is rejected and `dataQualityErrors=true`, the listing shall omit it from `successes`, give 1 `errors` entry with the Venda's id, one `errorCode` per broken rule and a `solutionMsg` listing every SKU and rule, and count it in `totalErrors`
<details>
<summary>Scenario</summary>

- **Given** an agreement broken by 2 SKUs on 2 different rules
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `successes` lacks it, `errors` has 1 entry with 2 error codes, English messages naming both SKUs and contracts, and `totalErrors` includes it
- **And** the entry's message reads "Sales agreement {id} is invalid:" followed by every violation

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should report repeated-line conflicts and contract-set violations together in one rejection"); // T7`
  - `it("should report every SKU-line violation together in one rejection"); // T7`
  - `it("should omit the rejected agreement from successes and return one errors entry with the Venda id when dataQualityErrors is true"); // T7`
  - `it("should word the errors entry as 'Sales agreement {id} is invalid:' followed by every violation"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-41: If `dataQualityErrors` is not sent and an agreement is rejected, then the listing shall answer 200 with the brand in `X-Failed-Brands` and its agreements missing
<details>
<summary>Scenario</summary>

- **Given** a rejected agreement of brand ALFA
- **When** listed with `contractMerge2=true`, no `dataQualityErrors`
- **Then** status 200, header `X-Failed-Brands` includes ALFA, no ALFA agreements returned

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should answer 200 and report the brand in X-Failed-Brands when dataQualityErrors is not sent"); // T8`
  - `it("should answer 200 and report the brand in X-Failed-Brands when dataQualityErrors is not sent"); // T9`
  - `it("should answer 200 and report the brand in X-Failed-Brands when dataQualityErrors is not sent"); // T11`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-42: If the v1 `/skus` or `/skus/{sku}` is called on a rejected agreement, then the endpoint shall return 422 listing every violation
<details>
<summary>Scenario</summary>

- **Given** a rejected agreement with 2 violations
- **When** `GET /v1/.../sales-agreements/{id}/skus` and `.../skus/{sku}` with `contractMerge2=true`
- **Then** both return 422 listing both violations
- **And** the message reads "Its agreement is invalid:" followed by every violation

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should fail listSkus and getSku on a rejected agreement with 'Its agreement is invalid:' followed by every violation"); // T7`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should return 422 listing every violation from /skus and /skus/{sku} on a rejected agreement"); // T8`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`, `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-43: When `/skus` is called on a rejected agreement through the API Gateway, the caller shall receive 422 with the listing's `errors[]` entry plus `message`, not 500
<details>
<summary>Scenario</summary>

- **Given** a rejected 2027 agreement, with `/skus` declaring 422 in the OpenAPI and in its API Gateway response mapping
- **When** `GET .../sales-agreements/{id}/skus` is called with `contractMerge2=true` through the API Gateway
- **Then** the caller receives 422, not 500
- **And** the body is `{message, id, brandSlug, dataQualityErrors: [{errorCode, solutionMsg}]}` with `id` the Venda's legacy id

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should declare the 422 response on /skus with the errors entry plus message"); // T1`
- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should return 422 with the errors entry plus message from /skus, not 500"); // T8`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-44: If a related-contract fetch times out or fails on the listing, then the endpoint shall not retry and shall report `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` (or `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` for other causes) on the Venda's id
<details>
<summary>Scenario</summary>

- **Given** the Remessa fetch times out
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** exactly 1 attempt is made and `errors` has an `ERP_TIMEOUT_ERROR` entry under the Venda's id
- **And** a 5xx gives an `ERP_SERVER_INTERNAL_ERROR` entry under the Venda's id
- **And** a failure that is neither a timeout nor a 5xx (for example a 404 on the Remessa's items read) gives `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED`
- **And** a Remessa read returning 404 or empty means the contract is missing. Reject the Venda with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`.

- **And** when the Venda's own items read fails with neither a timeout nor a 5xx, the entry is `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED`, and only that year's B2C entry (or that B2B Venda) carries it

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should not retry and report the ERP error code on the Venda id when a related contract read times out or returns 5xx"); // T7`
  - `it("should report the related-contract failure code on the Venda id for any other fetch failure"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-45: If a Remessa fetch in `/skus` still fails after its default retries, then the endpoint shall return the status it returns today for a Protheus failure
<details>
<summary>Scenario</summary>

- **Given** every Remessa fetch attempt fails
- **When** `/skus` is called with `contractMerge2=true`
- **Then** the default retries run and the status equals today's Protheus-failure status

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should return today's Protheus failure status when a Remessa read on a SKU path still fails after its retries"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
