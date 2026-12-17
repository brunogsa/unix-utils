# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Grade rollups and B2B agreements

### UTAC-34: When a grade of a 2027+ agreement has bonified teacher SKUs but no bonified student SKU, its `bonused[]` shall hold the TEACHER count and STUDENT, COORDINATOR and OTHER at 0
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 B2C merged agreement with a grade whose only bonified SKUs are teacher SKUs
- **When** it is listed with `contractMerge2=true`
- **Then** the grade's `bonused[]` holds the TEACHER count and STUDENT 0, COORDINATOR 0 and OTHER 0

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
  - `it("should list the TEACHER count and STUDENT, COORDINATOR and OTHER at 0 when a grade has bonified teacher SKUs only"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-35: When the Venda of a 2027 merged agreement lists the same grade code twice in one segment, the merged agreement shall report that grade once with the summed student count
<details>
<summary>Scenario</summary>

- **Given** a 2027 merged agreement whose Venda lists grade 11 twice in one segment, with 45 and 8 students
- **When** it is listed with `contractMerge2=true`
- **Then** grade 11 appears once in that segment with `estimatedStudentCount` 53
- **And** a 2026 agreement with the same shape keeps today's output, one entry for grade 11

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
  - `it("should report a grade code shared by several SKUs once, with their student counts summed"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-36: When a ALFA, BETA or GAMA B2B agreement is listed, its grades shall be derived from its final SKUs by the same rule as a merged B2C agreement
<details>
<summary>Scenario</summary>

- **Given** separately: a 2027 ALFA B2B Venda, a 2027 BETA B2B Venda and a 2027 GAMA B2B Venda
- **When** listed with `contractMerge2=true`
- **Then** for each, `contractedSegmentsAndGrades` is derived from the Venda's kit-level and standalone SKUs, never kit children
- **And** the four `bonused[]` entries and the one-entry-per-grade-code rule apply as on a merged B2C agreement

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
  - `it("should derive the same grades from the same final SKUs whether they came from a merged B2C agreement or a single B2B Venda"); // T6`
  - `it("should count kit-level SKUs and standalone SKUs with no kit parent, and never a kit child"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should derive grades on the agreement listing from kit-level and standalone SKUs, without unpacking kits"); // T7`
  - `it("should unpack kits on listSkus and getSku only when the brand's unpacking feature flag or forceProductUnpacking is on"); // T7`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should fetch kit children only on the SKU paths"); // T7`
  - `it("should fetch kit children only on the SKU paths"); // T9`
  - `it("should fetch kit children only on the SKU paths"); // T11`
  - `it("should report the brand's own unpacking feature flag"); // T7`
  - `it("should report the brand's own unpacking feature flag"); // T9`
  - `it("should report the brand's own unpacking feature flag"); // T11`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-37: When a B2B school has Vendas, the listing endpoint shall return each Venda as its own SALES agreement
<details>
<summary>Scenario</summary>

- **Given** a B2B school with 2 Vendas, one of them 100% bonified
- **When** listed with `contractMerge2=true`
- **Then** 2 SALES are returned, each with its own legacy id, no merge, no pair search

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should return a B2B Venda as a set of its own, with no Remessa or Bonificado"); // T4`
- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
  - `it("should return each B2B Venda as its own agreement, without merging other contracts or their SKUs into it"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2BCombinations)("should accept a B2B Venda holding a %s SKU, %s, with repeated lines %s"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-38: Where a B2B Venda holds a sold teacher, coordinator or other SKU, the agreement shall be accepted and a warning logged
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2B Venda with sold teacher items
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is returned and a warning log names the SKU

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
  - `it("should accept a sold teacher, coordinator or other SKU and return a warning for the base to log"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should log every warning translateB2BContract returns"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the test calls the rule directly.

### UTAC-39: When a 2027 B2B Venda is 100% bonified with student and teacher items, the listing shall return it without error
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2B Venda with every item bonified, holding student and teacher SKUs
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** it is returned in `successes` as its own SALES and `errors` is empty

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
  - `it("should return a 100 percent bonified Venda with student and teacher items without error"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2BCombinations)("should accept a B2B Venda holding a %s SKU, %s, with repeated lines %s"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the test calls the rule directly.
