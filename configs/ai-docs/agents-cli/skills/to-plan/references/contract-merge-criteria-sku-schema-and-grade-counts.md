# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## SKU schema and grade counts

### UTAC-28: The OpenAPI SKU schema shall declare `isSupplementary` as an optional boolean in the shared SKU schema, described as always sent by ALFA, BETA and GAMA and omitted by DELTA, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** the bundled OpenAPI
- **When** the SKU schema is read and SKU responses are validated against it
- **Then** `isSupplementary` is declared as an optional boolean, and its description says ALFA, BETA and GAMA always send it and DELTA omits it
- **And** the ALFA, BETA and GAMA mapper unit tests assert their SKUs carry `isSupplementary`, and DELTA SKUs do not
- **And** an DELTA SKU without `isSupplementary` passes validation, and a SKU with a non-boolean value fails

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should declare isSupplementary as an optional boolean described as sent by ALFA, BETA and GAMA and omitted by DELTA"); // T1`
  - `it("should accept an DELTA SKU that carries no isSupplementary"); // T1`
  - `it("should reject a SKU whose isSupplementary is present and not a boolean"); // T1`
- `core/test/modules/sales-agreements mapper specs for ALFA, BETA and GAMA`
  - `it("should carry isSupplementary on every ALFA, BETA and GAMA SKU and on no DELTA SKU"); // T23`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-29: The OpenAPI SKU schema shall declare `quantity` with minimum 0 as an optional property in the shared SKU schema, described as always sent by ALFA, BETA and GAMA and omitted by DELTA, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** the bundled OpenAPI
- **When** the SKU schema is read and SKU responses are validated against it

- **Then** `quantity` is declared optional with minimum 0 and documented as the sold quantity only
- **And** its description says ALFA, BETA and GAMA always send it and DELTA omits it

- **And** the ALFA, BETA and GAMA mapper unit tests assert their SKUs carry `quantity`, and DELTA SKUs do not
- **And** an DELTA SKU without `quantity` passes validation, and a SKU with `quantity` -1 fails

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should declare quantity as optional with minimum 0, described as sent by ALFA, BETA and GAMA and omitted by DELTA"); // T24`
  - `it("should accept an DELTA SKU that carries no quantity"); // T24`
  - `it("should reject a SKU whose quantity is -1"); // T24`
- `core/test/modules/sales-agreements mapper specs for ALFA, BETA and GAMA`
  - `it("should carry quantity on every ALFA, BETA and GAMA SKU and on no DELTA SKU"); // T24`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-30: The SKU endpoints shall not return `returnable`, and the OpenAPI SKU schema shall not declare it, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** a 2026 or 2027 agreement
- **When** `/skus` or `/skus/{sku}` is called
- **Then** no SKU carries `returnable`, and the OpenAPI SKU schema has no `returnable` property

</details>

**Automated tests**

- `core/test/modules/sales-agreements mapper specs for ALFA, BETA and GAMA`
  - `it("should not return or declare returnable on any year"); // T24`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-31: An GAMA SKU shall have `isBonification` true only when all of its units are bonified, otherwise false, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** an GAMA agreement whose Hub SKU has sold units and bonified units
- **When** `/skus` or `/skus/{sku}` is called
- **Then** the SKU has `isBonification=false`, whatever `isSellable` the Hub sends
- **And** an GAMA SKU with bonified units only has `isBonification=true`, whatever `isSellable` the Hub sends

</details>

**Automated tests**

- `core/test/modules/sales-agreements mapper specs for ALFA, BETA and GAMA`
  - `it("should set GAMA isBonification true only when all units are bonified, on every year"); // T25`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-32: When a grade has only teacher, coordinator or other SKUs, the listing endpoint shall return it with `estimatedStudentCount` 0 and pass OpenAPI validation
<details>
<summary>Scenario</summary>

- **Given** a merged agreement with a grade holding only teacher, coordinator and other SKUs, and OpenAPI validation on (stage)
- **When** listed with `contractMerge2=true`
- **Then** the grade is returned with `estimatedStudentCount` 0 and the agreement is not rejected for it

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
  - `it("should give estimatedStudentCount 0 to a grade whose SKUs are only teacher, coordinator or other SKUs"); // T6`
- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should accept estimatedStudentCount 0 for every grade"); // T1`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`, `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-33: When a grade of a 2027+ agreement has no bonified SKU, the listing endpoint shall return the grade with `bonused` holding STUDENT, TEACHER, COORDINATOR and OTHER at 0 and pass OpenAPI validation
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 merged agreement with a grade whose SKUs are all sold, and OpenAPI validation turned on
- **When** it is listed with `contractMerge2=true`
- **Then** the grade's `bonused` holds exactly four entries, STUDENT, TEACHER, COORDINATOR and OTHER, each 0, and the agreement is not rejected for it
- **And** a 2026 agreement with the same shape keeps today's `bonused` output

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
  - `it("should list STUDENT, TEACHER, COORDINATOR and OTHER at 0 in bonused when a grade has no bonified SKU"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.
