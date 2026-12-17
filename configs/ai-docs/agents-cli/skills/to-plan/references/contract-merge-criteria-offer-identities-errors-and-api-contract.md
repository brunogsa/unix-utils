# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Offer identities, errors, and API contract

### UTAC-86: If a SKU has a blank or out-of-range `targetUser`, then the v2 listing shall drop only that SKU
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where SKU T has a blank `targetUser` and SKU W breaks no rule
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** it answers 200 with a `data.errors` entry for T carrying `AGREEMENT_INVALID_TARGET_USER`, and W in `data.successes`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(SKU_LEVEL_CODES)("should return a SKU rejected with %s as one data.errors entry counted in meta.totalErrors on the listing, with every other SKU's offers under data.successes"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should drop every line of a SKU with a blank or out-of-range targetUser before mergeRepeatedSkuLines and report it under that SKU"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-87: When the GAMA v2 listing is called with `contractMerge2=true`, it shall build every offerId on the Venda's legacy id
<details>
<summary>Scenario</summary>

- **Given** a 2027 GAMA B2C agreement with Venda V, a Remessa and a Bonificado that bonifies a student SKU
- **When** the GAMA v2 listing is called with `contractMerge2=true`
- **Then** every offerId starts with `V:`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should start every offerId of an GAMA 2027 B2C agreement with the Venda's legacy id, when its Bonificado bonifies a student SKU"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-88: If a SKU breaks a merge rule, then the v2 listing shall report it with the merge rule's code only, never with a code from the v2 offer build
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where student SKU Z is absent from the Remessa
- **And** Z would also hit `OFFER_CONFLICT_DIVERGENT_BONUSED` in the v2 offer build
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** Z has 1 `data.errors` entry carrying `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED` and no `OFFER_CONFLICT_*` code

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should report a SKU that breaks a merge rule with that rule's code only, never with OFFER_CONFLICT_DIVERGENT_BONUSED from the v2 offer build"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-89: If a v2 SKU route with `contractMerge2=true` is called with a B2C Remessa or Bonificado legacy id, then it shall answer 422 with `AGREEMENT_NOT_SALES_LEGACY_ID`
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Venda, a Remessa R and a Bonificado
- **When** the v2 listing and the v2 detail are called with R's legacy id and `contractMerge2=true`
- **Then** both answer 422 with `AGREEMENT_NOT_SALES_LEGACY_ID`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer 422 with AGREEMENT_NOT_SALES_LEGACY_ID on both v2 routes when called with a B2C Remessa or Bonificado legacy id"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-90: The OpenAPI shall declare `contractMerge2` as an optional boolean query parameter on both v2 SKU paths
<details>
<summary>Scenario</summary>

- **Given** the bundled OpenAPI
- **When** the contract tests send the v2 listing and the v2 detail with `contractMerge2=true`, with `contractMerge2=false`, and without it
- **Then** every variation validates

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should validate contractMerge2 variations on both v2 SKU endpoints"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-91: When a v2 SKU route answers an agreement-level rejection through the API Gateway, the caller shall receive 422 with the `SalesAgreementRejected` body, not 500
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Venda and no Remessa
- **When** the v2 listing and the v2 detail are called through the API Gateway with `contractMerge2=true`
- **Then** both callers receive 422 with `{message, id, brandSlug, dataQualityErrors}` carrying `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should declare the 422 response on the v2 listing, as the v2 detail already does"); // T29`
- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should return 422 from both v2 SKU routes on a rejected agreement, not 500"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-92: The cache-key guard test shall fail when `contractMerge2` is missing from the `cacheKeyParameters` of either v2 SKU GET
<details>
<summary>Scenario</summary>

- **Given** `contractMerge2` removed from the v2 listing's `cacheKeyParameters`
- **When** `docs/test/integrator/endpoints/cache-key-parameters.spec.ts` runs
- **Then** it fails naming the v2 listing

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should fail naming the v2 SKU GET whose cacheKeyParameters lack contractMerge2"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-93: If a kit line breaks a SKU-level rule, then the v2 listing shall report one `data.errors` entry per affected SKU, so a kit with only shrinked children gets 1 entry, keyed on the kit SKU
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with shrinked children C1 and C2, is absent from the Remessa
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** it has 1 `data.errors` entry with `sku` K carrying `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should return 1 data.errors entry keyed on the kit SKU when a kit with only shrinked children breaks a SKU-level rule"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should report a failed kit's violation under the kit and under each of its non-shrinked children, and keep a shrinked child's standalone line"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
