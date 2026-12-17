# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Kit children and supplementary precedence

### UTAC-108: If a kit line breaks a SKU-level rule, then each non-shrinked child of that kit shall get its own `data.errors` entry on the v2 listing and a 400 on its v2 detail
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with non-shrinked children C1 and C2, is absent from the Remessa
- **And** C1 is also a standalone line that breaks no rule, and C2 is sold nowhere else
- **When** the v2 listing, and the v2 details of C1 and C2, are called with `contractMerge2=true`
- **Then** the listing has 3 `data.errors` entries, with `sku` K, C1 and C2, each carrying `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED`
- **And** the v2 detail of C1 and the v2 detail of C2 each answer 400

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should give each non-shrinked child of a kit that breaks a SKU-level rule its own data.errors entry, also when that child is sold standalone, a 400 on its detail and no offer through that kit"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should report a failed kit's violation under the kit and under each of its non-shrinked children, and keep a shrinked child's standalone line"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-109: While the `isSupplementary` flag is on, a grade-clash SKU whose Venda and Bonificado lines differ in `isSupplementary` shall take the Venda line's value on the v2 listing
<details>
<summary>Scenario</summary>

- **Given** `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on
- **And** standalone student SKU S, sold in the Venda with grade X and `isSupplementary=true`
- **And** S bonified in the Bonificado with grade Y and `isSupplementary=false`
- **And** S in the Remessa at or above its Venda quantity
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** S has 2 offers and no `data.errors` entry
- **And** S's `isSupplementary` is `true`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should give both offers the Venda line's isSupplementary true when the isSupplementary flag is on and that SKU's Bonificado line, with another grade, carries false"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should skip grade and isSupplementary, and still compare discipline, when it compares the Venda and Bonificado lines of a SKU that differ in grade, for the v2 SKU routes"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
