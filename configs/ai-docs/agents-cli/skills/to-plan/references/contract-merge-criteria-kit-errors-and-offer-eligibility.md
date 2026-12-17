# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Kit errors and offer eligibility

### UTAC-94: If a kit line breaks a SKU-level rule, then the v2 detail of that kit SKU shall answer 400
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K is absent from the Remessa
- **When** the v2 detail of K is called with `contractMerge2=true`
- **Then** it answers 400

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer 400 on the detail of a kit that breaks a SKU-level rule"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-95: If a kit line breaks a SKU-level rule, then a non-shrinked child of that kit also present standalone shall be dropped too
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with non-shrinked child C1, is absent from the Remessa
- **And** C1 is also a standalone line that breaks no rule
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** no offer of C1 is in `data.successes`, neither through K nor standalone

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should give each non-shrinked child of a kit that breaks a SKU-level rule its own data.errors entry, also when that child is sold standalone, a 400 on its detail and no offer through that kit"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should report a failed kit's violation under the kit and under each of its non-shrinked children, and keep a shrinked child's standalone line"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-96: When a 2027 B2B Venda is read on the v2 listing with `contractMerge2=true`, it shall build the offers from that Venda alone
<details>
<summary>Scenario</summary>

- **Given** a 2027 ALFA B2B school with Venda V
- **When** the v2 listing of V is called with `contractMerge2=true`
- **Then** every offer comes from V's SKUs and every offerId starts with `V:`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should build the offers of a 2027 B2B agreement from its own Venda, with that Venda's id as salesContractLegacyId, when contractMerge2 is true"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-97: When a BETA 2027 B2C agreement is read on the v2 listing with `contractMerge2=true`, it shall build the offers from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** a BETA 2027 B2C agreement with a Venda, a Remessa and a Bonificado
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offers equal those built from that brand's merged agreement

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(["ALFA", "BETA", "GAMA"])("should build the %s offers of the listing and the detail from the merged agreement when contractMerge2 is true for a 2027 agreement"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-98: When a 2026 agreement is read on a v2 SKU route with `contractMerge2=true`, it shall answer exactly as today
<details>
<summary>Scenario</summary>

- **Given** a 2026 ALFA B2C agreement
- **When** the v2 listing and the v2 detail are called with `contractMerge2=true`
- **Then** every response equals the same call without `contractMerge2` before this initiative

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer both v2 routes as before for a 2026 or earlier agreement, even with contractMerge2 true"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
  - `it("should fall back to today's sibling-contract fetch for a 2026 or earlier agreement when the router asks for the merge"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-99: When another SKU of the merged agreement breaks a SKU-level rule, the v2 detail of a SKU that breaks no rule shall answer 200
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where Venda student SKU Z is absent from the Remessa and SKU W breaks no rule
- **When** the v2 detail of W is called with `contractMerge2=true`
- **Then** it answers 200

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(SKU_LEVEL_CODES)("should answer 400 on the detail of a SKU rejected with %s, and 200 on the detail of another SKU W that breaks no rule"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-100: If a SKU has a blank or out-of-range `targetUser`, then the v2 listing shall still report the later rules' violations on the other SKUs
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where SKU T has a blank `targetUser`
- **And** Venda student SKU Z is absent from the Remessa
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** it has a `data.errors` entry for Z carrying `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should still report the later rules' violations on the other SKUs when one SKU is dropped for a blank targetUser"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should drop every line of a SKU with a blank or out-of-range targetUser before mergeRepeatedSkuLines and report it under that SKU"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-101: If a kit line breaks a SKU-level rule, then the v2 listing shall return no offer through that kit
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with non-shrinked children C1 and C2 sold nowhere else, is absent from the Remessa
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** no offer of C1 or C2 comes from K

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should give each non-shrinked child of a kit that breaks a SKU-level rule its own data.errors entry, also when that child is sold standalone, a 400 on its detail and no offer through that kit"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
