# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## GAMA offers, fetch errors, and grade clashes

### UTAC-102: When an GAMA 2027 B2C agreement is read on the v2 listing with `contractMerge2=true`, it shall build the offers from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 B2C agreement with a Venda, a Remessa and a Bonificado
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offers equal those built from that brand's merged agreement

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(["ALFA", "BETA", "GAMA"])("should build the %s offers of the listing and the detail from the merged agreement when contractMerge2 is true for a 2027 agreement"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-103: If a fetched 2027+ contract lacks a mandatory field, then both v2 SKU routes shall answer 422 with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school whose Remessa has a line with no SKU code
- **When** the v2 listing and the v2 detail of one of its SKUs are called with `contractMerge2=true`
- **Then** both answer 422 with the `SalesAgreementRejected` body, carrying `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` and naming the contract and the missing field
- **And** no offer and no later rule's code is returned

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer 422 with AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING, naming the contract and the missing field, on both v2 routes when a fetched contract lacks a mandatory field"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-104: If a contract fetch fails on the v2 listing, then the listing shall answer 422 without retrying the fetch
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school whose Remessa fetch times out
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the Remessa is fetched once, with no retry
- **And** the listing answers 422 with the `SalesAgreementRejected` body carrying `ERP_TIMEOUT_ERROR` on the Venda's id
- **And** a 5xx answers 422 with `ERP_SERVER_INTERNAL_ERROR`, and any other cause answers 422 with `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED`
- **And** a 2027 B2B Venda whose own-items fetch fails for another cause answers 422 with `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED`, with no retry

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(FETCH_FAILURE_CODES)("should answer 422 with %s on the v2 listing, fetching the failed contract once with no retry"); // T29`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should read the contracts without retries when the v2 listing asks for disableRetry"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-105: If a contract fetch keeps failing on the v2 detail, then the detail shall answer 422 after its default retry
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school whose Remessa fetch times out on every attempt
- **When** the v2 detail of one of its SKUs is called with `contractMerge2=true`
- **Then** the Remessa fetch is retried as the v2 detail retries it today
- **And** the detail then answers 422 with the `SalesAgreementRejected` body carrying `ERP_TIMEOUT_ERROR` on the Venda's id
- **And** a 2027 B2B Venda whose own-items fetch keeps failing for another cause answers 422 with `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED` after the same retry

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(FETCH_FAILURE_CODES)("should answer 422 with %s on the v2 detail after the detail's default retry"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-106: While the `isSupplementary` flag is on, a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another shall still give 2 offers on the v2 listing
<details>
<summary>Scenario</summary>

- **Given** `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on
- **And** standalone student SKU S, sold in the Venda with grade X and bonified in the Bonificado with grade Y
- **And** both lines of S with a blank Protheus `isSupplementary`
- **And** S in the Remessa at or above its Venda quantity
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** S has 2 offers, `<Venda legacyId>:X:STUDENT:<S's product legacyId>` and `<Venda legacyId>:Y:STUDENT:<S's product legacyId>`, and no `data.errors` entry
- **And** S's `isSupplementary` is `false`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should still return two offers, each with isSupplementary false, for a SKU sold in the Venda with one grade and bonified in the Bonificado with another when the isSupplementary flag is on and both lines carry a blank isSupplementary"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should keep both lines of a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another, without a lines conflict"); // T31`
  - `it("should skip grade and isSupplementary, and still compare discipline, when it compares the Venda and Bonificado lines of a SKU that differ in grade, for the v2 SKU routes"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-107: If a kit line breaks a SKU-level rule, then a shrinked child of that kit also present standalone shall keep its own offer
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with shrinked child C2, is absent from the Remessa
- **And** C2 is also a standalone line that breaks no rule
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** C2's standalone offer is in `data.successes`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should keep the standalone offer of a shrinked child of a kit that breaks a SKU-level rule"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should report a failed kit's violation under the kit and under each of its non-shrinked children, and keep a shrinked child's standalone line"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
