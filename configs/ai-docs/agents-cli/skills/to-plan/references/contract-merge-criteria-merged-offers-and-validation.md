# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Merged offers and validation

### UTAC-74: When the v2 listing is called with `contractMerge2=true`, it shall build the offers from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C agreement with Venda V, a Remessa and Bonificado B
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offers come from the merged kit-level and standalone SKUs, with `isShrinked` kept, plus the nested children of each kit

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should ask Protheus for nested kit child details, whatever the unpacking and KIT_CHILD_DETAILS flags, when the query forces them"); // T29`
- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(["ALFA", "BETA", "GAMA"])("should build the %s offers of the listing and the detail from the merged agreement when contractMerge2 is true for a 2027 agreement"); // T29`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should return a SkuOfferSources with the kit-level and standalone merged SKUs, isShrinked kept, nestedChildSkusByKit and the Venda's id as salesContractLegacyId"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
  - `it.each(["ALFA", "BETA", "GAMA"])("should ask the %s v2 use case for the merged agreement when the controller passes isContractMerge2OptedIn true"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
  - `it("should load the offer sources from the merged agreement when the router asks for the merge"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`, `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-75: When a SKU is sold in the Venda and bonified in the Bonificado with the same SKU, grade and targetUser, the v2 listing shall return 1 offer with the sold quantity and price and the bonified amount in `bonused`
<details>
<summary>Scenario</summary>

- **Given** standard student SKU S, grade G, sold 79 at price P in the Venda, bonified 10 in the Bonificado, 79+ in the Remessa
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** S has exactly 1 offer, offerId `<Venda legacyId>:G:STUDENT:<S's product legacyId>`, with quantity 79 and price P
- **And** that offer's `bonused` holds the 10 bonified units and its `isBonification` is false

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should return 1 offer with the sold quantity and price and the bonified units in bonused, isBonification false, when a SKU is sold and bonified with the same grade and target user"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-76: When a standalone SKU is sold in the Venda with one grade and bonified in the Bonificado with another, the v2 listing shall return 2 offers
<details>
<summary>Scenario</summary>

- **Given** standalone standard student SKU S, sold in the Venda with grade X and bonified in the Bonificado with grade Y
- **And** the flag off, and S in the Remessa at or above its Venda quantity
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** S has 2 offers, `<Venda legacyId>:X:STUDENT:<S's product legacyId>` and `<Venda legacyId>:Y:STUDENT:<S's product legacyId>`, and no `data.errors` entry

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should return two offers, the Venda's first, and no data.errors entry when a standalone SKU is sold in the Venda with one grade and bonified in the Bonificado with another"); // T31`
  - `it("should report a SKU whose Venda and Bonificado lines differ in grade and in discipline as one AGREEMENT_SKU_LINES_CONFLICT data.errors entry"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should keep both lines of a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another, without a lines conflict"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-77: If the merged agreement breaks an agreement-level rule, then both v2 SKU routes shall answer 422
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Venda and no Remessa
- **When** the v2 listing and the v2 detail of one of its SKUs are called with `contractMerge2=true`
- **Then** both answer 422 with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`
- **And** no offer is returned

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer 422 listing every violation on both v2 routes when a contract-set or agreement-level code rejects the agreement"); // T29`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should reject the whole agreement on any merge violation for the v2 SKU routes, a SKU-level one or a grade clash included, until Task 31 reports SKU-level violations per SKU"); // T29`
  - `it("should still reject the whole agreement on a contract-set or agreement-level violation for the v2 SKU routes"); // T29`
- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should declare the 422 response on the v2 listing, as the v2 detail already does"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-78: If one SKU of the merged agreement breaks a SKU-level rule, then the v2 listing shall report only that SKU in `data.errors` and keep the others in `successes`
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where Venda student SKU Z is absent from the Remessa and SKU W breaks no rule
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** it answers 200 with 1 `data.errors` entry for Z carrying `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED`, and `meta.totalErrors` counts it
- **And** Z is absent from `data.successes` and W is in it

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(SKU_LEVEL_CODES)("should return a SKU rejected with %s as one data.errors entry counted in meta.totalErrors on the listing, with every other SKU's offers under data.successes"); // T31`
  - `it("should carry the SKU's product legacyId on each data.errors entry"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should return each SKU-level violation in skuViolations under its SKU, with that SKU's product legacyId, and drop only that SKU from the offer sources"); // T31`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
  - `it("should pass the merged skuViolations through to data.errors on the listing and to a 400 on the detail"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
