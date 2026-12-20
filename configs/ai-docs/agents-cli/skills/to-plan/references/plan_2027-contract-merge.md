---
# performance-check budget override, approved by the user 2026-11-21.
# The criteria, delivery and task breakdowns all live in this file.
words-budget: 32768
lines-budget: 2048
---

# Plan: one merged SALES agreement per 2027 B2C school (ALFA, BETA, GAMA)

Spec: the companion contract-merge example in [to-spec](../../to-spec/SKILL.md)

Linear: `https://linear.example/acme/project/contract-merge`

LLD (PT-BR, owns structure, contracts, error codes, flows and phases): `docs/designs/sales-agreements_2027-contract-merge_lld.md` in the implementation repository. This plan recaps it. The code design below (the base use case and the pure pipeline functions) refines the LLD's single merge function, and the LLD follows in its own update.

## Contents

- [Executive Summary](#executive-summary)
- [Glossary](#glossary)
- [AS-IS](#as-is)
- [TO-BE](#to-be)
  - [Architecture](#architecture)
  - [Interfaces & Boundaries](#interfaces--boundaries)
  - [General Flow](#general-flow)
- [Testable Acceptance Criteria](#testable-acceptance-criteria)
- [PR Breakdown](#pr-breakdown)
- [Open Questions](#open-questions)
- [Task Breakdown](#task-breakdown)
- [Files to Create or Modify](#files-to-create-or-modify)
- [Threat Model](#threat-model)
- [Technical Decisions](#technical-decisions)

## Executive Summary

The Integrator will return one merged SALES agreement per 2027 B2C school, by merging its Venda, Remessa and optional Bonificado contracts, for ALFA, BETA and GAMA. The delivery is 20 tasks in 17 pull requests.

Rename today's use cases to the v1 algorithm to preserve 2026 behavior. The v2 algorithm is one base use case, `BaseProtheusMergedAgreementUseCase`, with one child per brand over a pipeline of pure functions. A request opts in with `contractMerge2=true`, or a brand is enabled by a code constant shipped in its own deploy.

Any violation rejects the whole agreement through one `SalesAgreementRejectedError` (422, non-retryable). A shadow test proves each brand before its enablement deploy, in the order ALFA, BETA, GAMA.

Prod check after deploy: no

## Glossary

- **B2B agreement** is the Venda (SALES) on its own for a business-to-business school.

- **B2C agreement** combines the Venda (SALES), the Remessa (SHIPMENT), and an optional Bonificado (BONUS) for a business-to-consumer school.

- **BKO** is the Backoffice application that reads school agreements for administrative operations.

- **Integrator** is the service that reads school agreements from the brands' contract systems and publishes changes to downstream systems.

- **Protheus** is the enterprise resource planning system for ALFA, BETA and GAMA. GAMA exposes its Protheus contracts through the hub.

- **SKU** means stock-keeping unit and identifies a kit, a child item or a standalone item.

- **v1 algorithm** reads contracts using the original implementation.

- **v2 algorithm** merges contracts for year 2027 or later when the request supplies `contractMerge2=true` or the brand is enabled. Algorithm versions are independent of HTTP route versions.

See the [Extended Glossary](#extended-glossary) for additional definitions.

---
## AS-IS

```mermaid
flowchart TD
  callers["Agreement API, sync and order callers"] --> current["ALFA, BETA and GAMA use cases"]
  current --> protheus["ALFA and BETA Protheus"]
  current --> hub["GAMA hub"]
```

The original use cases and their callers are listed in [the v1 algorithm rename task](#2-done-rename-todays-use-cases-to-the-v1-algorithm-structure-only), with paths under `core/src/modules/sales-agreements/` and `core/src/modules/orders/`. The GAMA SKU use case does not extend the shared Protheus bases.

The integrator-middleware validates requests against OpenAPI before the controller runs.

---
## TO-BE

### Architecture

```mermaid
flowchart TD
  subgraph trust_public["trust: public internet"]
    bko["BKO (own API key)<br/>and scripts (separate API key)"]
    web["Protheus webhooks"]
  end
  subgraph trust_aws["trust: AWS account"]
    gw["API Gateway<br/>cache key adds contractMerge2"]
    mw["integrator-middleware<br/>OpenAPI validation"]
    ctrl["Controller and sync consumers<br/>fork by brand"]
    ctrlV2["controller-v2 and the v2 SKU router<br/>/v2 skus listing and detail, fork by ERP"]
    v1["v1 algorithm use cases<br/>today's code"]
    v2["merge v2 algorithm<br/>BaseProtheusMergedAgreementUseCase, one child per brand"]
    pureFunctions["Pure pipeline functions<br/>merge-contracts/"]
    snap[("Snapshot table<br/>DynamoDB")]
  end
  subgraph trust_erp["trust: ERP"]
    erp["Protheus ALFA, BETA, GAMA hub"]
  end
  bko --> gw --> mw --> ctrl
  mw --> ctrlV2
  web --> mw
  ctrl -->|"default"| v1
  ctrl -->|"opt-in or enabled brand"| v2
  ctrlV2 -->|"default: today's sibling-contract fetch"| v1
  ctrlV2 -->|"opt-in or enabled brand: merged offer sources"| v2
  v1 --> erp
  v2 --> erp
  v2 --> pureFunctions
  ctrl --> snap
```

The base use case owns the pure pipeline, with one child per brand that fetches and maps contracts. The v1 algorithm handles legacy requests.

### Interfaces & Boundaries

The controller accepts literal `contractMerge2=true`, and the gateway includes it in the cache key. Each brand is enabled by a code constant in its own deploy. Callers supply the brand and existing listing or SKU parameters.

The brand children map external contracts to `ContractInput`. Pure functions take domain types and booleans, while the base reads configuration and logs warnings. The snapshot table stores previously published SKUs, and the new `isSupplementary` field changes every SKU hash, causing one UPDATE wave on the first sync.

### General Flow

```mermaid
flowchart TD
  read["Route request"] -->|"Not opted in or before 2027"| legacy["v1 algorithm"]
  read -->|"2027+ and opted in or enabled"| fetch["Fetch and map contracts"]
  fetch --> validate["Validate required fields and contract set"]
  validate -->|"Valid"| merge["Merge B2C or translate B2B"]
  validate -->|"Invalid"| reject["Reject agreement"]
  merge --> output["Project agreement or SKU output"]
  merge -->|"Agreement violation"| reject
```

The v1 GET routes, events and orders reject the whole agreement through `SalesAgreementRejectedError` (422, non-retryable) with one callback classifier. On the v2 SKU routes, an agreement-level code answers 422 and a SKU-level code drops only its SKU.

Technical failures while reading related contracts report the ERP error code with no retry on the listing. Sync consumers retry and then send the message to the DLQ with no callback. See the [pipeline implementation details](#pipeline-implementation-details) for signatures and per-step behavior.

---
## Testable Acceptance Criteria

<details>
<summary>How evidence is scored</summary>

| Score | What we have |
|---|---|
| 1/7 | Someone says it works. |
| 2/7 | We can point to the code or documentation supporting the claim. |
| 3/7 | We can walk through exactly how the behavior occurs. |
| 4/7 | A test calls the implementation directly and checks the result. |
| 5/7 | We use the product as a caller would, with external dependencies simulated or controlled. |
| 6/7 | We exercise the behavior against real external systems outside production. |
| 7/7 | We verify the behavior in production after deployment. |

</details>

### Happy Path

#### UTAC-2: When a brand has been enabled by deploy, a 2027 GET without the querystring shall return the v2 algorithm result and 2026 shall stay on the v1 algorithm
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the ALFA enablement deploy is live and the cache TTL has passed
- **When** a 2027 ALFA GET is called without `contractMerge2`, and a 2026 GET likewise
- **Then** the 2027 response equals the v2 algorithm output and the 2026 response equals the v1 algorithm output

</details>

<details>
<summary>Automated tests</summary>

- `enablement e2e specs, one per brand PR`
  - `it("should return the v2 algorithm for a 2027 GET without the querystring and the v1 algorithm for 2026 once the brand is enabled"); // T20`
  - `it("should return the v2 algorithm for a 2027 GET without the querystring and the v1 algorithm for 2026 once the brand is enabled"); // T21`
  - `it("should return the v2 algorithm for a 2027 GET without the querystring and the v1 algorithm for 2026 once the brand is enabled"); // T22`

</details>

<details>
<summary>Proofs</summary>

- Test results showing 2027 defaults to v2 after brand enablement and 2026 stays on v1.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-4: When a 2027 B2C school with a Venda and a Remessa (and optionally a Bonificado) is listed with `contractMerge2=true`, the listing endpoint shall return 1 SALES agreement with the Venda's id, header from the Venda and grades from the merged SKUs
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an ALFA 2027 B2C school with 1 Venda, 1 Remessa and 1 Bonificado
- **When** `GET /v1/schools/{CNPJ}/sales-agreements?contractMerge2=true`
- **Then** `successes` holds exactly 1 SALES whose id is the Venda's legacy id
- **And** its header fields equal the Venda's, and `contractedSegmentsAndGrades` is derived from the SKUs of all three contracts

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should return the B2C Venda, Remessa and Bonificado as one set"); // T4`
- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should group the Venda, Remessa and Bonificado lines of each kit-level SKU code under that code, by source contract"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should return one SALES agreement with the Venda id and header from a B2C Venda, Remessa and Bonificado"); // T6`
  - `it("should throw MergeInputNotB2CError when any contract it receives is B2B"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`
  - `it("should list the merged agreement under successes when every check passes"); // T7`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should fetch the Venda and its related contracts of the same CNPJ, year and business model"); // T7`
  - `it("should fetch the Venda and its related contracts of the same CNPJ, year and business model"); // T9`
  - `it("should fetch the Venda and its related contracts of the same CNPJ, year and business model"); // T11`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should return the v2 algorithm output when contractMerge2 is true for a 2027 agreement"); // T8`

</details>

<details>
<summary>Proofs</summary>

- Test results showing one SALES agreement has the Venda's id, header and merged grades.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `index-contract-set-by-sku.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-11: When a standard student SKU is sold in the Venda and bonified in the Bonificado, the merge shall return 1 SKU with separate sold and bonified quantities, the sold price and `isBonification=false`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** standard SKU X with 79 sold in the Venda and 10 bonified in the Bonificado, and in the Remessa with 79 or more
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** SKU X appears once, sold quantity 79, bonified quantity 10, sold price, `isBonification=false`

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should keep a Venda's sold line and bonified line of one SKU as two lines"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should return one SKU with separate sold and bonified quantities and the sold price when a standard student SKU is sold in the Venda and bonified in the Bonificado"); // T6`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a repeated student SKU has sold 79, bonified 10, the sold price and isBonification=false.

  - **Planned Evidence Score** - 4/7. Run `index-contract-set-by-sku.spec.ts` and `merge-b2c-contracts.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-12: When a supplementary SKU is bonified in the Venda, or a standard SKU is bonified in the Bonificado, the merge shall accept it and set `isBonification=true` when all its items are bonified
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU B fully bonified in the Venda, and SKU S fully bonified in the Bonificado
- **And** both are in the Remessa with enough quantity
- **And** with the flag on, B is sent as `isSupplementary=true` and S as `false`
- **And** separately, with the flag off, the placement sets those values
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** both SKUs are returned with `isBonification=true`, priced from their source contract, under either flag state

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should accept a supplementary student SKU bonified in the Venda"); // T5`
  - `it("should accept a standard student SKU bonified in the Bonificado"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should set isBonification true on a SKU whose units are all bonified"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing all-bonified SKUs retain source prices and isBonification=true under either flag state.

  - **Planned Evidence Score** - 4/7. Run `validate-sku-lines.spec.ts` and `merge-b2c-contracts.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-14: When the Remessa holds a bonified teacher, coordinator or other SKU, the merge shall include it with its `targetUser`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Remessa with a bonified TEACHER kit and a COORDINATOR kit, an otherwise valid agreement
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** both SKUs are returned with `isBonification=true` and their `targetUser`, and grade `bonused[]` counts them per `targetUser`
- **And** each has `quantity` 0, and `bonused` equal to its Remessa quantity

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should include the bonified teacher, coordinator and other SKUs of the Remessa with their targetUser"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing bonified Remessa staff SKUs retain targetUser and are counted in grade bonused[].

  - **Planned Evidence Score** - 4/7. Run `merge-b2c-contracts.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-22: The SKU endpoints shall expose `isSupplementary` for ALFA, BETA and GAMA exactly as Protheus sent it, on every contract year and with or without `contractMerge2`, and output `false` when Protheus sent none, except on the v2 algorithm's B2C 2027+ path with the flag off
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKUs with `isSupplementary` true, false and absent in the Protheus payload
- **When** fetched for a 2026 and a 2027 contract, with and without `contractMerge2=true`, and with the flag on
- **Then** each SKU shows the value Protheus sent, with no inference from placement
- **And** the SKU with no value is output as `false`
- **And** a 2026 or B2B contract, or a request served by the v1 algorithm, shows the value Protheus sent whatever the flag state
- **And** the v2 algorithm's B2C 2027+ path with the flag off is covered by the flag-off inference AC below
- **And** an DELTA SKU is unchanged and carries no `isSupplementary`

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
  - `it("should output isSupplementary as Protheus sent it, and false when it sent none, whatever FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is"); // T6`

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should output the classified isSupplementary on every B2C SKU and the value Protheus sent on every B2B SKU"); // T7`

- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should map the brand's supplementary field and every mandatory field into ContractInput"); // T7`
  - `it("should map the brand's supplementary field and every mandatory field into ContractInput"); // T9`
  - `it("should map the brand's supplementary field and every mandatory field into ContractInput"); // T11`

- `core/test/modules/sales-agreements mapper specs for ALFA, BETA and GAMA`
  - `it("should output isSupplementary as Protheus sent it on every year, and false when none was sent"); // T23`

</details>

<details>
<summary>Proofs</summary>

- Test results showing isSupplementary matches Protheus or defaults to false outside the flag-off B2C exception.

  - **Planned Evidence Score** - 4/7. Run `translate-b2b-contract.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-23: An GAMA SKU shall have `isBonification` true only when all of its units are bonified, otherwise false, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an GAMA agreement whose Hub SKU has sold units and bonified units
- **When** `/skus` or `/skus/{sku}` is called
- **Then** the SKU has `isBonification=false`, whatever `isSellable` the Hub sends
- **And** an GAMA SKU with bonified units only has `isBonification=true`, whatever `isSellable` the Hub sends

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements mapper specs for ALFA, BETA and GAMA`
  - `it("should set GAMA isBonification true only when all units are bonified, on every year"); // T25`

</details>

<details>
<summary>Proofs</summary>

- Test results showing mixed GAMA SKU units yield isBonification=false regardless of isSellable.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-25: When a B2B school has Vendas, the listing endpoint shall return each Venda as its own SALES agreement
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a B2B school with 2 Vendas, one of them 100% bonified
- **When** listed with `contractMerge2=true`
- **Then** 2 SALES are returned, each with its own legacy id, no merge, no pair search

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should return a B2B Venda as a set of its own, with no Remessa or Bonificado"); // T4`

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
  - `it("should return each B2B Venda as its own agreement, without merging other contracts or their SKUs into it"); // T6`

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2BCombinations)("should accept a B2B Venda holding a %s SKU, %s, with repeated lines %s"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing each B2B Venda yields its own SALES agreement and legacy id.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `translate-b2b-contract.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-35: When the fake webhook upsert script runs without the post flag, it shall print the exact webhook requests and post nothing
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a brand, a CNPJ, a `collectionYear` and the Venda's contract number
- **When** the script runs without the post flag
- **Then** it prints the webhook URL and the body for the Venda, and no request is posted to any webhook

</details>

<details>
<summary>Automated tests</summary>

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should print the exact webhook requests and post nothing when run without the post flag"); // T17`

</details>

<details>
<summary>Proofs</summary>

- Test results showing dry-run output contains the Venda webhook URL and body and no webhook request is posted.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

#### UTAC-36: When the shadow test runs, it shall produce a per-agreement report with the success or rejection code, the ADD/UPDATE/REMOVE counts against the stored snapshot, and each call's HTTP status and duration
<details>
<summary>Scenario in Gherkin</summary>

- **Given** every CRM Account whose ContractedBrands includes ALFA, BETA or GAMA
- **When** the shadow test reads their 2027 agreements via the GET with `contractMerge2=true&dataQualityErrors=true`, and without `contractMerge2` for the diff base
- **Then** the report lists each agreement with its success or rejection code and the ADD/UPDATE/REMOVE counts
- **And** a 504 with `contractMerge2=true` where the call without it succeeds is flagged as a regression
- **And** a 504 on both calls is listed as a timeout that exists without the merge
- **And** the Backoffice and Meu Acme B2C validate it, and every remaining rejection has a named business owner

</details>

<details>
<summary>Automated tests</summary>

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should write a per-agreement report with outcome, ADD, UPDATE, REMOVE counts, HTTP status and duration"); // T19`
  - `it("should list every SKU whose student bonusedQuantity changes between the two reads"); // T19`
  - `it("should list every supplementary SKU found in a Bonificado when FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is on"); // T19`
  - `it("should list the inferred class of each bonified student SKU when FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is off"); // T19`
  - `it("should list the GAMA CNPJ 11222333000181 duplicate-contract rejection and every 2027 ALFA contract with a blank tipoContrato and null modeloNegocio as known findings"); // T19`

  - `it("should mark the report not clean when a call with contractMerge2 returns 504 and the same call without it succeeds"); // T19`
  - `it("should list a 504 on both calls as a timeout that exists without the merge and not mark the report not clean for it"); // T19`

</details>

<details>
<summary>Proofs</summary>

- Test results showing the per-agreement shadow report contains outcomes, ADD/UPDATE/REMOVE counts, HTTP statuses and durations.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

#### UTAC-38: While the flag is off, the v2 algorithm's B2C 2027+ merge shall infer `isSupplementary` from where the student SKU is bonused, output that value and skip the misplaced-SKU validation
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is off (the default), and a 2027 B2C agreement with student SKUs, all in the Remessa with enough quantity
- **And** SKU A bonused only in the Venda, sent with `isSupplementary=false`
- **And** SKU B bonused only in the Bonificado, sent with `isSupplementary=true`
- **And** SKU C bonused in neither, sent with `isSupplementary=true`
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** A is output with `isSupplementary=true`, B with `isSupplementary=false` and C with `isSupplementary=true`
- **And** the agreement is not rejected for placement
- **And** a 2026 agreement and a B2B Venda keep the value Protheus sent, whatever the flag state

</details>

<details>
<summary>Automated tests</summary>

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

</details>

<details>
<summary>Proofs</summary>

- Test results showing flag-off supplementary values are true for A, false for B and true for C without placement rejection.

  - **Planned Evidence Score** - 4/7. Run `classify-supplementary.spec.ts` and `validate-sku-lines.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### Failure Scenarios

- **F1:** The cache still serves a rejection after Protheus fixes the agreement.
- **F2:** A B2C school lacks a Venda or Remessa.
- **F3:** A related-contract fetch fails or times out during listing or sync.
- **F4:** Sync rejects a published agreement or an order reads a rejected agreement.
- **F5:** A 2027+ contract lacks a mandatory field.
- **F6:** A GET for one CNPJ times out or returns 5xx.
- **F7:** A request targets a BONUS or SHIPMENT contract, a school duplicates a contract type, or a contract has a missing or malformed year.
- **F8:** SKU lines conflict, appear in the wrong contract, lack sufficient Remessa units or have an invalid `targetUser`.
- **F9:** A listing or SKU request encounters a rejected agreement.

#### UTAC-3: When a rejected agreement was served from cache, the GET endpoint shall keep serving that rejection until the cache TTL expires
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement cached (prod TTL 900 s, stage 300 s) and the data then fixed in Protheus
- **When** the same GET is repeated before the TTL ends
- **Then** the rejection is still returned; after the TTL the merged agreement is returned

</details>

<details>
<summary>Automated tests</summary>

- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should keep serving a cached rejection until the cache TTL ends, then the merged agreement"); // T8`

</details>

<details>
<summary>Proofs</summary>

- Test results showing cached rejection persists until TTL expiry and then the merged agreement is returned.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-6: If a B2B BONUS or SHIPMENT contract is queried, or a B2C BONUS or SHIPMENT is queried directly by its own legacy id, then the endpoint shall return a data-quality error
**Covers:** F7
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a B2B Remessa, and separately a B2C Bonificado
- **When** each is queried by its own legacy id with `contractMerge2=true` on `GET /v1/schools/:docNumber/sales-agreements/:id/skus` (and `/skus/:sku`)
- **Then** the B2B contract returns 422 with a data-quality message, and the B2C one is rejected as a data-quality error; 2.0 consumers query by the Venda's id

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject a B2B Bonificado or a B2B Remessa as its own data-quality error"); // T4`
  - `it("should reject a B2C Remessa or Bonificado queried directly by its own id"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should answer a SKU query by the id of a B2B Bonificado or B2B Remessa with a data-quality rejection"); // T7`
  - `it("should reject a SKU query by the own id of a B2C Remessa or Bonificado"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing direct BONUS and SHIPMENT requests are rejected as data-quality errors.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-8: If a B2C school lacks its Venda or its Remessa, then the listing shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`
**Covers:** F2
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school with a Remessa but no Venda, then one with a Venda but no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** the no-Venda case has 1 entry per orphan contract; the no-Remessa case has 1 entry under the Venda's id

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject with the missing sales or shipment code when a school has a Venda and no Remessa"); // T4`
  - `it("should report one error entry per orphan contract when a school has a Remessa and no Venda"); // T4`

</details>

<details>
<summary>Proofs</summary>

- Test results showing missing Venda or Remessa returns AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT under the specified ids.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-9: If a B2C school has two contracts of one type for the same year and business model, then the listing shall reject the agreement with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
**Covers:** F7
<details>
<summary>Scenario in Gherkin</summary>

- **Given** 2 Vendas for one 2027 B2C CNPJ (for GAMA, two B2C SALES contracts)
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry per Venda with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`; nothing is merged
- **And** variant: a school with 2 Remessas gets 1 entry under the Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
- **And** variant: a school with 2 Bonificados gets 1 entry under the Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject with the duplicate contract code, saying the Venda cannot be matched to its Remessa or Bonificado, when two contracts share type, year and business model"); // T4`
  - `it("should report one error entry per Venda when a school has two Vendas of one year and business model"); // T4`
  - `it("should report one error entry under the Venda id when a school has two Remessas"); // T4`
  - `it("should report one error entry under the Venda id when a school has two Bonificados"); // T4`

</details>

<details>
<summary>Proofs</summary>

- Test results showing duplicate contract types return AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR without merging.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-10: If a contract has a missing or malformed `anoCompetencia`, then the listing shall reject the agreement with `AGREEMENT_INVALID_YEAR`
**Covers:** F7
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a contract with a blank `anoCompetencia`
- **When** it is listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has the `AGREEMENT_INVALID_YEAR` entry and no agreement is returned for it
- **And** a malformed value (e.g. "20X7") behaves the same

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject with the invalid year code when anoCompetencia is missing or malformed"); // T4`

</details>

<details>
<summary>Proofs</summary>

- Test results showing invalid year returns AGREEMENT_INVALID_YEAR without an agreement.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-17: If a Venda student SKU, sold or bonified, is absent from the Remessa on contract codes, or its Remessa quantity is below its Venda quantity, then the agreement shall be rejected
**Covers:** F8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Venda student SKU Z not in the Remessa (compared before kit unpacking)
- **And** separately: a Venda student SKU Y with Venda quantity 79 and Remessa quantity 78
- **When** fetched with `contractMerge2=true`
- **Then** each agreement is rejected and the message names the SKU and the rule, with both quantities for SKU Y

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject a Venda student SKU, sold or bonified, whose kit-level code is absent from the Remessa"); // T5`
  - `it("should reject a Venda student SKU whose Remessa quantity is below its Venda quantity, naming both quantities"); // T5`

</details>

<details>
<summary>Proofs</summary>

- Test results showing missing or insufficient Remessa student SKUs are rejected with the SKU, rule and applicable quantities.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-18: If the flag is on and a bonified student SKU is placed outside "supplementary in the Venda, standard in the Bonificado", then the agreement shall be rejected
**Covers:** F8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is on
- **And** separately: a supplementary SKU bonified in the Bonificado; a standard SKU bonified in the Venda
- **And** separately: a bonified Venda SKU sent without `isSupplementary` is output as `false`, so it counts as standard
- **When** each agreement is fetched with `contractMerge2=true`
- **Then** each is rejected with 1 error entry with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED`, naming the SKU and the placement rule

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
  - `it("should keep the value Protheus sent on every line, whatever the placement"); // T5`
  - `it("should set false on a line sent without isSupplementary"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject with the misplaced code a supplementary student SKU bonified in the Bonificado"); // T5`
  - `it("should reject with the misplaced code a standard student SKU bonified in the Venda"); // T5`
  - `it("should reject with the misplaced code a student SKU bonified in the Venda and sent without isSupplementary"); // T5`

</details>

<details>
<summary>Proofs</summary>

- Test results showing misplaced bonified student SKUs return AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED with the SKU and rule.

  - **Planned Evidence Score** - 4/7. Run `classify-supplementary.spec.ts` and `validate-sku-lines.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-19: If a B2C Venda or Bonificado holds a teacher, coordinator or other SKU, then the agreement shall be rejected
**Covers:** F8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** separately: a sold TEACHER SKU in the Venda; a bonified COORDINATOR SKU in the Venda; a TEACHER SKU in the Bonificado
- **When** each is fetched with `contractMerge2=true`
- **Then** each agreement is rejected, one error entry naming the SKU and rule

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject a teacher, coordinator or other SKU found in the Venda"); // T5`
  - `it("should reject a teacher, coordinator or other SKU found in the Bonificado"); // T5`

</details>

<details>
<summary>Proofs</summary>

- Test results showing staff SKUs in Venda or Bonificado are rejected with the SKU and rule.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-20: If a SKU's `targetUser` is outside STUDENT, TEACHER, COORDINATOR, OTHER or is blank, then the agreement shall be rejected on the v1 routes, events and orders, in B2C and B2B 2027
**Covers:** F8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a SKU with `targetUser` "ADMIN" in one B2C and one B2B 2027 agreement, a blank one, and a whitespace-only one
- **When** fetched with `contractMerge2=true` on the listing or a v1 SKU route
- **Then** all four agreements are rejected naming the SKU
- **And** no later rule's rejection code is reported for those agreements, even when a later rule would also fail

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`
  - `it.each(["ADMIN", "blank", "whitespace-only"])("should report a %s targetUser on a B2C and on a B2B line with the invalid targetUser code, naming the contract and the SKU"); // T4`
  - `it("should report a missing field and an invalid targetUser together, each with its own code"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should reject with only the invalid targetUser code, running no later check, when a fetched line carries a blank or out-of-range targetUser"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing blank or unrecognized targetUser rejects all four agreement cases with the SKU.

  - **Planned Evidence Score** - 4/7. Run `validate-mandatory-fields.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-21: If a SKU repeated in one contract differs in price, discount, targetUser, grade, discipline, volume, usage period, type or digital field, then the agreement shall be rejected, in B2C and B2B 2027
**Covers:** F8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU Y twice in one Venda with different prices
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is rejected naming Y and the conflicting field

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`
  - `it.each(["price", "discount", "targetUser", "grade", "discipline", "volume", "usage period", "type", "digital field"])("should report the lines conflict code naming the SKU and the field when repeated lines on the same contract differ in %s"); // T4`

</details>

<details>
<summary>Proofs</summary>

- Test results showing conflicting repeated SKU fields reject B2C and B2B agreements with the SKU and field.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-27: When an agreement is rejected and `dataQualityErrors=true`, the listing shall omit it from `successes`, give 1 `errors` entry with the Venda's id, one `errorCode` per broken rule and a `solutionMsg` listing every SKU and rule, and count it in `totalErrors`
**Covers:** F9
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an agreement broken by 2 SKUs on 2 different rules
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `successes` lacks it, `errors` has 1 entry with 2 error codes, English messages naming both SKUs and contracts, and `totalErrors` includes it
- **And** the entry's message reads "Sales agreement {id} is invalid:" followed by every violation

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should report repeated-line conflicts and contract-set violations together in one rejection"); // T7`
  - `it("should report every SKU-line violation together in one rejection"); // T7`
  - `it("should omit the rejected agreement from successes and return one errors entry with the Venda id when dataQualityErrors is true"); // T7`
  - `it("should word the errors entry as 'Sales agreement {id} is invalid:' followed by every violation"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing one error entry lists both codes and English messages, excludes the agreement from successes and increments totalErrors.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-28: If `dataQualityErrors` is not sent and an agreement is rejected, then the listing shall answer 200 with the brand in `X-Failed-Brands` and its agreements missing
**Covers:** F9
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement of brand ALFA
- **When** listed with `contractMerge2=true`, no `dataQualityErrors`
- **Then** status 200, header `X-Failed-Brands` includes ALFA, no ALFA agreements returned

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should answer 200 and report the brand in X-Failed-Brands when dataQualityErrors is not sent"); // T8`
  - `it("should answer 200 and report the brand in X-Failed-Brands when dataQualityErrors is not sent"); // T9`
  - `it("should answer 200 and report the brand in X-Failed-Brands when dataQualityErrors is not sent"); // T11`

</details>

<details>
<summary>Proofs</summary>

- Test results showing the listing returns 200 with ALFA in X-Failed-Brands and omits ALFA agreements.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-29: If the v1 `/skus` or `/skus/{sku}` is called on a rejected agreement, then the endpoint shall return 422 listing every violation
**Covers:** F9
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement with 2 violations
- **When** `GET /v1/.../sales-agreements/{id}/skus` and `.../skus/{sku}` with `contractMerge2=true`
- **Then** both return 422 listing both violations
- **And** the message reads "Its agreement is invalid:" followed by every violation

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should fail listSkus and getSku on a rejected agreement with 'Its agreement is invalid:' followed by every violation"); // T7`

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should return 422 listing every violation from /skus and /skus/{sku} on a rejected agreement"); // T8`

</details>

<details>
<summary>Proofs</summary>

- Test results showing both rejected-agreement SKU endpoints return 422 listing both violations.

  - **Planned Evidence Score** - 4/7. Run `merge-contracts/derive-contracted-segments-and-grades.spec.ts` and `controller.e2e.spec.ts` in `core/test/modules/sales-agreements/shared/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-30: If a related-contract fetch times out or fails on the listing, then the endpoint shall not retry and shall report `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` (or `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` for other causes) on the Venda's id
**Covers:** F3
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the Remessa fetch times out
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** exactly 1 attempt is made and `errors` has an `ERP_TIMEOUT_ERROR` entry under the Venda's id
- **And** a 5xx gives an `ERP_SERVER_INTERNAL_ERROR` entry under the Venda's id
- **And** a failure that is neither a timeout nor a 5xx (for example a 404 on the Remessa's items read) gives `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED`
- **And** a 404 or empty Remessa read means Protheus has no Remessa. Reject the Venda with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` instead of returning a fetch error.

- **And** when the Venda's own items read fails with neither a timeout nor a 5xx, the entry is `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED`, and only that year's B2C entry (or that B2B Venda) carries it

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should not retry and report the ERP error code on the Venda id when a related contract read times out or returns 5xx"); // T7`

  - `it("should report the related-contract failure code on the Venda id for any other fetch failure"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing one related-contract fetch attempt yields ERP_TIMEOUT_ERROR under the Venda's id.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-31: If a fetched 2027+ contract lacks a mandatory field, then the agreement shall be rejected on the v1 routes, events and orders with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` before any later rule runs
**Covers:** F5
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school whose Remessa has a line with no SKU code
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has one entry under the Venda's id with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, naming the contract and the missing field
- **And** no later rule's rejection code is reported for that agreement, even when a later rule would also fail
- **And** a contract with no id or no lines list, or a line with no quantity or price, is rejected the same way
- **And** a 2027 B2B Venda with a line missing its price is rejected the same way
- **And** the v1 SKU GETs answer 422 with the same entry

</details>

<details>
<summary>Automated tests</summary>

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

</details>

<details>
<summary>Proofs</summary>

- Test results showing missing mandatory fields trigger AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING before later rules, naming the contract and field.

  - **Planned Evidence Score** - 4/7. Run `validate-mandatory-fields.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-32: If an agreement that was published OK is later rejected, then the sync consumer shall publish no Upserted and no ProductChanged and raise an error callback, leaving downstream state as last published
**Covers:** F4
<details>
<summary>Scenario in Gherkin</summary>

- **Given** ALFA enabled and a webhook for a Bonificado that now holds a coordinator SKU
- **When** the consumer processes it
- **Then** one error callback, classified `integrator_sales_agreement_rejected`, carries the GET's `errorCode` and `solutionMsg` in its message, no event of either kind is published, and the message is deleted

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should publish no events, send an error callback and delete the message when a published agreement is later rejected"); // T9`
  - `it("should publish no events, send an error callback and delete the message when a published agreement is later rejected"); // T11`
  - `it("should publish no events, send an error callback and delete the message when a published agreement is later rejected"); // T12`

- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should classify the rejection error as integrator_sales_agreement_rejected of type BUSINESS_ISSUE"); // T3`

</details>

<details>
<summary>Proofs</summary>

- Test results showing business rejection sends one classified error callback with GET errors, emits no events and deletes the message.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-33: If a sync consumer hits this initiative's technical error (the related-contract fetch failure), then it shall retry and send the message to the DLQ without an error callback
**Covers:** F3
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Protheus timeout while fetching the Remessa, after enablement
- **When** the consumer processes the message
- **Then** it is retried, ends in the DLQ, and no error callback is published

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should retry then send to the DLQ with no callback when the related-contract fetch fails"); // T9`
  - `it("should retry then send to the DLQ with no callback when the related-contract fetch fails"); // T11`
  - `it("should retry then send to the DLQ with no callback when the related-contract fetch fails"); // T12`

</details>

<details>
<summary>Proofs</summary>

- Test results showing technical fetch failure retries, reaches the DLQ and emits no error callback.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-34: If an Vela order reads a business-rejected agreement, then the order flow shall publish an error callback, skip the DLQ and keep the payload persisted for a future reprocess
**Covers:** F4
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an Vela ALFA B2C order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ
- **And** the error row keeps the payload; other order errors keep today's routing
- **And** failure case: if publishing the business-error callback fails, the failure is logged and swallowed, and the message is still deleted

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should log and swallow a failed callback publish without changing the message outcome"); // T12`

- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should publish an error callback, skip the DLQ and keep the payload persisted when an Vela order reads a rejected agreement"); // T13`
  - `it("should publish an error callback, skip the DLQ and keep the payload persisted when an Vela order reads a rejected agreement"); // T9`
  - `it("should publish an error callback, skip the DLQ and keep the payload persisted when an Vela order reads a rejected agreement"); // T11`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a rejected order sends an error callback, deletes the message, skips the DLQ and retains the payload.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-37: If the GET for one CNPJ times out or returns 5xx, then agreements by CNPJ shall report it, continue with the rest and exit non-zero
**Covers:** F6
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a list of CNPJs, and the GET for one CNPJ times out (or returns 5xx)
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as failed, the remaining CNPJs are processed, and the exit code is non-zero

</details>

<details>
<summary>Automated tests</summary>

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should report a CNPJ whose GET times out or returns 5xx, continue with the rest and exit non-zero"); // T16`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a failing CNPJ is reported, remaining CNPJs are processed and the exit code is non-zero.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

#### UTAC-39: While the flag is off, if a student SKU is bonused in both the Venda and the Bonificado, then the agreement shall be rejected with `AGREEMENT_SKU_LINES_CONFLICT`
**Covers:** F8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is off and a 2027 B2C agreement with a student SKU bonused in both the Venda and the Bonificado
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry under the Venda's id with `AGREEMENT_SKU_LINES_CONFLICT`, naming the SKU and both contracts
- **And** with the flag on, the same agreement is rejected with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` instead

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
  - `it("should mark the Venda bonified line supplementary and the Bonificado line standard when a student SKU is bonified in both"); // T5`

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject with the misplaced code, not the lines conflict code, a student SKU bonified in both the Venda and the Bonificado"); // T5`
  - `it("should reject with the lines conflict code a student SKU bonified in both the Venda and the Bonificado, naming both contracts"); // T5`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a SKU bonified in both contracts returns AGREEMENT_SKU_LINES_CONFLICT naming the SKU and both contracts.

  - **Planned Evidence Score** - 4/7. Run `classify-supplementary.spec.ts` and `validate-sku-lines.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### Corner Cases

- **E1:** A request omits `contractMerge2`, sets it to `false` or concerns 2026.
- **E2:** A B2C school has no Bonificado.
- **E3:** `modeloNegocio` or `tipoContrato` is null, empty or whitespace-only.
- **E4:** A contract repeats a SKU with identical match fields.
- **E5:** The Remessa student quantity equals or exceeds the Venda quantity.
- **E6:** A grade has no student SKUs.
- **E7:** Only the Remessa lists a student SKU.
- **E8:** A B2B Venda sells a teacher, coordinator or other SKU.

#### UTAC-1: While a request has no `contractMerge2` (before enablement), has `contractMerge2=false`, or concerns a 2026 agreement, the GET endpoints, events and orders shall behave exactly as today, except for the changes that ship regardless of opt-in
**Covers:** E1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a brand not yet enabled, or a 2026 agreement of any brand
- **When** any of the 3 GETs is called without the querystring, or events and orders run
- **Then** output, errors, HTTP statuses, events and orders equal today's, and 2026 duplicate lines keep "first line wins"

- **And** the exceptions are:
  - the error policy for this initiative's errors.
  - the ALFA B2C SKU flow aligned to BETA and GAMA.
  - GAMA `isBonification`.

- **And** negative case: a request with `contractMerge2=false`, or without `contractMerge2`, returns today's output

- **And** a request with `contractMerge2=1` or an empty `contractMerge2` returns 400 from the middleware, since only `true` and `false` are accepted

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should return the v1 algorithm output for a 2027 agreement when contractMerge2 is absent and the brand is not enabled"); // T8`
  - `it.each(["false", "1", "TRUE", "empty"])("should return the v1 algorithm output when contractMerge2 is %s, or anything but the literal true"); // T8`
  - `it("should always return the v1 algorithm output for a 2026 or earlier agreement, even with contractMerge2 true"); // T8`
  - `it("should accept contractMerge2 on the SKU GETs and fork them like the listing"); // T8`
- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should keep the ALFA B2C event fork on the v1 algorithm while the enablement constant is false"); // T12`
- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should keep the order fork on the v1 algorithm while the enablement constant is false"); // T13`
  - `it("should keep the order fork on the v1 algorithm while the enablement constant is false"); // T9`
  - `it("should keep the order fork on the v1 algorithm while the enablement constant is false"); // T11`
- `existing v1 algorithm specs, run unchanged`
  - `it("should behave exactly as before the rename"); // T2`

</details>

<details>
<summary>Proofs</summary>

- Test results showing the renamed v1 use cases preserve existing endpoint behavior.

  - **Planned Evidence Score** - 4/7. Run the existing v1 algorithm specs unchanged against the renamed use cases.

  - **Required Score for category 'Refactor'** - 4/7.

- Test results showing events and orders stay on v1 while enablement is false.

  - **Planned Evidence Score** - 4/7. Run the fork tests with enablement disabled and the unchanged v1 specs.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-5: Where a B2C school has no Bonificado, the listing endpoint shall compose the agreement from the Venda and the Remessa without an error
**Covers:** E2
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school with 1 Venda and 1 Remessa only
- **When** listed with `contractMerge2=true`
- **Then** 1 SALES is returned and `errors` is empty

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should return the set without a Bonificado when the school has none"); // T4`
- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should index a set with no Bonificado when the school has none"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should return the agreement from the Venda and the Remessa when there is no Bonificado"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing Venda and Remessa yield one SALES agreement without errors when Bonificado is absent.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `index-contract-set-by-sku.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-7: If a 2027 contract has a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`, then the listing shall reject the school-year B2C agreement with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
**Covers:** E3
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an BETA Cortesia contract with empty `modeloNegocio` (today silently dropped by the B2C filter)
- **And** a contract whose `tipoContrato` holds only spaces
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has an entry with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` naming the contract
- **And** the whitespace-only case gets the same `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
- **And** an ALFA contract with `modeloNegocio: null` gets the same `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it.each(["modeloNegocio", "tipoContrato"])("should reject with the blank classification code when %s is null, empty or whitespace-only"); // T4`

</details>

<details>
<summary>Proofs</summary>

- Test results showing blank contract classifications return AGREEMENT_BLANK_CONTRACT_CLASSIFICATION and identify the contract.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-13: When a student SKU appears only in the Remessa, the merge shall leave it out of the agreement without rejecting it
**Covers:** E7
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a student SKU in the Remessa that is in neither the Venda nor the Bonificado
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** the SKU is not in the response and the agreement is not rejected

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should give a SKU no lines for a contract that does not hold it"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should not add to the agreement a student SKU that exists only in the Remessa, and not reject it"); // T6`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a Remessa-only student SKU is omitted without rejecting the agreement.

  - **Planned Evidence Score** - 4/7. Run `index-contract-set-by-sku.spec.ts` and `merge-b2c-contracts.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-15: When a SKU is repeated in one contract with identical match fields, the merge shall sum quantities, sold with sold and bonified with bonified
**Covers:** E4
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 Venda (B2C or B2B) with SKU Y sold 5, sold 3 and bonified 2 on three lines, other fields equal
- **When** fetched with `contractMerge2=true`
- **Then** Y has sold 8 and bonified 2, never summed into each other

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`
  - `it("should sum repeated identical lines on the same contract, sold with sold and bonified with bonified"); // T4`
  - `it("should never sum lines of one SKU that sit on different contracts"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`
  - `it.each(validB2BCombinations)("should accept a B2B Venda holding a %s SKU, %s, with repeated lines %s"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing repeated SKU quantities total sold 8 and bonified 2 separately.

  - **Planned Evidence Score** - 4/7. Run `merge-repeated-sku-lines.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-16: Where the Remessa student quantity equals or exceeds the Venda quantity, the merge shall leave sold and bonified quantities unchanged
**Covers:** E5
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU with Venda 79, Remessa 79, Bonificado 10
- **And** separately: the same SKU with Remessa 85
- **When** fetched with `contractMerge2=true`
- **Then** in both, sold is 79 and bonified is 10; the Remessa quantity alters neither

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should leave sold and bonified quantities unchanged when the Remessa quantity equals or exceeds the Venda quantity"); // T6`

</details>

<details>
<summary>Proofs</summary>

- Test results showing equal and larger Remessa quantities leave sold 79 and bonified 10 unchanged.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-24: When a grade has only teacher, coordinator or other SKUs, the listing endpoint shall return it with `estimatedStudentCount` 0 and pass OpenAPI validation
**Covers:** E6
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a merged agreement with a grade holding only teacher, coordinator and other SKUs, and OpenAPI validation on (stage)
- **When** listed with `contractMerge2=true`
- **Then** the grade is returned with `estimatedStudentCount` 0 and the agreement is not rejected for it

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
  - `it("should give estimatedStudentCount 0 to a grade whose SKUs are only teacher, coordinator or other SKUs"); // T6`

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should accept estimatedStudentCount 0 for every grade"); // T1`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a staff-only grade has estimatedStudentCount 0 and passes OpenAPI validation.

  - **Planned Evidence Score** - 4/7. Run `merge-contracts/derive-contracted-segments-and-grades.spec.ts` and `controller.e2e.spec.ts` in `core/test/modules/sales-agreements/shared/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### UTAC-26: Where a B2B Venda holds a sold teacher, coordinator or other SKU, the agreement shall be accepted and a warning logged
**Covers:** E8
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2B Venda with sold teacher items
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is returned and a warning log names the SKU

</details>

<details>
<summary>Automated tests</summary>

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
  - `it("should accept a sold teacher, coordinator or other SKU and return a warning for the base to log"); // T6`

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should log every warning translateB2BContract returns"); // T7`

</details>

<details>
<summary>Proofs</summary>

- Test results showing sold B2B staff SKUs are accepted with a warning naming the SKU.

  - **Planned Evidence Score** - 4/7. Run `translate-b2b-contract.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

---
## PR Breakdown


Mode: merge

[Pull request dependency overview and phase diagrams](contract-merge-dependency-diagrams.md#pull-request-dependencies)

Every PR targets `main`; one stacks on its predecessor's branch only while that predecessor is in review.

### PR-2. [Done] OpenAPI contract

**Tasks**: [Task 1]

**Depends on**: none

**Covers**: UTAC-24

**Tests**: T1

**Branch**: `feat/proj-791-2027-merge/pr2`

**Linear**: `https://linear.example/acme/issue/PROJ-841`

**Milestone**: Desenvolvimento

[Task 1]: #1-done-openapi-contract-and-contract-tests-contractmerge2-param-cache-key-422-on-skus-wording

### PR-3. [Done] v1 algorithm rename refactor

**Tasks**: [Task 2]

**Depends on**: PR-2

**Covers**: UTAC-1

**Tests**: T2

**Branch**: `feat/proj-791-2027-merge/pr3`

**Linear**: `https://linear.example/acme/issue/PROJ-842`

**Milestone**: Desenvolvimento

[Task 2]: #2-done-rename-todays-use-cases-to-the-v1-algorithm-structure-only

### PR-4. [Done] Pure pipeline core

**Tasks**: [Task 3], [Task 4], [Task 5], [Task 6]

**Depends on**: PR-3

**Covers**: UTAC-4, UTAC-5, UTAC-6, UTAC-7, UTAC-8, UTAC-9, UTAC-10, UTAC-11, UTAC-12, UTAC-13, UTAC-14, UTAC-15, UTAC-16, UTAC-17, UTAC-18, UTAC-19, UTAC-20, UTAC-21, UTAC-22, UTAC-24, UTAC-25, UTAC-26, UTAC-31, UTAC-32, UTAC-38, UTAC-39

**Tests**: T3, T4, T5, T6

**Branch**: `feat/proj-791-2027-merge/pr4`

**Linear**: `https://linear.example/acme/issue/PROJ-843`

**Milestone**: Desenvolvimento

[Task 3]: #3-done-rejection-error-classifier-and-the-supplementary-flag
[Task 4]: #4-done-pure-pipeline-types-mandatory-fields-repeated-lines-and-the-contract-set
[Task 5]: #5-done-pure-pipeline-b2c-sku-index-supplementary-class-and-sku-line-checks
[Task 6]: #6-done-pure-pipeline-b2c-merge-b2b-translation-and-grades

### PR-5. [Done] Base use case and ALFA child

**Tasks**: [Task 7]

**Depends on**: PR-4

**Covers**: UTAC-4, UTAC-5, UTAC-6, UTAC-12, UTAC-14, UTAC-15, UTAC-20, UTAC-22, UTAC-25, UTAC-26, UTAC-27, UTAC-29, UTAC-30, UTAC-31, UTAC-38

**Tests**: T7

**Branch**: `feat/proj-791-2027-merge/pr5`

**Linear**: `https://linear.example/acme/issue/PROJ-844`

**Milestone**: Desenvolvimento

[Task 7]: #7-done-base-use-case-and-the-alfa-child-listing-sku-list-sku-detail

### PR-6. [Done] Controller wiring for ALFA

**Tasks**: [Task 8]

**Depends on**: PR-5

**Covers**: UTAC-1, UTAC-3, UTAC-4, UTAC-28, UTAC-29

**Tests**: T8

**Branch**: `feat/proj-791-2027-merge/pr6`

**Linear**: `https://linear.example/acme/issue/PROJ-845`

**Milestone**: Desenvolvimento

[Task 8]: #8-done-controller-fork-sku-query-params-and-cache-guard-alfa

### PR-7. [Done] ALFA order flows

**Tasks**: [Task 13]

**Depends on**: PR-6

**Covers**: UTAC-1, UTAC-34

**Tests**: T13

**Branch**: `feat/proj-791-2027-merge/pr7`

**Linear**: `https://linear.example/acme/issue/PROJ-849`

**Milestone**: Desenvolvimento

[Task 13]: #13-done-alfa-order-flows-translate-a-rejection

### PR-8. [Done] BETA child and fork

**Tasks**: [Task 9]

**Depends on**: PR-7

**Covers**: UTAC-1, UTAC-4, UTAC-22, UTAC-28, UTAC-31, UTAC-32, UTAC-33, UTAC-34

**Tests**: T9

**Branch**: `feat/proj-791-2027-merge/pr8`

**Linear**: `https://linear.example/acme/issue/PROJ-846`

**Milestone**: Desenvolvimento

[Task 9]: #9-done-beta-child-fork-and-hub-consumer

### PR-9. [Done] GAMA child and fork

**Tasks**: [Task 11]

**Depends on**: PR-8

**Covers**: UTAC-1, UTAC-4, UTAC-22, UTAC-28, UTAC-31, UTAC-32, UTAC-33, UTAC-34

**Tests**: T11

**Branch**: `feat/proj-791-2027-merge/pr9`

**Linear**: `https://linear.example/acme/issue/PROJ-847`

**Milestone**: Desenvolvimento

[Task 11]: #11-done-gama-child-hub-listing-resolver-and-fork

### PR-10. [Done] ALFA consumer fork

**Tasks**: [Task 12]

**Depends on**: PR-9

**Covers**: UTAC-1, UTAC-32, UTAC-33, UTAC-34

**Tests**: T12

**Branch**: `feat/proj-791-2027-merge/pr10`

**Linear**: `https://linear.example/acme/issue/PROJ-848`

**Milestone**: Desenvolvimento

[Task 12]: #12-done-alfa-consumer-fork-and-alfa-b2c-callbacks

### PR-12. Script agreements by CNPJ

**Tasks**: [Task 16]

**Depends on**: PR-6

**Covers**: UTAC-37

**Tests**: T16

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-851`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 16]: #16-script-agreements-by-cnpj

### PR-13. Script fake webhook upsert

**Tasks**: [Task 17]

**Depends on**: PR-12

**Covers**: UTAC-35

**Tests**: T17

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-852`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 17]: #17-script-fake-webhook-upsert

### PR-15. Script shadow test

**Tasks**: [Task 19]

**Depends on**: PR-6, PR-12

**Covers**: UTAC-36

**Tests**: T19

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-854`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 19]: #19-script-shadow-test

### PR-16. Enable ALFA

**Tasks**: [Task 20]

**Depends on**: PR-6, PR-7, PR-10, PR-15

**Covers**: UTAC-2

**Tests**: T20

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-855`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 20]: #20-enable-alfa

### PR-17. Enable BETA

**Tasks**: [Task 21]

**Depends on**: PR-8, PR-16

**Covers**: UTAC-2

**Tests**: T21

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-856`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 21]: #21-enable-beta

### PR-18. Enable GAMA

**Tasks**: [Task 22]

**Depends on**: PR-9, PR-17

**Covers**: UTAC-2

**Tests**: T22

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-857`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 22]: #22-enable-gama

### PR-19. isSupplementary on every year

**Tasks**: [Task 23]

**Depends on**: PR-9, PR-18

**Covers**: UTAC-22

**Tests**: T23

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-858`

**Milestone**: Mudanças sem opt-in e GAMA B2C

[Task 23]: #23-issupplementary-on-every-year-v1-and-v2-algorithms

### PR-21. GAMA isBonification

**Tasks**: [Task 25]

**Depends on**: PR-9, PR-18

**Covers**: UTAC-23

**Tests**: T25

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-860`

**Milestone**: Mudanças sem opt-in e GAMA B2C

[Task 25]: #25-gama-isbonification-for-every-year

---
## Open Questions

None.

---
# Appendix

## Extended Glossary

- **Base merge use case** is `BaseProtheusMergedAgreementUseCase`. It checks and merges the contracts from each brand.

- **`ContractInput`** is the common contract shape that each brand implementation produces from its ERP data.

- **DLQ** is the dead-letter queue where messages wait for investigation after technical read failures exhaust their retries.

- **`MergedSalesAgreement`** is the merged agreement with kit-level and standalone SKUs.

- **Replay** resends agreement upserts.

- **`SalesAgreementRejectedError`** signals a merge-rule violation. It can produce HTTP 422, a listing error or an error callback. On v2 SKU routes, a SKU-level violation affects only its SKU.

- **Shadow test** compares the original and merged agreement results.

## Task Breakdown

[Task dependency overview and phase diagrams](contract-merge-dependency-diagrams.md#task-dependencies)

Dependency diagrams use `TN` for task N and `PRN` for pull request N. An arrow runs from a prerequisite to the item that needs it.

### 1. [Done] OpenAPI contract and contract tests (contractMerge2 param; cache key; 422 on /skus; wording)

**Depends on**:
- none

**Brief Description**: Edit the OpenAPI YAML first. Declare `contractMerge2` as an optional string on the three v1 GETs and in each `cacheKeyParameters`, add the 422 on `/skus` (spec and API Gateway mapping), list the new error codes, set `estimatedStudentCount` minimum 0, and reword `isBonification` and `bonused`.

Declare `isSupplementary` as an optional boolean in the shared SKU schema (additive), described as sent by ALFA, BETA and GAMA and omitted by DELTA.

The new error codes include `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, for a 2027+ contract fetched without a mandatory field. The `bonused` wording says a v2 algorithm agreement lists STUDENT, TEACHER, COORDINATOR and OTHER on every grade, at 0 when none is bonified.

Add TestDefinition branches and make `yarn bundle:json-docs && yarn test` pass in `docs/` before any core code.

**Testable Acceptance criteria**:
- Covers UTAC-24 through the 1 test tagged T1.
- UTAC-24: `estimatedStudentCount` minimum 0 in both branches.

**Verification**: `yarn lint:openapi && yarn bundle:json-docs && yarn test` in `docs/`, then `yarn contracts:validate`.

**Files (logical order)**:
- `docs/integrator/paths/sales-agreements.yaml`
- `docs/integrator/schemas/sales-agreements.yaml`
- `docs/async-integrator/asyncapi.yaml`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSalesAgreementsFromSchool.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkusFromSalesAgreement.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkuFromSalesAgreement.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(docs): declare contractMerge2, the /skus 422 and the new error codes`

### 2. [Done] Rename today's use cases to the v1 algorithm (structure only)

**Depends on**:
- none

**Brief Description**: Rebase on `origin/main` first. Main moved the Protheus use cases onto shared bases under `core/src/modules/sales-agreements/shared/use-cases/` and added the kit-unpacking helpers, so re-derive Task 2's file list after the rebase.

Rename the ALFA, BETA and GAMA listing, SKU list and SKU detail use cases, and their shared bases, to a v1 algorithm name and update module providers and every importer, with no behavior change.

The importers are the generic listing and SKU use cases, the barrel, the ALFA B2C and GAMA and BETA hub sync use cases, and the Vela and Lojix order use cases, all listed in Task 2's files.

Existing specs keep passing unchanged and prove the rename is structural.

**Testable Acceptance criteria**:
- Covers UTAC-1 through the 1 test tagged T2.
- UTAC-1: every existing v1 algorithm spec passes with no assertion changed.

**Verification**: `yarn workspace integrator-core test -- sales-agreements` and `yarn lint:core`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/get-sales-agreements-protheus-alfa/`, `-beta/`, `-is/`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-alfa/`, `-beta/`, `-protheus-is/`
- `core/src/modules/sales-agreements/get-sku-from-sales-agreement-alfa-detail/`, `-beta-detail/`, `-gama-detail/`
- `core/src/modules/sales-agreements/sales-agreements.module.ts`
- `core/src/modules/sales-agreements/index.ts`
- `core/src/modules/sales-agreements/shared/types.ts` (doc comment naming the GAMA SKU use case)
- `core/src/modules/sales-agreements/get-sales-agreements-by-contrated-brands/index.ts`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/get-sku-detail-from-sales-agreement/get-sku-detail-from-sales-agreement.use-case.ts`
- `core/src/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/index.ts`
- `core/src/modules/sales-agreements/sync-sales-agreement-products-protheus-alfa-b2c/index.ts`
- `core/src/modules/sales-agreements/sync-hub-gama-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/sync-hub-gama-sales-agreement-products/index.ts`
- `core/src/modules/sales-agreements/sync-hub-beta-sales-agreement-products/index.ts`
- `core/src/modules/orders/create-vela-order-alfa-b2c-use-case/index.ts`
- `core/src/modules/orders/create-vela-order-beta-b2c-use-case/index.ts`
- `core/src/modules/orders/create-vela-order-gama-b2c-use-case/index.ts`
- `core/src/modules/orders/create-lojix-alfa-order/index.ts`

**Commits (sketch, minimum)**: `integrator` - `refactor(sales-agreements): rename use cases to the v1 algorithm`

### 3. [Done] Rejection error, classifier and the supplementary flag

**Depends on**:
- none

**Brief Description**: Add `SalesAgreementRejectedError` (extends `BaseCustomError`, 422, non-retryable) carrying the rejection list, and the `integrator_sales_agreement_rejected` classifier of type `BUSINESS_ISSUE`.

Add the global flag `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED`, off in all three `.params` files. The v2 algorithm base use case reads it through `configService.get('FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED', 'false') === 'true'`, like `FEAT_FLAG_SKU_BONIFICATION_VALIDATION_ENABLED`. Run `yarn build:lib` if lib types change.

**Testable Acceptance criteria**:
- Covers UTAC-32 through the 1 test tagged T3.
- UTAC-32: the error is non-retryable and the classifier maps it to `BUSINESS_ISSUE`.
- `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` exists, off in all three `.params` files and in `core/.env.local.example`.

**Verification**: `yarn build:lib` if lib changed, then `yarn workspace integrator-core test -- error-callbacks sales-agreements/shared`.
- `grep FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED terraform/*.params core/.env.local.example` shows `false` in each.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/errors/sales-agreement-rejected.error.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/error-code.enum.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/sales-agreement-rejected.classifier.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/index.ts`
- `terraform/qa.params`, `terraform/stage.params`, `terraform/prod.params`
- `core/.env.local.example`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add the rejection error, its classifier and the supplementary validation flag`

### 4. [Done] Pure pipeline: types, mandatory fields, repeated lines and the contract set

**Depends on**:
- Task 3

**Brief Description**: Add the pipeline types (`ContractInput`, `ContractLineInput`, `AgreementViolation`, `MergedSalesAgreement`) and the new code `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, then three pure functions, one file each.

- `validateMandatoryFields`, B2C and B2B: a contract id, a lines list, and each line's SKU code, quantities and price.
  - It also rejects a blank or out-of-range `targetUser` with `AGREEMENT_INVALID_TARGET_USER`, since the repeated-line merge and the B2C merge both branch on it.

- `mergeRepeatedSkuLines`, B2C and B2B, once per contract: sums identical lines and reports a divergent match field as a lines conflict.

- `validateContractSet`, on both models: blank classification, year, and a B2B BONUS or SHIPMENT.
  - B2C only: the Venda and Remessa pair, duplicate type, the direct query by a Remessa or Bonificado id, and never a B2B contract in a B2C set.

Violations accumulate per the LLD error identity rule.

**Testable Acceptance criteria**:
- Covers UTAC-4, UTAC-5, UTAC-6, UTAC-7, UTAC-8, UTAC-9, UTAC-10, UTAC-15, UTAC-20, UTAC-21, UTAC-25 and UTAC-31 through the 22 tests tagged T4.
- UTAC-31: a missing mandatory field is reported with its own code, naming the contract and the field.
- UTAC-20: a blank or out-of-range `targetUser` is reported in the same first stop, with its own code.
- UTAC-15, UTAC-21: repeated identical lines on one contract are summed, and a divergent match field is a lines conflict.
- UTAC-4, UTAC-5, UTAC-6, UTAC-7, UTAC-8, UTAC-9, UTAC-10, UTAC-25: each contract-set rule returns its own error code, and none returns a partial set.

**Verification**: `yarn workspace integrator-core test -- merge-contracts`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/merge-contracts/types.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-contract-set.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add mandatory, repeated-line and contract-set checks`

### 5. [Done] Pure pipeline: B2C SKU index, supplementary class and SKU-line checks

**Depends on**:
- Task 4

**Brief Description**: Add three B2C-only pure functions, one file each, run in this order so every check sees the source contract of each line before anything is merged.

- `indexContractSetBySku`: groups the Venda, Remessa and Bonificado lines by kit-level SKU code, each line keeping its source contract.

- `classifySupplementary`, per SKU: sets `isSupplementary` on each of the SKU's lines.
  - With `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` off, a line bonified in the Venda is supplementary and one bonified in the Bonificado is standard. A sold line takes its SKU's bonified class.

  - With the feature flag on, it keeps the value Protheus sent, `false` when none was sent.

- `validateSkuLines`: Remessa presence and quantity, staff placement, and the Venda versus Bonificado line conflicts, which compare the classified `isSupplementary`.
  - Feature flag on: also the misplaced supplementary check, which wins over the lines conflict.
  - Feature flag off: a student SKU bonified in both contracts gets two classes, so it is a lines conflict naming both contracts.

The feature flag arrives as a boolean argument, so each function stays pure.

**Testable Acceptance criteria**:
- Covers UTAC-4, UTAC-5, UTAC-11, UTAC-12, UTAC-13, UTAC-17, UTAC-18, UTAC-19, UTAC-38 and UTAC-39 through the 23 tests tagged T5.
- UTAC-4, UTAC-5, UTAC-11, UTAC-13: the SKU index keeps each line's source contract, with or without a Bonificado.
- UTAC-18, UTAC-38, UTAC-39: the B2C 2027+ `isSupplementary` class, with the feature flag on and off.
- UTAC-12, UTAC-17, UTAC-18, UTAC-19, UTAC-38, UTAC-39: the SKU-line checks, with the feature flag on and off.

**Verification**: `yarn workspace integrator-core test -- merge-contracts`, with `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on and off.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/classify-supplementary.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add the B2C SKU index, supplementary class and SKU-line checks`

### 6. [Done] Pure pipeline: B2C merge, B2B translation and grades

**Depends on**:
- Task 5

**Brief Description**: Add three pure functions, one file each.

- `mergeB2CContracts`, B2C only: folds the validated SKU index into one agreement with the Venda's id, header and price rules and sold versus bonified quantities.
  - It runs only after `validateSkuLines` returns no violation, so it holds no rejection rule of its own.
  - It throws `MergeInputNotB2CError` on any B2B input, since the contract-set check upstream already keeps B2B contracts out.

- `translateB2BContract`, B2B only: each Venda becomes its own agreement with no merge.
  - It outputs `isSupplementary` as Protheus sent it, or `false`, and returns a warning for the base to log on a sold staff SKU.

- `deriveContractedSegmentsAndGrades`, B2C and B2B: grades from kit-level SKUs and standalone SKUs with no kit parent, never kit children, with four `bonused` entries per grade.

**Testable Acceptance criteria**:
- Covers UTAC-4, UTAC-5, UTAC-11, UTAC-12, UTAC-13, UTAC-14, UTAC-16, UTAC-22, UTAC-24, UTAC-25 and UTAC-26 through the 12 tests tagged T6.
- UTAC-4, UTAC-5, UTAC-11, UTAC-12, UTAC-13, UTAC-14, UTAC-16: the B2C merge output.
- UTAC-22, UTAC-25, UTAC-26: the B2B translation output, its `isSupplementary` and its warning.
- UTAC-24: grades from kit-level and standalone SKUs, with four `bonused` entries.

**Verification**: `yarn workspace integrator-core test -- merge-contracts`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/errors/merge-input-not-b2c.error.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/index.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add the B2C merge, the B2B translation and grades`

### 7. [Done] Base use case and the ALFA child (listing, SKU list, SKU detail)

**Depends on**:
- Task 1
- Task 2
- Task 6

**Brief Description**: Add `BaseProtheusMergedAgreementUseCase`, which runs the pipeline drawn in the code design above, and its first child, `ProtheusAlfaMergedAgreementUseCase`, which only fetches the ALFA contracts and maps them to `ContractInput`.

The base throws the rejection error with the plain-language messages, reports related-contract fetch failures by the LLD rules, and logs one info line with the extended log context. It derives grades on the listing before any unpacking.

On the SKU paths the base runs the existing `validateSkuBonification`, then `validateSkuShrinkStatus`, `unpackSalesAgreementKits` and `stripShrinkStatus`. Those run under `FEAT_FLAG_SKU_BONIFICATION_VALIDATION_ENABLED` and `FEAT_FLAG_SALES_AGREEMENT_PRODUCT_UNPACKING_ALFA_ENABLED` or `forceProductUnpacking`, exactly as the v1 algorithm does.

Update the two 'ALFA only' comments in `core/src/modules/sales-agreements/shared/utils/enrich-contracted-segments-and-grades.ts` (on the `includeBonusedForOtherTargetUsers` option and on the block that fills `bonused` for teacher, coordinator and other): BETA also passes `includeBonusedForOtherTargetUsers: true`, so the comments must say ALFA and BETA.

The base reads `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` through `configService` and passes it to the pure functions as a boolean. The ALFA child maps ALFA Protheus `suplementar` (`lib/src/protheus-client/src/alfa/types.ts:59`) into `ContractInput`. The v2 algorithm SKU output carries the classified `isSupplementary` on every SKU.

**Testable Acceptance criteria**:
- Covers UTAC-4, UTAC-5, UTAC-6, UTAC-12, UTAC-14, UTAC-15, UTAC-20, UTAC-22, UTAC-25, UTAC-26, UTAC-27, UTAC-29, UTAC-30, UTAC-31 and UTAC-38 through the 27 tests tagged T7.
- UTAC-4, UTAC-5, UTAC-12, UTAC-14, UTAC-15, UTAC-25, UTAC-38: the happy grids over every valid B2C and B2B combination.
- UTAC-6, UTAC-20, UTAC-27, UTAC-29, UTAC-30, UTAC-31: rejection wording, the mandatory-field and `targetUser` short-circuit and related-contract fetch failures.
- UTAC-22, UTAC-26: the ALFA mapping and the B2B warning log.

**Verification**: `yarn build:lib`, then `yarn workspace integrator-core test -- shared/use-cases`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/sales-agreements.module.ts`
- `core/src/modules/sales-agreements/shared/utils/enrich-contracted-segments-and-grades.ts`
- `lib/src/test-utils/src/fixtures/protheus/alfa/`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add the merged-agreement base use case and its ALFA child`

#### Pipeline implementation details

<details>
<summary>Routing, pipeline stages and interfaces</summary>

##### Route the request and read contracts

```mermaid
sequenceDiagram
  autonumber
  participant C as Caller (BKO, Store, order flow, consumer)
  participant K as Controller or consumer
  participant U as BaseProtheusMergedAgreementUseCase (brand child)
  participant P as Protheus or hub
  C->>K: GET with contractMerge2=true, or event for an enabled brand
  K->>U: year 2027+ and opted in or enabled
  U->>P: fetchContracts: read Venda, then related contracts
  P-->>U: contract payloads
```

##### Merge contract inputs and return the outcome

```mermaid
sequenceDiagram
  autonumber
  participant C as Caller (BKO, Store, order flow, consumer)
  participant U as BaseProtheusMergedAgreementUseCase (brand child)
  participant M as Pure pipeline functions
  U->>M: ContractInput list, plus the supplementary validation flag as a boolean
  alt accepted
    M-->>U: MergedSalesAgreement
    U-->>C: 200 or events
  else rejected
    M-->>U: violations
    U-->>C: 422, errors entry, or error callback and deleted message
  end
```

Technical failures while reading related contracts follow a different path: the listing reports the ERP error code with no retry, and the sync consumers retry then send the message to the DLQ with no callback.

##### Code design: the v2 algorithm pipeline

The base use case owns the whole pipeline; each brand child only fetches its contracts and maps them to `ContractInput`. Every box marked « pure » is a function in `core/src/modules/sales-agreements/shared/merge-contracts/`, one per file, with no I/O, logger or config read.

- Violations accumulate inside each stop and are thrown together, so on the v1 routes, events and orders one 422 names every problem found so far.

- The mandatory-field check runs first and short-circuits, because the later stops cannot reason about a contract with no id or a line with no SKU code.
  - It also rejects a blank or out-of-range `targetUser`, because the repeated-line merge and the B2C merge both branch on it.

- On B2C, every check runs before the merge, over one index of the contract set's lines by kit-level SKU code. The merge then only folds input already known to be valid.

- The merged agreement, nothing unpacked yet, feeds two SKU branches.
  - v1 routes, product sync and orders: `validateSkuShrinkStatus`, `unpackSalesAgreementKits` and `stripShrinkStatus` under the brand unpacking flags or `forceProductUnpacking`, unchanged.

  - v2 routes (`/v2/.../skus` and `/v2/.../skus/{sku}`): the merged SKUs become a `SkuOfferSources`, which the unchanged `buildSkuOffersV2` explodes into offers. The v2 base on `origin/main` runs no `validateSkuBonification`, so this branch skips it.

###### Pipeline overview

```mermaid
flowchart TD
  prepare["Fetch and validate contract inputs"]
  merge["Build the agreement by business model"]
  output["Project the caller-specific output"]
  reject["SalesAgreementRejectedError"]
  prepare -->|"Inputs valid"| merge
  prepare -->|"Required fields or contract set invalid"| reject
  merge -->|"Agreement accepted"| output
  merge -->|"SKU violations reject agreement on v1 routes, events and orders"| reject

```

###### Fetch and validate contract inputs

```mermaid
flowchart TD
  entry(["BaseProtheusMergedAgreementUseCase<br/>listAgreements, listSkus or getSku"])
  fetch["fetchContracts + toContractInput<br/>One implementation per brand"]
  mandatory["validateMandatoryFields"]
  repeated["mergeRepeatedSkuLines<br/>Once per contract"]
  contractSet["validateContractSet"]
  build["Build the agreement by business model"]
  reject["SalesAgreementRejectedError"]
  entry --> fetch --> mandatory
  mandatory -->|"Required fields missing or invalid targetUser rejects the request"| reject
  mandatory -->|"Validation can continue"| repeated --> contractSet
  contractSet -->|"Collected violations"| reject
  contractSet -->|"Valid contract set"| build

```

- ALFA and BETA fetch from Protheus by CNPJ, year and business model. GAMA lists contracts via the hub by CNPJ and uses
  `enrichChildSkusWithShrinkStatus`. Kit children are fetched for SKU paths only.

- `validateMandatoryFields` checks the contract ID, line list and each line's SKU code, quantities and price
  (`AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`). It accepts STUDENT, TEACHER, COORDINATOR or OTHER as `targetUser`
  (`AGREEMENT_INVALID_TARGET_USER`). On v2 SKU routes, an invalid target user drops the affected SKU before repeated lines are merged.

- `mergeRepeatedSkuLines` sums sold and bonified quantities separately. A divergent match field becomes a line-conflict violation.

- `validateContractSet` checks for blank classifications, the agreement year and B2B BONUS or SHIPMENT contract types.
  For B2C it also checks the Venda and Remessa pair, duplicate types, a requested Remessa or Bonificado ID and a B2B contract
  offered to the B2C merge.

###### Build the agreement by business model

```mermaid
flowchart TD
  model{"Venda modeloNegocio"}
  index["indexContractSetBySku<br/>Group lines by kit-level SKU and source contract"]
  supplementary["classifySupplementary"]
  sku["validateSkuLines"]
  rejected["SalesAgreementRejectedError"]
  mergeB2C["mergeB2CContracts<br/>Keep the Venda ID and header"]
  translateB2B["translateB2BContract<br/>Translate the Venda alone"]
  merged["MergedSalesAgreement<br/>Kit-level and standalone SKUs"]
  model -->|"B2C"| index --> supplementary --> sku
  sku -->|"Violations on v1 routes, events or orders"| rejected
  sku -->|"Valid SKUs, with violations reported per SKU on v2 routes"| mergeB2C --> merged
  model -->|"B2B"| translateB2B --> merged
```

- `classifySupplementary` assigns `isSupplementary` per line. With
  `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` off, it uses where the SKU is bonified. With the flag on,
  it uses the value sent by Protheus.

- `validateSkuLines` checks Remessa coverage and quantity at kit level, staff placement and Venda or Bonificado line
  conflicts. With the supplementary flag on, it also checks for misplaced supplementary items.

###### Project the caller-specific output

```mermaid
flowchart TD
  merged["MergedSalesAgreement"]
  grades["deriveContractedSegmentsAndGrades<br/>Kit-level and standalone SKUs only"]
  bonification["validateSkuBonification"]
  unpack["validateSkuShrinkStatus<br/>unpackSalesAgreementKits<br/>stripShrinkStatus"]
  offerSources["SkuOfferSources<br/>Merged SKU and nested kit child details"]
  offers["buildSkuOffersV2<br/>Explode kits into offers"]
  merged -->|"listAgreements"| grades
  merged -->|"v1 listSkus, getSku, product sync or orders"| bonification --> unpack
  merged -->|"v2 SKU listing or detail"| offerSources --> offers
```

- Agreement listing emits one entry per grade code and includes bonified counts for all four target users.

- `SkuOfferSources` retains `isShrinked` and `nestedChildSkusByKit`. Its `salesContractLegacyId` is the Venda ID
  and its `skuViolations` holds one entry per dropped SKU.

Signatures the tasks below build. The existing unpack helpers (`validateSkuBonification`, `validateSkuShrinkStatus`, `unpackSalesAgreementKits`, `stripShrinkStatus`) are reused as they are.

```ts
// core/src/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.ts
export abstract class BaseProtheusMergedAgreementUseCase<TRawContract> {
  listAgreements(schoolDocNumber: string, filters: AgreementFilters): Promise<AgreementListResult>;
  listSkus(agreementId: string, schoolDocNumber: string, options: SkuListOptions): Promise<Sku[]>; // throws SalesAgreementRejectedError
  getSku(agreementId: string, schoolDocNumber: string, skuId: string, options: SkuListOptions): Promise<Sku>;
  protected abstract fetchContracts(query: ContractQuery): Promise<FetchedContracts<TRawContract>>;
  protected abstract toContractInput(rawContract: TRawContract): ContractInput;
  protected abstract isProductUnpackingEnabled(forceProductUnpacking: boolean): boolean;
}
// @Injectable children, one per brand:
//   ProtheusAlfaMergedAgreementUseCase extends BaseProtheusMergedAgreementUseCase<AlfaProtheusContract>
//   ProtheusBetaMergedAgreementUseCase extends BaseProtheusMergedAgreementUseCase<BetaProtheusContract>
//   ProtheusGamaMergedAgreementUseCase  extends BaseProtheusMergedAgreementUseCase<GamaHubContract>

// core/src/modules/sales-agreements/shared/merge-contracts/types.ts
// Raw fields stay nullable: validateMandatoryFields and validateContractSet are the steps that reject a missing or blank one.
// Field names reuse the existing ones: sku, targetUser (BaseSalesAgreementItemsProtheus), contractType, sellableQuantity, bonusedQuantity (base-get-skus-from-sales-agreement-protheus.use-case.ts), agreementYear (SalesAgreementBase), fullPrice (Sku).
// fullPrice is the undiscounted catalog price, filled from Protheus storePrice; discountValue is the absolute discount, from Protheus storeDiscount.
// Not storePrice: on the Protheus input it is the catalog price, but on the Integrator's Sku it is the discounted price, so the middle layer would read either way.
// The existing base use-case still computes the output Sku.storePrice as fullPrice minus discountValue.
type ContractInput = { legacyId: string | null; contractType: SalesAgreementType | null; businessModel: BusinessModel | null; agreementYear: number | null; lines: ContractLineInput[] | null };
type ContractLineInput = { sku: string | null; targetUser: string | null; sellableQuantity: number | null; bonusedQuantity: number | null; fullPrice: number | null; discountValue?: number /* Protheus storeDiscount is optional; absent counts as 0 */; isSupplementary?: boolean; /* match fields; kit children ride along untouched */ };
type AgreementViolation = { errorCode: string; sku?: string; message: string };
// One entry per kit-level SKU code of a B2C contract set; a contract may hold a sold and a bonified line of one SKU.
type SkuContractLines = { sku: string; salesLines: ContractLineInput[]; shipmentLines: ContractLineInput[]; bonusLines: ContractLineInput[] };
type MergedSku = { sku: string; targetUser: TargetUser; sellableQuantity: number; bonusedQuantity: number; fullPrice: number; discountValue: number; isSupplementary: boolean; /* match fields and kit children; no source-contract lines */ };
type MergedSalesAgreement = { legacyId: string; /* the Venda's */ businessModel: BusinessModel; header: AgreementHeader; skus: MergedSku[] };

// core/src/modules/sales-agreements/shared/merge-contracts/<one file per function>.ts
function validateMandatoryFields(contracts: ContractInput[]): AgreementViolation[]; // also a blank or out-of-range targetUser, as AGREEMENT_INVALID_TARGET_USER
function mergeRepeatedSkuLines(contract: ContractInput): { contract: ContractInput; violations: AgreementViolation[] };
function validateContractSet(contracts: ContractInput[], requestedAgreementId: string): ContractSetResult;
type ContractSetResult =
  | { isValid: true; businessModel: BusinessModel.B2C; salesContract: ContractInput; shipmentContract: ContractInput; bonusContract: ContractInput | null }
  | { isValid: true; businessModel: BusinessModel.B2B; salesContract: ContractInput }
  | { isValid: false; violations: AgreementViolation[] };
type B2CContractSet = Extract<ContractSetResult, { businessModel: BusinessModel.B2C }>;
// B2C only, in this order; the merge runs only when validateSkuLines returns no violation.
function indexContractSetBySku(contractSet: B2CContractSet): SkuContractLines[];
function classifySupplementary(skuLines: SkuContractLines, options: { isSupplementaryValidationFeatureFlagOn: boolean }): SkuContractLines; // sets isSupplementary on every line
function validateSkuLines(skuIndex: SkuContractLines[], options: { isSupplementaryValidationFeatureFlagOn: boolean }): AgreementViolation[];
function mergeB2CContracts(contractSet: B2CContractSet, skuIndex: SkuContractLines[]): MergedSalesAgreement; // throws MergeInputNotB2CError (500, terminal) on any B2B contract
// B2B only:
function translateB2BContract(salesContract: ContractInput): { agreement: MergedSalesAgreement; warnings: string[] }; // the base logs the warnings
// B2C and B2B:
function deriveContractedSegmentsAndGrades(skus: MergedSku[]): SalesAgreementSegment[];
```

Error messages state the rule in plain language: an agreement query fails with "Sales agreement {id} is invalid: {violations}", and a SKU query with "Its agreement is invalid: {violations}". The duplicate-contract violation says the Venda cannot be matched to its Remessa or Bonificado.

</details>

### 8. [Done] Controller fork, SKU query params and cache guard (ALFA)

**Depends on**:
- Task 1
- Task 7

**Brief Description**: Read `contractMerge2` raw in the controller, fork the v1 or v2 algorithm by brand and an enablement constant (all false), add the `@Query` params the SKU GETs lack, and extend the cache guard test to cover query parameters.

The guard test asserts `contractMerge2` is in `cacheKeyParameters` for every sales-agreement GET listed in `terraform/api-gw/cached-api-methods.json`. Verify cache and 422 behavior on QA and paste the evidence in the PR.

**Testable Acceptance criteria**:
- Covers UTAC-1, UTAC-3, UTAC-4, UTAC-28 and UTAC-29 through the 8 tests tagged T8.
- UTAC-1, UTAC-3, UTAC-4, UTAC-28, UTAC-29: the e2e forks correctly, and QA shows separate cache entries and a 422.

**Verification**: `cd core && TZ=UTC NODE_OPTIONS='--experimental-vm-modules' yarn -s jest --maxWorkers=1 test/modules/sales-agreements/shared/controller.e2e.spec.ts` (core's `yarn test` ignores `*.e2e.*`, so it finds no test here), `yarn test` in `docs/`, and the QA commands pasted in the PR.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/controller.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `terraform/api-gw/cached-api-methods.json`
- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): fork the GETs on contractMerge2 for ALFA`

### 9. [Done] BETA child, fork and hub consumer

**Depends on**:
- Task 6
- Task 8
- Task 13

**Brief Description**: Add `ProtheusBetaMergedAgreementUseCase`, the BETA child of the base, register it in `sales-agreements.module.ts` and extend the controller fork. Then fork the BETA hub sync to the v2 algorithm with the error policy (rejection calls back and deletes; technical error retries then DLQ).

The BETA child fetches the BETA contracts and maps the BETA Protheus supplementary field into `ContractInput`. Its SKU paths unpack under `FEAT_FLAG_SALES_AGREEMENT_PRODUCT_UNPACKING_BETA_ENABLED` or `forceProductUnpacking`, as the v1 algorithm does.

Also fork the Vela BETA B2C order flow (`create-vela-order-beta-b2c-use-case`) to the v2 algorithm by the same enablement constant and translate a rejection with the non-retryable order error Task 13 adds, with its order tests.

**Testable Acceptance criteria**:
- Covers UTAC-1, UTAC-4, UTAC-22, UTAC-28, UTAC-31, UTAC-32, UTAC-33 and UTAC-34 through the 8 tests tagged T9.
- UTAC-1, UTAC-4, UTAC-22, UTAC-28, UTAC-31, UTAC-32, UTAC-33, UTAC-34 for BETA, including the Vela BETA B2C order fork and its rejection translation.

**Verification**: `yarn workspace integrator-core test -- protheus-beta-merged-agreement sync-hub-beta-sales-agreement create-vela-order-beta-b2c`.

First confirm the BETA Protheus supplementary field on a real payload. Extend the lib type when it is missing, then run `yarn build:lib` before core tests. A field absent from the source reaches the pipeline as not sent, which `classifySupplementary` already treats as `false` per UTAC-18.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.spec.ts`
- `core/src/modules/sales-agreements/sales-agreements.module.ts`
- `core/src/modules/sales-agreements/sync-hub-beta-sales-agreement/index.ts`
- `core/src/modules/orders/create-vela-order-beta-b2c-use-case/index.ts`
- `core/test/modules/orders/create-vela-order-beta-b2c-use-case/index.spec.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- lib type for the BETA Protheus agreement (if the field is missing)

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add the BETA merged-agreement child and fork`

### 11. [Done] GAMA child, hub listing resolver and fork

**Depends on**:
- Task 6
- Task 8
- Task 13

**Brief Description**: Add `ProtheusGamaMergedAgreementUseCase`, the GAMA child of the base, which resolves B2C contracts by CNPJ, year and model from the hub list, with new GAMA agreement fixtures. Register it in `sales-agreements.module.ts`, then fork the controller and the GAMA hub consumer for B2B only.

The GAMA child maps the GAMA hub supplementary field into `ContractInput`. Its SKU paths unpack under `FEAT_FLAG_SALES_AGREEMENT_PRODUCT_UNPACKING_GAMA_ENABLED` or `forceProductUnpacking`, as the v1 algorithm does.

Also fork the Vela GAMA B2C order flow (`create-vela-order-gama-b2c-use-case`) to the v2 algorithm by the same enablement constant and translate a rejection with the non-retryable order error Task 13 adds, with its order tests.

**Testable Acceptance criteria**:
- Covers UTAC-1, UTAC-4, UTAC-22, UTAC-28, UTAC-31, UTAC-32, UTAC-33 and UTAC-34 through the 8 tests tagged T11.
- UTAC-1, UTAC-4, UTAC-22, UTAC-28, UTAC-31, UTAC-32, UTAC-33, UTAC-34 for GAMA, including the Vela GAMA B2C order fork and its rejection translation.

**Verification**: `yarn workspace integrator-core test -- protheus-gama-merged-agreement sync-hub-gama-sales-agreement create-vela-order-gama-b2c`.

First confirm the GAMA hub supplementary field on a real payload. Extend the lib type when it is missing, then run `yarn build:lib` before core tests. A field absent from the source reaches the pipeline as not sent, which `classifySupplementary` already treats as `false` per UTAC-18.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.spec.ts`
- `core/src/modules/sales-agreements/sales-agreements.module.ts`
- `core/src/modules/sales-agreements/sync-hub-gama-sales-agreement/index.ts`
- `core/src/modules/orders/create-vela-order-gama-b2c-use-case/index.ts`
- `core/test/modules/orders/create-vela-order-gama-b2c-use-case/index.spec.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- lib type for the GAMA hub agreement (if the field is missing)

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): add the GAMA merged-agreement child and fork`

### 12. [Done] ALFA consumer fork and ALFA B2C callbacks

**Depends on**:
- Task 3
- Task 7
- Task 8

**Brief Description**: Fork the ALFA B2C agreement sync and its SKU sync to the v2 algorithm by the enablement constant Task 8 creates (all false), let the SKU sync stop swallowing errors, give it the ALFA B2C flow code `SYNC_ALFA_B2C_SALES_AGREEMENT_PRODUCTS` of its own, and publish the rejection callback. Technical errors retry then DLQ with no callback.

**Testable Acceptance criteria**:
- Covers UTAC-1, UTAC-32, UTAC-33 and UTAC-34 through the 4 tests tagged T12.
- UTAC-1, UTAC-32, UTAC-33, UTAC-34.

**Verification**: `yarn workspace integrator-core test -- sync-sales-agreements-protheus-alfa-b2c sync-sales-agreement-products-protheus-alfa-b2c sync-sales-agreement-products-by-snapshot`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.ts`
- `core/src/modules/sales-agreements/sync-sales-agreement-products-protheus-alfa-b2c/`
- `core/src/modules/sales-agreements/sync-sales-agreement-products-by-snapshot/index.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/index.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreement-products-protheus-alfa-b2c/index.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreement-products-by-snapshot/index.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): fork the ALFA B2C consumers with the new error policy`

### 13. [Done] ALFA order flows translate a rejection

**Depends on**:
- Task 3
- Task 7
- Task 8

**Brief Description**: Both ALFA order flows (Vela ALFA B2C and Lojix ALFA) already call the ALFA agreement and SKU use cases directly. Make them turn a rejected agreement into a new non-retryable error, so the callback publishes and the DLQ is skipped.

Each flow picks the v1 or v2 algorithm by the enablement constant Task 8 creates. Add order-flow tests on the v2 algorithm SKU format.

**Testable Acceptance criteria**:
- Covers UTAC-1 and UTAC-34 through the 2 tests tagged T13.
- UTAC-1: the ALFA order flows read the same enablement constant as the GET fork.
- UTAC-34: the Vela ALFA order flow publishes the callback, skips the DLQ and keeps the payload, and the Lojix ALFA order flow follows the same policy.

**Verification**: `yarn workspace integrator-core test -- create-vela-order-alfa-b2c create-lojix-alfa-order`.

**Files (logical order)**:
- `core/src/modules/orders/create-vela-order-alfa-b2c-use-case/index.ts`
- `core/src/modules/orders/create-lojix-alfa-order/index.ts`
- `core/src/modules/orders/orders.module.ts`
- `core/src/modules/orders/shared/errors/`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/test/modules/orders/create-vela-order-alfa-b2c-use-case/index.spec.ts`
- `core/test/modules/orders/create-lojix-alfa-order/index.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(orders): translate a rejected agreement into a non-retryable order error`

### 16. Script: agreements by CNPJ

**Depends on**:
- Task 8

**Brief Description**: Read each school's agreements through the Integrator GET with concurrency and rate parameters. A CNPJ with no 2027 B2C agreement is skipped and reported; a timeout or 5xx is reported, the rest continue, and the exit code is non-zero.

This task adds the jest setup of `scripts/sales-agreement-contract-merge/`, copied from the batch script folder, which has the same layout.

**Testable Acceptance criteria**:
- Covers UTAC-37 through the 1 test tagged T16.
- UTAC-37: a CNPJ whose GET times out or returns 5xx is reported, the rest continue, and the exit code is non-zero.

**Verification**: `yarn test` inside `scripts/sales-agreement-contract-merge/`, with a fake client counting in-flight GETs.

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/package.json`
- `scripts/sales-agreement-contract-merge/agreements-by-cnpj.ts`
- `scripts/sales-agreement-contract-merge/agreements-by-cnpj.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): read agreements by CNPJ with throttling`

### 17. Script: fake webhook upsert

**Depends on**:
- Task 16

**Brief Description**: Build a schema-valid webhook body from the GET listing (five routing fields real, the rest filler) and post it to the brand's webhook. Dry-run by default, post only with the post flag, with throttling.

**Testable Acceptance criteria**:
- Covers UTAC-35 through the 1 test tagged T17.
- UTAC-35: dry-run prints exact requests, posts nothing.

**Verification**: unit test of body building against the bundled OpenAPI webhook schema.

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/fake-webhook-upsert.ts`
- `scripts/sales-agreement-contract-merge/fake-webhook-upsert.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): add the fake webhook upsert`

### 19. Script: shadow test

**Depends on**:
- Task 8
- Task 16

**Brief Description**: Read 2027 agreements of ALFA, BETA and GAMA with and without `contractMerge2=true` and write a gitignored JSON and Markdown report with outcomes, ADD, UPDATE and REMOVE counts, HTTP status and duration, plus the 504 regression rule.

The report also lists every SKU whose student `bonusedQuantity` changes and, with `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on, every supplementary SKU found in a Bonificado. With that feature flag off, it lists the inferred class of each bonified student SKU, for the business team to check.

It lists the spec's known findings: GAMA CNPJ 11222333000181 (contracts 000101 and 000102) as a duplicate-contract rejection, and the 80 ALFA production contracts that arrive with a blank `tipoContrato` and a null `modeloNegocio`, any 2027 one of which rejects its school-year B2C agreement.

**Testable Acceptance criteria**:
- Covers UTAC-36 through the 7 tests tagged T19.
- UTAC-36: report carries outcome, ADD, UPDATE, REMOVE, status and duration; a 504 only with the merge marks the report not clean.
  - A 504 on both calls is listed as a timeout that exists without the merge.
  - The report also lists the items the Backoffice and Meu Acme B2C validate, and each remaining rejection with its named business owner.

**Verification**: unit tests on report building, then one run on stage.

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/shadow-test.ts`
- `scripts/sales-agreement-contract-merge/shadow-test.spec.ts`
- `.gitignore` (report output path)

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): add the shadow test report`

### 20. Enable ALFA

**Depends on**:
- Task 8
- Task 12
- Task 13
- Task 19

**Brief Description**: Flip the ALFA enablement constant after its gate passes (shadow report clean, BKO validated on stage, Meu Acme B2C consulted). The PR carries the deploy-day steps from the LLD.

**Testable Acceptance criteria**:
- Covers UTAC-2 through the 1 test tagged T20.
- UTAC-2.

**Verification**: e2e for the enabled brand, then the deploy-day steps in the LLD.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): enable the v2 algorithm for ALFA`

### 21. Enable BETA

**Depends on**:
- Task 9
- Task 20

**Brief Description**: Flip the BETA enablement constant after its own gate passes.

**Testable Acceptance criteria**:
- Covers UTAC-2 through the 1 test tagged T21.
- UTAC-2 for BETA.

**Verification**: e2e plus the deploy-day steps.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): enable the v2 algorithm for BETA`

### 22. Enable GAMA

**Depends on**:
- Task 11
- Task 21

**Brief Description**: Flip the GAMA enablement constant after its gate passes, which also needs the hub to list the Remessa.

**Testable Acceptance criteria**:
- Covers UTAC-2 through the 1 test tagged T22.
- UTAC-2 for GAMA.

**Verification**: e2e plus the deploy-day steps, after the hub lists the Remessa.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): enable the v2 algorithm for GAMA`

### 23. isSupplementary on every year (v1 and v2 algorithms)

**Depends on**:
- Task 11
- Task 22

**Brief Description**: Output `isSupplementary` from the v1 algorithm mappers of ALFA, BETA and GAMA on every year, so 2026 and older too; Task 1 already declares it in the schema. Expect one UPDATE wave from the changed hashes and note it in the PR with a post-deploy log check.

Tasks 23 and 25 each change every SKU hash in the product snapshot (new `isSupplementary` field, GAMA `isBonification`). Landing one before the last brand is enabled makes the UPDATE counts diverge from the shadow report, so both wait for Task 22.

**Testable Acceptance criteria**:
- Covers UTAC-22 through the 1 test tagged T23.
- UTAC-22.

**Verification**: mapper specs, `yarn contracts:validate`, and `yarn test` in `docs/`.

**Files (logical order)**:
- ALFA, BETA and GAMA SKU mappers under `core/src/modules/sales-agreements/`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): output isSupplementary on every year`

### 25. GAMA isBonification for every year

**Depends on**:
- Task 11
- Task 22

**Brief Description**: Compute GAMA `isBonification` as true only when all units are bonified, like ALFA and BETA, for every year and regardless of `contractMerge2`.

It waits for Task 22 for the reason stated in Task 23.

**Testable Acceptance criteria**:
- Covers UTAC-23 through the 1 test tagged T25.
- UTAC-23.

**Verification**: `yarn workspace integrator-core test -- get-skus-from-sales-agreement-protheus-is`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-protheus-is/index.ts`

**Commits (sketch, minimum)**: `integrator` - `fix(sales-agreements): compute GAMA isBonification from all items`

**Follow-up (out of this plan)**: feeding `SalesAgreementProductChangedV2` from the merged ALFA, BETA and GAMA sync consumers waits on Linear PROJ-1157, the v2 product sync, which is not built yet. It gets its own Linear ticket and blocks nothing in this plan.

## Files to Create or Modify

<details>
<summary>Files union</summary>

- `docs/integrator/paths/sales-agreements.yaml`
- `docs/integrator/schemas/sales-agreements.yaml`
- `docs/async-integrator/asyncapi.yaml`
- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/`
- `core/src/modules/sales-agreements/sales-agreements.module.ts`
- `core/src/modules/sales-agreements/shared/controller.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/src/modules/sales-agreements/shared/errors/sales-agreement-rejected.error.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/`
- `core/src/modules/sales-agreements/shared/utils/enrich-contracted-segments-and-grades.ts`
- `core/src/modules/sales-agreements/get-sales-agreements-protheus-alfa/`
- `core/src/modules/sales-agreements/get-sales-agreements-protheus-beta/`
- `core/src/modules/sales-agreements/get-sales-agreements-protheus-is/`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-alfa/`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-beta/`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-protheus-is/`
- `core/src/modules/sales-agreements/get-sku-from-sales-agreement-alfa-detail/`
- `core/src/modules/sales-agreements/get-sku-from-sales-agreement-beta-detail/`
- `core/src/modules/sales-agreements/get-sku-from-sales-agreement-gama-detail/`
- `core/src/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.ts`
- `core/src/modules/sales-agreements/sync-sales-agreement-products-protheus-alfa-b2c/`
- `core/src/modules/sales-agreements/sync-sales-agreement-products-by-snapshot/index.ts`
- `core/src/modules/sales-agreements/sync-hub-beta-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/sync-hub-gama-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/sync-hub-sales-agreement/errors/unsupported-business-model.error.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/`
- `core/.env.local.example`
- `core/test/modules/sales-agreements/`
- `lib/src/test-utils/src/fixtures/protheus/alfa/`
- `terraform/qa.params`
- `terraform/stage.params`
- `terraform/prod.params`
- `terraform/api-gw.tf`
- `terraform/api-gw/variables.tf`
- `terraform/api-gw/main.tf`
- `terraform/api-gw/cached-api-methods.json`
- `scripts/sales-agreement-contract-merge/`
- `.gitignore`
- `core/src/modules/sales-agreements/`
- `core/src/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/errors/merge-input-not-b2c.error.ts`
- `core/src/modules/orders/create-vela-order-alfa-b2c-use-case/index.ts`
- `core/src/modules/orders/create-vela-order-beta-b2c-use-case/index.ts`
- `core/src/modules/orders/create-vela-order-gama-b2c-use-case/index.ts`
- `core/test/modules/orders/create-vela-order-beta-b2c-use-case/index.spec.ts`
- `core/test/modules/orders/create-vela-order-gama-b2c-use-case/index.spec.ts`
- `core/test/modules/orders/create-vela-order-alfa-b2c-use-case/index.spec.ts`
- `core/test/modules/orders/create-lojix-alfa-order/index.spec.ts`
- lib type for the BETA Protheus agreement (if the field is missing)
- lib type for the GAMA hub agreement (if the field is missing)
- `core/src/modules/orders/create-lojix-alfa-order/index.ts`
- `core/src/modules/orders/orders.module.ts`
- `core/src/modules/orders/shared/errors/`
- `core/src/modules/sales-agreements/index.ts`
- `core/src/modules/sales-agreements/shared/types.ts`
- `core/src/modules/sales-agreements/get-sales-agreements-by-contrated-brands/index.ts`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/get-sku-detail-from-sales-agreement/get-sku-detail-from-sales-agreement.use-case.ts`
- `core/src/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/index.ts`
- `core/src/modules/sales-agreements/sync-hub-gama-sales-agreement-products/index.ts`
- `core/src/modules/sales-agreements/sync-hub-beta-sales-agreement-products/index.ts`
- `core/src/modules/sales-agreements/shared/use-cases/base-get-skus-v2-from-sales-agreement.use-case.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-beta/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-is/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/shared/controller-v2.ts`
- `core/src/modules/sales-agreements/shared/types-v2.ts`
- `core/src/modules/sales-agreements/shared/errors/sales-agreement-sku-rejected.error.ts`
- `core/src/modules/sales-agreements/shared/errors/index.ts`
- `docs/designs/sales-agreements_2027-contract-merge_lld.md`

- `docs/test/integrator/endpoints/definitions/sales-agreements/getSalesAgreementsFromSchool.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkusFromSalesAgreement.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkuFromSalesAgreement.ts`
- `core/src/modules/sales-agreements/sync-sales-agreement-products-protheus-alfa-b2c/index.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/error-code.enum.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/sales-agreement-rejected.classifier.ts`
- `core/src/modules/error-callbacks/shared/error-classifiers/index.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/types.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-contract-set.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/classify-supplementary.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/index.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/index.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreement-products-protheus-alfa-b2c/index.spec.ts`
- `core/test/modules/sales-agreements/sync-sales-agreement-products-by-snapshot/index.spec.ts`
- `scripts/sales-agreement-contract-merge/package.json`
- `scripts/sales-agreement-contract-merge/cnpjs-by-brand.ts`
- `scripts/sales-agreement-contract-merge/cnpjs-by-brand.spec.ts`
- `scripts/sales-agreement-contract-merge/agreements-by-cnpj.ts`
- `scripts/sales-agreement-contract-merge/agreements-by-cnpj.spec.ts`
- `scripts/sales-agreement-contract-merge/fake-webhook-upsert.ts`
- `scripts/sales-agreement-contract-merge/fake-webhook-upsert.spec.ts`
- `scripts/sales-agreement-contract-merge/replay.ts`
- `scripts/sales-agreement-contract-merge/replay.spec.ts`
- `scripts/sales-agreement-contract-merge/shadow-test.ts`
- `scripts/sales-agreement-contract-merge/shadow-test.spec.ts`
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-protheus-is/index.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkusFromSalesAgreementV2.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkuFromSalesAgreementV2.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-beta/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-is/index.spec.ts`
- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
</details>

## Threat Model

<details>
<summary>Security checklist</summary>

- [x] untrusted input enters (user input, webhooks, files, LLM output): the `contractMerge2` value and the fake webhook bodies.
  - Mitigated by comparing the raw value to the literal `true` and declaring it in OpenAPI so the middleware validates it.
  - Webhook bodies are built to pass the same OpenAPI check.

- [x] permissions change (who can see/do what): BKO moves from the shared `uat_test` key to its own key.
  - Mitigated by a dedicated key whose usage plan gets a throttle in the last phase.

- [x] personal data (PII/LGPD) is stored, logged, or shared: school CNPJs enter logs and the shadow report.
  - Mitigated by logging only CNPJ and ids as the repo already does, and by writing reports to a gitignored path.

- [x] a secret/credential is read, written, or could be logged: the BKO key and the scripts' own API key.
  - Mitigated by handing the BKO key's value to the BKO team outside the repo and reading script credentials from environment variables only.
  - Dry-run never prints them.

- [ ] code, shell, or SQL is built from input (injection)

</details>

## Technical Decisions

<details>
<summary><strong>DECISION:</strong> v2 algorithm as a new base use case with one child per brand, v1 algorithm as the renamed current code</summary>

- **DECISION:** __Chose__ a new `BaseProtheusMergedAgreementUseCase` owning the pure pipeline, with one child per brand that only fetches its contracts through the existing Protheus clients, and the v1 algorithm renamed and untouched.

  - __Because__ 2026 traffic carries no regression risk, the brands share one pipeline the way the PIC agreements sync shares its base, and retirement deletes the fork.

  - __Discarded__ subclassing the v1 algorithm Protheus bases: the GAMA SKU use case does not extend them and base edits would leak into the v1 algorithm.

  - __Discarded__ an `if (v2)` branch inside today's use cases: it puts risk on 2026 and retirement means unpicking branches.

</details>

<details>
<summary><strong>DECISION:</strong> Small vertical PRs in the user's order</summary>

- **DECISION:** __Chose__ BKO key, OpenAPI, rename, pure pipeline, base use case with the ALFA child, wiring, BETA, GAMA, ALFA consumers and one PR per script, then per-brand enablement.
  - __Because__ BKO can test ALFA on QA about two days in, and starts on its own key from the first PR.
  - __Discarded__ layered horizontal PRs and merge core inside the ALFA PR: scripts before brand code delay BKO, and shared rules double that PR.

</details>

<details>
<summary><strong>DECISION:</strong> Scripts run locally against the deployed HTTP API</summary>

- **DECISION:** __Chose__ local scripts using the environment base URL and an API key from an environment variable (never the BKO key, per the LLD's D-25), with reports in a gitignored path.
  - __Because__ no new infra is needed and the cache key and middleware are exercised.
  - __Discarded__ a GitHub Actions job (CI secrets and a workflow for a few manual runs) and in-process use-case calls (skip the controller and cache).

</details>

<details>
<summary><strong>DECISION:</strong> Accept the snapshot UPDATE wave from isSupplementary</summary>

- **DECISION:** __Chose__ accepting one UPDATE per SKU on the first sync, with a PR note and a post-deploy log check, __because__ real later changes must still publish.
  - __Discarded__ a snapshot rewrite (consumers never learn the field) and excluding the field from the hash (hides real changes).

</details>

<details>
<summary><strong>DECISION:</strong> isSupplementary and quantity are optional in the shared SKU schema</summary>

- **DECISION:** __Chose__ optional properties described as always sent by ALFA, BETA and GAMA, __because__ DELTA has neither concept, and mapper tests guarantee presence.
  - __Discarded__ DELTA sending false (misleading) and required-nullable.

</details>

<details>
<summary><strong>DECISION:</strong> No-opt-in changes get their own PRs after the brand PRs</summary>

- **DECISION:** __Chose__ separate PRs for isSupplementary and GAMA isBonification, __because__ the BKO path stays short.
  - __Discarded__ folding them into the OpenAPI PR (mixes contract and v1 algorithm behavior).

</details>

<details>
<summary><strong>DECISION:</strong> Fake webhook body built from the GET listing</summary>

- **DECISION:** __Chose__ real routing fields plus schema-valid filler, __because__ the consumer re-reads Protheus and the body must pass middleware validation.
  - __Discarded__ reading Protheus REST directly (needs local credentials) and sending only routing fields (fails validation).

</details>

<details>
<summary><strong>DECISION:</strong> Plan-level naming choices</summary>

- **DECISION:** __Chose__ `merge-contracts/` under `sales-agreements/shared/`, sibling `v2.ts` files, `contract-merge-rollout.ts` for the enablement constant, and `scripts/sales-agreement-contract-merge/`.
  - __Because__ the sources fix no names and these follow repo naming and the LLD's `scripts/` location.
  - __Discarded__ nothing; names change freely until execution starts.

</details>

<!-- ── execution begins below; entries above are frozen, append-only below ── -->

<details>
<summary><strong>DECISION:</strong> Declare isSupplementary in the OpenAPI PR</summary>

- **DECISION:** __Chose__ declaring `isSupplementary` in the OpenAPI PR and letting the v2 algorithm emit it from its first PR.
  - __Because__ the v2 algorithm output carries it, the shadow report reads it, and an undeclared field leaves BKO coding against an undocumented contract.
  - __Discarded__ keeping the declaration with the v1 algorithm output change in Task 23.

</details>

<details>
<summary><strong>DECISION:</strong> One base use case for the v2 algorithm, one child per brand</summary>

- **DECISION:** __Chose__ `BaseProtheusMergedAgreementUseCase`, which owns the pipeline, with ALFA, BETA and GAMA children that only fetch and map contracts.
  - __Because__ it mirrors the PIC Agreements Sync base, and the three brands share every rule after the fetch.

  - __Supersedes__ the sibling `v2.ts` files and the discarded subclassing above. The new base never extends a v1 algorithm base, so the v1 algorithm stays untouched.

  - __Discarded__ per-brand `v2.ts` files calling one merge function: each would repeat the pipeline order, error handling and logging.

</details>

<details>
<summary><strong>DECISION:</strong> Split the merge into small pure functions, one per pipeline stop</summary>

- **DECISION:** __Chose__ one pure function per stop under `shared/merge-contracts/`, with no I/O, logger or config read.
  - __Because__ the merge and the violation checks are separate concerns, and grades are reused by B2C and B2B.
  - __Discarded__ one `mergeSalesAgreementContracts` that checks and merges at once: its tests mixed several business rules per title.

</details>

<details>
<summary><strong>DECISION:</strong> The mandatory-field and targetUser check short-circuits; the later checks accumulate</summary>

- **DECISION:** __Chose__ to stop on a missing mandatory field or an invalid `targetUser` right after the fetch, and to collect every other violation before one throw.
  - __Because__ later stops cannot reason about a contract with no id, while one 422 naming every other problem saves round-trips.

  - __Because__ the repeated-line merge matches lines on `targetUser`, and the B2C merge keeps or drops a Remessa SKU by it, so an invalid one would mislead both.

  - __Discarded__ checking `targetUser` in `validateSkuLines`, after the merges had already branched on it.

  - __Discarded__ reusing an existing code for a missing field: `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` points the reader at Protheus data, not at a merge rule.

</details>

<details>
<summary><strong>DECISION:</strong> On B2C, validate over one SKU index before the merge</summary>

- **DECISION:** __Chose__ `indexContractSetBySku`, then `classifySupplementary`, then `validateSkuLines`, then `mergeB2CContracts`, all over one index of lines by kit-level SKU code.
  - __Because__ every SKU-line rule needs each line's source contract, and the merge then only folds input already known to be valid.

  - __Because__ `classifySupplementary` must run before the checks, since with the feature flag off the Venda versus Bonificado conflict compares the class the place gives, never the value Protheus sent.

  - __Discarded__ checking after the merge: `MergedSku` would have to carry its source-contract lines only for the checks to read them back.

  - __Discarded__ comparing the sent `isSupplementary` with the feature flag off: Protheus sends it empty today, so a valid Venda and Bonificado pair would read as conflicting.

- **DECISION:** __Chose__ `classifySupplementary` as B2C 2027+ only, with `translateB2BContract` outputting the sent value or `false`.
  - __Because__ the place only means something when a B2C Venda and Bonificado both exist, and the v1 algorithm mappers already output the sent value on every year.

</details>

<details>
<summary><strong>DECISION:</strong> A B2B contract given to the B2C merge is a programming error</summary>

- **DECISION:** __Chose__ `mergeB2CContracts` throwing `MergeInputNotB2CError` (500, terminal) on any B2B input.
  - __Because__ `validateContractSet` already rejects a B2B Remessa or Bonificado for a B2C Venda, so a B2B input here means the pipeline broke.
  - __Discarded__ returning a violation from the merge: it would report one data problem twice.

</details>

<details>
<summary><strong>DECISION:</strong> Grades come from kit-level SKUs, before any unpacking</summary>

- **DECISION:** __Chose__ deriving grades on the listing from kit-level SKUs and standalone SKUs with no kit parent, and unpacking only on the SKU paths.
  - __Because__ grades count what the school contracted, and unpacked kit children would count one kit several times.
  - __Discarded__ deriving grades after unpacking.

</details>

<details>
<summary><strong>DECISION:</strong> A v2 algorithm agreement lists all four bonused targetUsers</summary>

- **DECISION:** __Chose__ STUDENT, TEACHER, COORDINATOR and OTHER on every grade's `bonused`, at 0 when none is bonified, for the v2 algorithm only.
  - __Because__ consumers read a fixed shape, and the v1 algorithm output stays unchanged for 2026.
  - __Discarded__ the same change on the v1 algorithm: it would change 2026 output with no request for it.

</details>

<details>
<summary><strong>DECISION:</strong> Name the feature flag explicitly in code and test titles</summary>

- **DECISION:** __Chose__ the parameter name `isSupplementaryValidationFeatureFlagOn`, and test titles naming `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on or off.
  - __Because__ "the flag" was ambiguous next to the unpacking and bonification flags on the same path.
  - __Discarded__ a short name such as `validatePlacement`.

</details>

<details>
<summary><strong>DECISION:</strong> Order the pure-pipeline tasks by pipeline stop</summary>

- **DECISION:** __Chose__ to split Tasks 4, 5 and 6 by pipeline stop, in pipeline order.
  - Task 4: types, mandatory fields, repeated lines and the contract set.
  - Task 5: the B2C merge and the B2B translation.
  - Task 6: the supplementary class, the SKU-line checks and the grades.
  - Superseded by the final Task Breakdown: Task 5 owns the B2C SKU index, supplementary class and SKU-line checks. Task 6 owns B2C merge, B2B translation and grades.
  - __Because__ each task then ships stops whose inputs already exist, and the PR-4 review reads in pipeline order.
  - __Discarded__ grouping by rule family (contract checks, SKU checks, assembly), which split one stop across tasks.

</details>

<details>
<summary><strong>DECISION:</strong> Keep isProductUnpackingEnabled on the merged readers for v1</summary>

- **DECISION:** __Chose__ keeping `isProductUnpackingEnabled(forceProductUnpacking)` on the merged readers for the v1 routes.
  - It leaves together with the v1 unpacking when ADR 29's retirement of it lands.

  - __Because__ the v1 unpacking still runs in QA, Stage and orders, and has no removal date.

  - __Discarded__ removing the hook now.

</details>
