# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Flag retirement and v2 SKU enablement

### UTAC-70: After `contractMerge2` is retired, the GET endpoints shall return the v2 algorithm (merged) result for every 2027+ ALFA, BETA or GAMA agreement without the `contractMerge2` querystring
<details>
<summary>Scenario</summary>

- **Given** `contractMerge2` and the per-brand enablement are retired, and a 2027+ agreement of ALFA, BETA or GAMA
- **When** it is fetched without the `contractMerge2` querystring
- **Then** the response is the v2 algorithm (merged) result
- **And** `contractMerge2` is no longer in the API Gateway cache key
- **And** a 2026 agreement still returns today's result, from the v1 algorithm
- **And** the retirement happens 2 weeks after the last brand's enablement with no rollback

</details>

**Automated tests**

- `retirement e2e and cache-key guard specs, updated in the retirement PR`
  - `it("should return the v2 algorithm result for a 2027+ ALFA, BETA or GAMA agreement without the querystring"); // T28`
  - `it("should still return the v1 algorithm result for a 2026 agreement"); // T28`
  - `it("should assert contractMerge2 is no longer in cacheKeyParameters"); // T28`
  - `it("should build the v2 SKU routes' offers from the merged agreement for a 2027+ agreement without the querystring, with contractMerge2 gone from the v2 cacheKeyParameters"); // T28`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-71: If a fetched 2027+ contract lacks a mandatory field, then the agreement shall be rejected on the v1 routes, events and orders with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` before any later rule runs
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school whose Remessa has a line with no SKU code
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has one entry under the Venda's id with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, naming the contract and the missing field
- **And** no later rule's rejection code is reported for that agreement, even when a later rule would also fail
- **And** a contract with no id or no lines list, or a line with no quantity or price, is rejected the same way
- **And** a 2027 B2B Venda with a line missing its price is rejected the same way
- **And** the v1 SKU GETs answer 422 with the same entry

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`
  - `it("should report no violation when every contract has an id and a lines list and every line has a SKU code, quantities and a price"); // T4`
  - `it.each(["contract id", "lines list", "line SKU code", "line sold quantity", "line bonified quantity", "line unit price"])("should report the contract and the missing field with the mandatory field code when a B2C contract misses its %s"); // T4`
  - `it("should report a B2B Venda line missing its price with the mandatory field code"); // T4`
  - `it("should report a missing field and an invalid targetUser together, each with its own code"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should reject with only the mandatory field code, running no later check, when a fetched contract misses a mandatory field"); // T7`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should map the brand's supplementary field and every mandatory field into ContractInput"); // T7`
  - `it("should map the brand's supplementary field and every mandatory field into ContractInput"); // T9`
  - `it("should map the brand's supplementary field and every mandatory field into ContractInput"); // T11`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the test calls the rule directly.

### UTAC-72: While a v2 SKU request has no `contractMerge2` (before the brand's enablement) or has `contractMerge2=false`, the v2 listing and detail shall behave exactly as today
<details>
<summary>Scenario</summary>

- **Given** a 2027 ALFA B2C agreement with a Venda, a Remessa and a Bonificado, before ALFA enablement
- **When** `GET /v2/schools/{docNumber}/sales-agreements/{id}/skus` and `.../skus/{sku}` are called without `contractMerge2`, and again with `contractMerge2=false`
- **Then** every response equals today's v2 output, built from the v1 sibling-contract fetch

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(["absent", "false", "1", "TRUE", "empty"])("should answer both v2 routes as before when contractMerge2 is %s, or anything but the literal true"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
  - `it("should not ask for the merged agreement when the opt-in is false and the brand is not enabled"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
  - `it("should load the offer sources from today's sibling-contract fetch when the router does not ask for the merge"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-73: When a brand has been enabled by deploy, a 2027 v2 SKU request without `contractMerge2` shall return the offers built from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** the ALFA enablement deploy is live and the cache TTL has passed
- **When** the v2 listing of a 2027 ALFA B2C agreement is called without `contractMerge2`
- **Then** the response equals the same call with `contractMerge2=true`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
  - `it("should ask for the merged agreement without the opt-in once the brand is enabled"); // T29`
- `enablement e2e specs, one per brand PR`
  - `it("should return the merged offers on the v2 listing of a 2027 agreement without contractMerge2 once the brand is enabled"); // T20`
  - `it("should return the merged offers on the v2 listing of a 2027 agreement without contractMerge2 once the brand is enabled"); // T21`
  - `it("should return the merged offers on the v2 listing of a 2027 agreement without contractMerge2 once the brand is enabled"); // T22`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
