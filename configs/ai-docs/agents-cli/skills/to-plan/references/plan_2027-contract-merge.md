---
# performance-check budget override, approved by the user 2026-11-21.
# A finished, real-sized plan kept whole as a worked example: trimming or
# splitting it would stop it showing the finished shape it exists to show.
# plan-writer opens one section at a time through the contents list below.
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
- [Technical Facts](#technical-facts)
- [Technical Approach & High Level Architecture](#technical-approach--high-level-architecture)
- [Threat Model](#threat-model)
- [General Flow](#general-flow)
- [Testable Acceptance Criteria](#testable-acceptance-criteria)
- [PR Breakdown](#pr-breakdown)
- [Open Questions](#open-questions)
- [Task Breakdown](#task-breakdown)
- [Task Breakdown](#task-breakdown)
- [Files to Create or Modify](#files-to-create-or-modify)
- [Technical Decisions](#technical-decisions)

## Executive Summary

The Integrator will return one merged SALES agreement per 2027 B2C school, by merging its Venda, Remessa and optional Bonificado contracts, for ALFA, BETA and GAMA. The delivery is 30 tasks in 26 pull requests.

Today's use cases are renamed, unchanged, to the v1 algorithm, so 2026 traffic carries no regression risk. The v2 algorithm is one base use case, `BaseProtheusMergedAgreementUseCase`, with one child per brand over a pipeline of pure functions. A request opts in with `contractMerge2=true`, or a brand is enabled by a code constant shipped in its own deploy.

Any violation rejects the whole agreement through one `SalesAgreementRejectedError` (422, non-retryable), except on the v2 SKU routes, where a SKU-level violation drops only its SKU. A shadow test and a replay script prove each brand before its enablement deploy, in the order ALFA, BETA, GAMA.

Prod check after deploy: no

## Glossary

- **B2B agreement** is the Venda (SALES) on its own for a business-to-business school.

- **B2C agreement** combines the Venda (SALES), the Remessa (SHIPMENT), and an optional Bonificado (BONUS) for a business-to-consumer school.

- **Base merge use case** is `BaseProtheusMergedAgreementUseCase`. It runs the shared pipeline to validate, classify and merge mapped contracts.

- **BKO** is the Backoffice caller that reads agreements.

- **`ContractInput`** is the common contract shape that each brand implementation produces from its ERP data.

- **DLQ** is the dead-letter queue where messages wait for investigation after technical read failures exhaust their retries.

- **Integrator** serves agreement reads and processes agreement sync events.

- **`MergedSalesAgreement`** is the pipeline's agreement output with kit-level and standalone SKUs.

- **Protheus** is the enterprise resource planning system for ALFA, BETA and GAMA. GAMA exposes its Protheus contracts through the hub.

- **Replay** resends agreement upserts.

- **`SalesAgreementRejectedError`** signals a merge-rule violation. It can produce HTTP 422, a listing error or an error callback. On v2 SKU routes, a SKU-level violation affects only its SKU.

- **Shadow test** compares the original and merged agreement results.

- **SKU** means stock-keeping unit and identifies a kit, a child item or a standalone item.

- **Task and pull request dependencies** use `TN` for task N and `PRN` for pull request N. An arrow runs from a prerequisite to the item that needs it.

- **v1 algorithm** reads contracts using the original implementation.

- **v2 algorithm** merges contracts for year 2027 or later when the request supplies `contractMerge2=true` or the brand is enabled. Algorithm versions are independent of HTTP route versions.

---
## Technical Facts

- The v1 algorithm use cases are today's code, renamed; 2026 traffic keeps reading through them.

- GAMA exposes its Protheus contracts through the hub, while ALFA and BETA expose their own Protheus.

- The API Gateway cache key includes `contractMerge2`, so a v2 read never serves a cached v1 answer.

- The integrator-middleware validates every request against the OpenAPI document before the controller runs.

- The GAMA SKU use case does not extend the Protheus bases of the v1 algorithm.

- Scripts call the deployed HTTP API with their own API key, separate from BKO's.

---
## Technical Approach & High Level Architecture

The Integrator returns one SALES agreement per 2027 B2C school by merging its Venda, Remessa and optional Bonificado contracts. The controller and the sync consumers fork by brand between the v1 algorithm (today's code, renamed) and the v2 algorithm (contract merge).

- The v2 algorithm is one shared base use case, `BaseProtheusMergedAgreementUseCase`, with one child per brand (ALFA, BETA, GAMA) that only fetches its contracts and maps them to the merge input.
  - The base runs a pipeline of pure, brand-agnostic functions, detailed ahead.

  - Most rules apply only to B2C agreements; the rules shared with B2B are named in each function below.

- The v1 algorithm stays byte-for-byte today's behavior, so 2026 traffic carries no regression risk and retirement means deleting the fork.

- The v2 algorithm opts in per request with `contractMerge2=true` (literal `true` only), or per brand by a code constant shipped in its own deploy.

- On the v1 GET routes, events and orders, any violation rejects the whole agreement through one `SalesAgreementRejectedError` (422, non-retryable) with one callback classifier.
  - The v2 SKU routes are the exception (Tasks 29 and 31): an agreement-level code answers 422, while a SKU-level code drops only its SKU.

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

Trade-offs the diagram cannot show:

- The v2 algorithm gets its own base and never subclasses the Protheus bases of the v1 algorithm, so base edits cannot leak into the v1 algorithm.

- The new `isSupplementary` field changes every SKU hash, so one UPDATE wave follows the first sync of each agreement; accepted, no migration.

---
## Threat Model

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

---
## General Flow

### Overview

```mermaid
flowchart TD
  read["Route the request and read contracts"]
  merge["Merge contract inputs and return the outcome"]
  legacy["v1 algorithm"]
  read -->|"Not opted in or contract predates 2027"| legacy
  read -->|"2027+ inputs ready"| merge
```

### Route the request and read contracts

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

### Merge contract inputs and return the outcome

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

### Code design: the v2 algorithm pipeline

The base use case owns the whole pipeline; each brand child only fetches its contracts and maps them to `ContractInput`. Every box marked « pure » is a function in `core/src/modules/sales-agreements/shared/merge-contracts/`, one per file, with no I/O, logger or config read.

- Violations accumulate inside each stop and are thrown together, so on the v1 routes, events and orders one 422 names every problem found so far.

- The mandatory-field check runs first and short-circuits, because the later stops cannot reason about a contract with no id or a line with no SKU code.
  - It also rejects a blank or out-of-range `targetUser`, because the repeated-line merge and the B2C merge both branch on it.

  - The v2 SKU routes are the exception for `targetUser`, which does not short-circuit there (Task 31).

- On B2C, every check runs before the merge, over one index of the contract set's lines by kit-level SKU code. The merge then only folds input already known to be valid.

- The merged agreement, nothing unpacked yet, feeds two SKU branches.
  - v1 routes, product sync and orders: `validateSkuShrinkStatus`, `unpackSalesAgreementKits` and `stripShrinkStatus` under the brand unpacking flags or `forceProductUnpacking`, unchanged.

  - v2 routes (`/v2/.../skus` and `/v2/.../skus/{sku}`): the merged SKUs become a `SkuOfferSources`, which the unchanged `buildSkuOffersV2` explodes into offers. The v2 base on `origin/main` runs no `validateSkuBonification`, so this branch skips it.

  - Task 29 builds the v2 branch, and Task 31 sets how SKU-level violations and the grade clash behave on the v2 routes.

#### Pipeline overview

```mermaid
flowchart TD
  prepare["Fetch and validate contract inputs"]:::start
  merge["Build the agreement by business model"]
  output["Project the caller-specific output"]
  reject["SalesAgreementRejectedError"]
  prepare -->|"Inputs valid"| merge
  prepare -->|"Required fields or contract set invalid"| reject
  merge -->|"Agreement accepted"| output
  merge -->|"SKU violations reject agreement on v1 routes, events and orders"| reject

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

#### Fetch and validate contract inputs

```mermaid
flowchart TD
  entry(["BaseProtheusMergedAgreementUseCase<br/>listAgreements, listSkus or getSku"]):::start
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

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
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

#### Build the agreement by business model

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

#### Project the caller-specific output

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


---
## Testable Acceptance Criteria

### UTAC-1: While a request has no `contractMerge2` (before enablement), has `contractMerge2=false`, or concerns a 2026 agreement, the GET endpoints, events and orders shall behave exactly as today, except for the changes that ship regardless of opt-in
<details>
<summary>Scenario</summary>

- **Given** a brand not yet enabled, or a 2026 agreement of any brand
- **When** any of the 3 GETs is called without the querystring, or events and orders run
- **Then** output, errors, HTTP statuses, events and orders equal today's, and 2026 duplicate lines keep "first line wins"

- **And** the exceptions are:
  - the error policy for this initiative's errors.
  - the ALFA B2C SKU flow aligned to BETA and GAMA.
  - GAMA hub consumption of B2C events.
  - GAMA `isBonification`, `quantity` and `returnable`.

- **And** negative case: a request with `contractMerge2=false`, or without `contractMerge2`, returns today's output

- **And** a request with `contractMerge2=1` or an empty `contractMerge2` returns 400 from the middleware, since only `true` and `false` are accepted

</details>

**Automated tests**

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

**Proofs**

- The existing v1 algorithm specs, run unchanged (step 4 of 7): the existing v1 algorithm specs call the renamed use cases directly.
- The fork tests that keep the v1 algorithm while the enablement constant is false (step 4 of 7): events and orders staying on today's behavior ride on the renamed v1 algorithm specs running unchanged and on these fork tests.

### UTAC-2: When a brand has been enabled by deploy, a 2027 GET without the querystring shall return the v2 algorithm result and 2026 shall stay on the v1 algorithm
<details>
<summary>Scenario</summary>

- **Given** the ALFA enablement deploy is live and the cache TTL has passed
- **When** a 2027 ALFA GET is called without `contractMerge2`, and a 2026 GET likewise
- **Then** the 2027 response equals the v2 algorithm output and the 2026 response equals the v1 algorithm output

</details>

**Automated tests**

- `enablement e2e specs, one per brand PR`
  - `it("should return the v2 algorithm for a 2027 GET without the querystring and the v1 algorithm for 2026 once the brand is enabled"); // T20`
  - `it("should return the v2 algorithm for a 2027 GET without the querystring and the v1 algorithm for 2026 once the brand is enabled"); // T21`
  - `it("should return the v2 algorithm for a 2027 GET without the querystring and the v1 algorithm for 2026 once the brand is enabled"); // T22`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-3: While ALFA is enabled, BETA and GAMA shall stay on the v1 algorithm
<details>
<summary>Scenario</summary>

- **Given** the ALFA enablement deploy is live
- **When** a 2027 BETA and a 2027 GAMA GET are called without `contractMerge2`
- **Then** both return the v1 algorithm output

</details>

**Automated tests**

- `enablement e2e specs, one per brand PR`
  - `it("should keep BETA and GAMA on the v1 algorithm while only ALFA is enabled"); // T20`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-4: Where `contractMerge2` is in the listing's cache key, a request with `contractMerge2=true` and one without it shall never share a cache entry
<details>
<summary>Scenario</summary>

- **Given** `contractMerge2` among the listing's cache-key parameters, guarded by the contract test
- **When** the same school is listed with `contractMerge2=true` and without it
- **Then** each request is cached under its own entry and neither serves the other's response

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should list contractMerge2 in the cacheKeyParameters of the three v1 GET routes"); // T1`
  - `it("should list contractMerge2 in the cacheKeyParameters of the three v1 GET routes"); // T8`
  - `it("should include contractMerge2 in the cache key of every cached sales-agreement GET listed in cached-api-methods.json"); // T8`
  - `it("should validate contractMerge2 variations on the three v1 GET endpoints"); // T1`
- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should not share a cache entry between a request with contractMerge2=true and one without it"); // T8`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-5: When a rejected agreement was served from cache, the GET endpoint shall keep serving that rejection until the cache TTL expires
<details>
<summary>Scenario</summary>

- **Given** a rejected agreement cached (prod TTL 900 s, stage 300 s) and the data then fixed in Protheus
- **When** the same GET is repeated before the TTL ends
- **Then** the rejection is still returned; after the TTL the merged agreement is returned

</details>

**Automated tests**

- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should keep serving a cached rejection until the cache TTL ends, then the merged agreement"); // T8`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-6: When a 2027 B2C school with a Venda and a Remessa (and optionally a Bonificado) is listed with `contractMerge2=true`, the listing endpoint shall return 1 SALES agreement with the Venda's id, header from the Venda and grades from the merged SKUs
<details>
<summary>Scenario</summary>

- **Given** an ALFA 2027 B2C school with 1 Venda, 1 Remessa and 1 Bonificado
- **When** `GET /v1/schools/{CNPJ}/sales-agreements?contractMerge2=true`
- **Then** `successes` holds exactly 1 SALES whose id is the Venda's legacy id
- **And** its header fields equal the Venda's, and `contractedSegmentsAndGrades` is derived from the SKUs of all three contracts

</details>

**Automated tests**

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-7: Where a B2C school has no Bonificado, the listing endpoint shall compose the agreement from the Venda and the Remessa without an error
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with 1 Venda and 1 Remessa only
- **When** listed with `contractMerge2=true`
- **Then** 1 SALES is returned and `errors` is empty

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should return the set without a Bonificado when the school has none"); // T4`
- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should index a set with no Bonificado when the school has none"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should return the agreement from the Venda and the Remessa when there is no Bonificado"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-8: If the only Remessa of a B2C Venda is registered B2B, then the listing shall reject the B2C agreement for the missing pair and report the B2B Remessa as its own data-quality error
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C Venda and a B2B Remessa for the same CNPJ and year
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has an entry for the Venda's id with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`, and a separate entry under the B2B Remessa's id

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should never put a B2B Remessa or a B2B Bonificado in a B2C contract set"); // T4`
  - `it("should reject the B2C agreement with the missing sales or shipment code when its only Remessa is B2B"); // T4`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-9: If a B2B BONUS or SHIPMENT contract is queried, or a B2C BONUS or SHIPMENT is queried directly by its own legacy id, then the endpoint shall return a data-quality error
<details>
<summary>Scenario</summary>

- **Given** a B2B Remessa, and separately a B2C Bonificado
- **When** each is queried by its own legacy id with `contractMerge2=true` on `GET /v1/schools/:docNumber/sales-agreements/:id/skus` (and `/skus/:sku`)
- **Then** the B2B contract returns 422 with a data-quality message, and the B2C one is rejected as a data-quality error; 2.0 consumers query by the Venda's id

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject a B2B Bonificado or a B2B Remessa as its own data-quality error"); // T4`
  - `it("should reject a B2C Remessa or Bonificado queried directly by its own id"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should answer a SKU query by the id of a B2B Bonificado or B2B Remessa with a data-quality rejection"); // T7`
  - `it("should reject a SKU query by the own id of a B2C Remessa or Bonificado"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-10: If a 2027 contract has a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`, then the listing shall reject the school-year B2C agreement with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
<details>
<summary>Scenario</summary>

- **Given** an BETA Cortesia contract with empty `modeloNegocio` (today silently dropped by the B2C filter)
- **And** a contract whose `tipoContrato` holds only spaces
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has an entry with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` naming the contract
- **And** the whitespace-only case gets the same `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
- **And** an ALFA contract with `modeloNegocio: null` gets the same `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it.each(["modeloNegocio", "tipoContrato"])("should reject with the blank classification code when %s is null, empty or whitespace-only"); // T4`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-11: If a B2C school lacks its Venda or its Remessa, then the listing shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Remessa but no Venda, then one with a Venda but no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** the no-Venda case has 1 entry per orphan contract; the no-Remessa case has 1 entry under the Venda's id

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject with the missing sales or shipment code when a school has a Venda and no Remessa"); // T4`
  - `it("should report one error entry per orphan contract when a school has a Remessa and no Venda"); // T4`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-12: If a B2C school has two contracts of one type for the same year and business model, then the listing shall reject the agreement with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
<details>
<summary>Scenario</summary>

- **Given** 2 Vendas for one 2027 B2C CNPJ (for GAMA, two B2C SALES contracts)
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry per Venda with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`; nothing is merged
- **And** variant: a school with 2 Remessas gets 1 entry under the Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
- **And** variant: a school with 2 Bonificados gets 1 entry under the Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject with the duplicate contract code, saying the Venda cannot be matched to its Remessa or Bonificado, when two contracts share type, year and business model"); // T4`
  - `it("should report one error entry per Venda when a school has two Vendas of one year and business model"); // T4`
  - `it("should report one error entry under the Venda id when a school has two Remessas"); // T4`
  - `it("should report one error entry under the Venda id when a school has two Bonificados"); // T4`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-13: If a contract has a missing or malformed `anoCompetencia`, then the listing shall reject the agreement with `AGREEMENT_INVALID_YEAR`
<details>
<summary>Scenario</summary>

- **Given** a contract with a blank `anoCompetencia`
- **When** it is listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has the `AGREEMENT_INVALID_YEAR` entry and no agreement is returned for it
- **And** a malformed value (e.g. "20X7") behaves the same

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`
  - `it("should reject with the invalid year code when anoCompetencia is missing or malformed"); // T4`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-14: While the GAMA hub lists no Remessa for a 2027 B2C CNPJ, the GAMA listing with `contractMerge2=true` shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`, so the GAMA gate cannot pass
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 B2C CNPJ with a Venda and a Bonificado, no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has the `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` entry; once the hub lists the Remessa, GAMA links by CNPJ, year and business model and merges as ALFA and BETA do

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.spec.ts`
  - `it("should resolve the B2C Venda, Remessa and Bonificado by CNPJ, year and business model from the hub list"); // T11`
  - `it("should reject the agreement with the missing sales or shipment code when the hub lists no Remessa"); // T11`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-15: When a standard student SKU is sold in the Venda and bonified in the Bonificado, the merge shall return 1 SKU with separate sold and bonified quantities, the sold price and `isBonification=false`
<details>
<summary>Scenario</summary>

- **Given** standard SKU X with 79 sold in the Venda and 10 bonified in the Bonificado, and in the Remessa with 79 or more
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** SKU X appears once, sold quantity 79, bonified quantity 10, sold price, `isBonification=false`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should keep a Venda's sold line and bonified line of one SKU as two lines"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should return one SKU with separate sold and bonified quantities and the sold price when a standard student SKU is sold in the Venda and bonified in the Bonificado"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-16: When a supplementary SKU is bonified in the Venda, or a standard SKU is bonified in the Bonificado, the merge shall accept it and set `isBonification=true` when all its items are bonified
<details>
<summary>Scenario</summary>

- **Given** SKU B fully bonified in the Venda, and SKU S fully bonified in the Bonificado
- **And** both are in the Remessa with enough quantity
- **And** with the flag on, B is sent as `isSupplementary=true` and S as `false`
- **And** separately, with the flag off, the placement sets those values
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** both SKUs are returned with `isBonification=true`, priced from their source contract, under either flag state

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should accept a supplementary student SKU bonified in the Venda"); // T5`
  - `it("should accept a standard student SKU bonified in the Bonificado"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should set isBonification true on a SKU whose units are all bonified"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-17: When a student SKU appears only in the Remessa, the merge shall leave it out of the agreement without rejecting it
<details>
<summary>Scenario</summary>

- **Given** a student SKU in the Remessa that is in neither the Venda nor the Bonificado
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** the SKU is not in the response and the agreement is not rejected

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`
  - `it("should give a SKU no lines for a contract that does not hold it"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should not add to the agreement a student SKU that exists only in the Remessa, and not reject it"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-18: When the Remessa holds a bonified teacher, coordinator or other SKU, the merge shall include it with its `targetUser`
<details>
<summary>Scenario</summary>

- **Given** a Remessa with a bonified TEACHER kit and a COORDINATOR kit, an otherwise valid agreement
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** both SKUs are returned with `isBonification=true` and their `targetUser`, and grade `bonused[]` counts them per `targetUser`
- **And** each has `quantity` 0, and `bonused` equal to its Remessa quantity

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should include the bonified teacher, coordinator and other SKUs of the Remessa with their targetUser"); // T6`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-19: When a SKU is repeated in one contract with identical match fields, the merge shall sum quantities, sold with sold and bonified with bonified
<details>
<summary>Scenario</summary>

- **Given** a 2027 Venda (B2C or B2B) with SKU Y sold 5, sold 3 and bonified 2 on three lines, other fields equal
- **When** fetched with `contractMerge2=true`
- **Then** Y has sold 8 and bonified 2, never summed into each other

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`
  - `it("should sum repeated identical lines on the same contract, sold with sold and bonified with bonified"); // T4`
  - `it("should never sum lines of one SKU that sit on different contracts"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it.each(validB2CCombinations)("should accept a B2C agreement with FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED %s, the Bonificado %s, a %s student SKU placed where that flag allows, a %s Remessa SKU and repeated lines in the %s"); // T7`
  - `it.each(validB2BCombinations)("should accept a B2B Venda holding a %s SKU, %s, with repeated lines %s"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-20: Where the Remessa student quantity equals or exceeds the Venda quantity, the merge shall leave sold and bonified quantities unchanged
<details>
<summary>Scenario</summary>

- **Given** SKU with Venda 79, Remessa 79, Bonificado 10
- **And** separately: the same SKU with Remessa 85
- **When** fetched with `contractMerge2=true`
- **Then** in both, sold is 79 and bonified is 10; the Remessa quantity alters neither

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should leave sold and bonified quantities unchanged when the Remessa quantity equals or exceeds the Venda quantity"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-21: When a Bonificado line, or a Remessa teacher, coordinator or other line, has `isSellable=true`, the merge shall treat it as bonified
<details>
<summary>Scenario</summary>

- **Given** separately: a standard student SKU in the Bonificado with `isSellable=true`; a TEACHER SKU in the Remessa with `isSellable=true`
- **When** fetched with `contractMerge2=true`
- **Then** the first counts in that SKU's bonified quantity; the second is returned with sold quantity 0 and `bonused` equal to its Remessa quantity; neither rejects the agreement

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
  - `it("should treat a Bonificado line with isSellable true as bonified"); // T6`
  - `it("should treat a Remessa teacher, coordinator or other line with isSellable true as bonified"); // T6`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-22: If a Venda student SKU, sold or bonified, is absent from the Remessa on contract codes, or its Remessa quantity is below its Venda quantity, then the agreement shall be rejected
<details>
<summary>Scenario</summary>

- **Given** a Venda student SKU Z not in the Remessa (compared before kit unpacking)
- **And** separately: a Venda student SKU Y with Venda quantity 79 and Remessa quantity 78
- **When** fetched with `contractMerge2=true`
- **Then** each agreement is rejected and the message names the SKU and the rule, with both quantities for SKU Y

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject a Venda student SKU, sold or bonified, whose kit-level code is absent from the Remessa"); // T5`
  - `it("should reject a Venda student SKU whose Remessa quantity is below its Venda quantity, naming both quantities"); // T5`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-23: If the flag is on and a bonified student SKU is placed outside "supplementary in the Venda, standard in the Bonificado", then the agreement shall be rejected
<details>
<summary>Scenario</summary>

- **Given** the flag is on
- **And** separately: a supplementary SKU bonified in the Bonificado; a standard SKU bonified in the Venda
- **And** separately: a bonified Venda SKU sent without `isSupplementary` is output as `false`, so it counts as standard
- **When** each agreement is fetched with `contractMerge2=true`
- **Then** each is rejected with 1 error entry with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED`, naming the SKU and the placement rule

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
  - `it("should keep the value Protheus sent on every line, whatever the placement"); // T5`
  - `it("should set false on a line sent without isSupplementary"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject with the misplaced code a supplementary student SKU bonified in the Bonificado"); // T5`
  - `it("should reject with the misplaced code a standard student SKU bonified in the Venda"); // T5`
  - `it("should reject with the misplaced code a student SKU bonified in the Venda and sent without isSupplementary"); // T5`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-24: If a B2C Venda or Bonificado holds a teacher, coordinator or other SKU, then the agreement shall be rejected
<details>
<summary>Scenario</summary>

- **Given** separately: a sold TEACHER SKU in the Venda; a bonified COORDINATOR SKU in the Venda; a TEACHER SKU in the Bonificado
- **When** each is fetched with `contractMerge2=true`
- **Then** each agreement is rejected, one error entry naming the SKU and rule

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject a teacher, coordinator or other SKU found in the Venda"); // T5`
  - `it("should reject a teacher, coordinator or other SKU found in the Bonificado"); // T5`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-25: If a SKU's `targetUser` is outside STUDENT, TEACHER, COORDINATOR, OTHER or is blank, then the agreement shall be rejected on the v1 routes, events and orders, in B2C and B2B 2027
<details>
<summary>Scenario</summary>

- **Given** a SKU with `targetUser` "ADMIN" in one B2C and one B2B 2027 agreement, a blank one, and a whitespace-only one
- **When** fetched with `contractMerge2=true` on the listing or a v1 SKU route
- **Then** all four agreements are rejected naming the SKU
- **And** no later rule's rejection code is reported for those agreements, even when a later rule would also fail

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`
  - `it.each(["ADMIN", "blank", "whitespace-only"])("should report a %s targetUser on a B2C and on a B2B line with the invalid targetUser code, naming the contract and the SKU"); // T4`
  - `it("should report a missing field and an invalid targetUser together, each with its own code"); // T4`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should reject with only the invalid targetUser code, running no later check, when a fetched line carries a blank or out-of-range targetUser"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-26: If a SKU repeated in one contract differs in price, discount, targetUser, grade, discipline, volume, usage period, type or digital field, then the agreement shall be rejected, in B2C and B2B 2027
<details>
<summary>Scenario</summary>

- **Given** SKU Y twice in one Venda with different prices
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is rejected naming Y and the conflicting field

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`
  - `it.each(["price", "discount", "targetUser", "grade", "discipline", "volume", "usage period", "type", "digital field"])("should report the lines conflict code naming the SKU and the field when repeated lines on the same contract differ in %s"); // T4`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-27: The SKU endpoints shall expose `isSupplementary` for ALFA, BETA and GAMA exactly as Protheus sent it, on every contract year and with or without `contractMerge2`, and output `false` when Protheus sent none, except on the v2 algorithm's B2C 2027+ path with the flag off
<details>
<summary>Scenario</summary>

- **Given** SKUs with `isSupplementary` true, false and absent in the Protheus payload
- **When** fetched for a 2026 and a 2027 contract, with and without `contractMerge2=true`, and with the flag on
- **Then** each SKU shows the value Protheus sent, with no inference from placement
- **And** the SKU with no value is output as `false`
- **And** a 2026 or B2B contract, or a request served by the v1 algorithm, shows the value Protheus sent whatever the flag state
- **And** the v2 algorithm's B2C 2027+ path with the flag off is covered by the flag-off inference AC below
- **And** an DELTA SKU is unchanged and carries no `isSupplementary`

</details>

**Automated tests**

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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
- **And** a Remessa read answering 404 or empty is not a fetch failure: Protheus is saying the Remessa does not exist, so the rejection of a Venda without a Remessa applies and the entry is `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`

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

### UTAC-46: When a Protheus webhook edits a 2027 ALFA Remessa to add a teacher kit after ALFA enablement, the sync consumer shall publish the Venda's Upserted carrying that SKU plus one ProductChanged ADD
<details>
<summary>Scenario</summary>

- **Given** ALFA is enabled and the school's agreement is valid
- **When** the webhook for the Remessa arrives
- **Then** one `SalesAgreementUpserted` for the Venda's id contains the teacher SKU
- **And** exactly one `SalesAgreementProductChanged` ADD for that SKU

</details>

**Automated tests**

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should publish the Venda Upserted carrying a teacher kit and one ProductChanged ADD when a Remessa webhook adds it"); // T12`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-47: When the GAMA hub sends a B2C agreement or webhook event, in any year, the GAMA hub sync shall consume it instead of discarding it as terminal, publishing a 2027 one only while GAMA runs the v1 algorithm or when a Remessa exists
<details>
<summary>Scenario</summary>

- **Given** an GAMA hub event for a B2C agreement of 2026 and one of 2027
- **When** the sync consumer processes them
- **Then** the 2026 one is published by today's rules, and neither is deleted as terminal; B2B events still publish
- **And** the 2027 one is published only while GAMA runs the v1 algorithm (before GAMA enablement) or when a Remessa exists
- **And** after GAMA enablement, a 2027 GAMA B2C agreement without a Remessa publishes nothing and sends a business error callback, consistent with the missing-Remessa rejection

</details>

**Automated tests**

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should consume a B2C GAMA hub event in any year instead of discarding it as terminal"); // T26`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-48: When a BETA or GAMA Remessa or Bonificado webhook arrives, the sync consumer shall re-resolve to the Venda and publish for it
<details>
<summary>Scenario</summary>

- **Given** BETA (or GAMA) enabled and a webhook for a 2027 B2C Remessa or Bonificado
- **When** the consumer processes it
- **Then** it re-resolves to the Venda and publishes for the Venda's id, as the ALFA webhook does

</details>

**Automated tests**

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should re-resolve a Remessa or Bonificado webhook to the Venda and publish for it"); // T9`
  - `it("should re-resolve a Remessa or Bonificado webhook to the Venda and publish for it"); // T11`
  - `it("should re-resolve a Remessa or Bonificado webhook to the Venda and publish for it"); // T12`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-49: If an agreement that was published OK is later rejected, then the sync consumer shall publish no Upserted and no ProductChanged and raise an error callback, leaving downstream state as last published
<details>
<summary>Scenario</summary>

- **Given** ALFA enabled and a webhook for a Bonificado that now holds a coordinator SKU
- **When** the consumer processes it
- **Then** one error callback, classified `integrator_sales_agreement_rejected`, carries the GET's `errorCode` and `solutionMsg` in its message, no event of either kind is published, and the message is deleted

</details>

**Automated tests**

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should publish no events, send an error callback and delete the message when a published agreement is later rejected"); // T9`
  - `it("should publish no events, send an error callback and delete the message when a published agreement is later rejected"); // T11`
  - `it("should publish no events, send an error callback and delete the message when a published agreement is later rejected"); // T12`
- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should classify the rejection error as integrator_sales_agreement_rejected of type BUSINESS_ISSUE"); // T3`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-50: If a sync consumer hits this initiative's technical error (the related-contract fetch failure), then it shall retry and send the message to the DLQ without an error callback
<details>
<summary>Scenario</summary>

- **Given** a Protheus timeout while fetching the Remessa, after enablement
- **When** the consumer processes the message
- **Then** it is retried, ends in the DLQ, and no error callback is published

</details>

**Automated tests**

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should retry then send to the DLQ with no callback when the related-contract fetch fails"); // T9`
  - `it("should retry then send to the DLQ with no callback when the related-contract fetch fails"); // T11`
  - `it("should retry then send to the DLQ with no callback when the related-contract fetch fails"); // T12`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-51: If an Vela order reads a business-rejected agreement, then the order flow shall publish an error callback, skip the DLQ and keep the payload persisted for a future reprocess
<details>
<summary>Scenario</summary>

- **Given** an Vela ALFA B2C order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ
- **And** the error row keeps the payload; other order errors keep today's routing
- **And** failure case: if publishing the business-error callback fails, the failure is logged and swallowed, and the message is still deleted

</details>

**Automated tests**

- `core/test/modules/sales-agreements/sync-sales-agreements-protheus-alfa-b2c/consumer.spec.ts`
  - `it("should log and swallow a failed callback publish without changing the message outcome"); // T12`
- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should publish an error callback, skip the DLQ and keep the payload persisted when an Vela order reads a rejected agreement"); // T13`
  - `it("should publish an error callback, skip the DLQ and keep the payload persisted when an Vela order reads a rejected agreement"); // T9`
  - `it("should publish an error callback, skip the DLQ and keep the payload persisted when an Vela order reads a rejected agreement"); // T11`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-52: If a rejected agreement is read by an Lojix ALFA order, then the order flow shall follow the same business-error policy
<details>
<summary>Scenario</summary>

- **Given** an Lojix ALFA order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ

</details>

**Automated tests**

- `core/test/modules/error-callbacks and the order-flow specs`
  - `it("should follow the same business-error policy when an Lojix ALFA order reads a rejected agreement"); // T13`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-53: When the fake webhook upsert script runs without the post flag, it shall print the exact webhook requests and post nothing
<details>
<summary>Scenario</summary>

- **Given** a brand, a CNPJ, a `collectionYear` and the Venda's contract number
- **When** the script runs without the post flag
- **Then** it prints the webhook URL and the body for the Venda, and no request is posted to any webhook

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should print the exact webhook requests and post nothing when run without the post flag"); // T17`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-54: When the replay runs with the post flag after an enablement, it shall post one fake webhook upsert per 2027 B2C agreement to the brand's webhook, matching the shadow test report's ADD/UPDATE counts
<details>
<summary>Scenario</summary>

- **Given** ALFA enabled and the shadow test report listing N ADD and M UPDATE changes, one agreement of them rejected
- **When** the replay runs with the post flag
- **Then** the brand's webhook receives one fake webhook upsert per agreement
- **And** the resulting ProductChanged counts equal N and M
- **And** the rejected agreement is posted too and yields one business error callback

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post one fake webhook upsert per 2027 B2C agreement, taking ids from successes and errors, when run with the post flag"); // T18`
- `Stage rehearsal, run by hand against the stage account (not CI), evidence pasted in the enablement PR description`
  - `it("should post one upsert per 2027 B2C agreement and yield ProductChanged counts equal to the shadow report"); // T20`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
- A stage rehearsal of the replay, run by hand with the ALFA enablement branch deployed (step 6 of 7): script unit tests alone cannot prove it, because consumers stay on the v1 algorithm until the ALFA enablement constant flips.

### UTAC-55: When the shadow test runs, it shall produce a per-agreement report with the success or rejection code, the ADD/UPDATE/REMOVE counts against the stored snapshot, and each call's HTTP status and duration
<details>
<summary>Scenario</summary>

- **Given** every CRM Account whose ContractedBrands includes ALFA, BETA or GAMA
- **When** the shadow test reads their 2027 agreements via the GET with `contractMerge2=true&dataQualityErrors=true`, and without `contractMerge2` for the diff base
- **Then** the report lists each agreement with its success or rejection code and the ADD/UPDATE/REMOVE counts
- **And** a 504 with `contractMerge2=true` where the call without it succeeds is flagged as a regression
- **And** a 504 on both calls is listed as a timeout that exists without the merge
- **And** the Backoffice and Meu Acme B2C validate it, and every remaining rejection has a named business owner

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should write a per-agreement report with outcome, ADD, UPDATE, REMOVE counts, HTTP status and duration"); // T19`
  - `it("should list every SKU whose student bonusedQuantity changes between the two reads"); // T19`
  - `it("should list every supplementary SKU found in a Bonificado when FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is on"); // T19`
  - `it("should list the inferred class of each bonified student SKU when FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED is off"); // T19`
  - `it("should list the GAMA CNPJ 11222333000181 duplicate-contract rejection and every 2027 ALFA contract with a blank tipoContrato and null modeloNegocio as known findings"); // T19`
  - `it("should mark the report not clean when a call with contractMerge2 returns 504 and the same call without it succeeds"); // T19`
  - `it("should list a 504 on both calls as a timeout that exists without the merge and not mark the report not clean for it"); // T19`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-56: If a CNPJ from CNPJs by brand has no 2027 B2C agreement, then agreements by CNPJ shall report it and skip it
<details>
<summary>Scenario</summary>

- **Given** CNPJs by brand returns CNPJs for the brand, one of them with no 2027 B2C agreement
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as skipped and the other CNPJs are processed

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should report a CNPJ without a 2027 B2C agreement and skip it"); // T16`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-57: When agreements by CNPJ runs with a given concurrency, it shall never have more GETs in flight than that concurrency
<details>
<summary>Scenario</summary>

- **Given** 50 CNPJs and a concurrency of 2
- **When** agreements by CNPJ runs
- **Then** at most 2 GETs are in flight at any moment, and every CNPJ is read once

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should never have more GETs in flight than the given concurrency"); // T16`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-58: Where a brand's rollback deploy is live, the replay shall post fake webhook upserts that produce REMOVE for the teacher SKUs once the cache TTL has expired
<details>
<summary>Scenario</summary>

- **Given** a brand was enabled, then rolled back by reverting the deploy, TTL expired
- **When** the replay runs for that brand
- **Then** the events published make `ProductChanged` REMOVE the teacher and coordinator SKUs

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post one upsert per agreement after a rollback so the consumer diff emits REMOVE for teacher SKUs"); // T18`
- `Stage rehearsal, run by hand against the stage account (not CI), evidence pasted in the enablement PR description`
  - `it("should make ProductChanged REMOVE the teacher SKUs when the replay runs after a rollback and the cache TTL ended"); // T20`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
- A stage rehearsal of the replay, run by hand with the ALFA enablement branch deployed (step 6 of 7): script unit tests alone cannot prove it, because consumers stay on the v1 algorithm until the ALFA enablement constant flips.

### UTAC-59: When the replay is re-run after a crash midway, the re-run shall be safe because a re-post re-diffs against the snapshot
<details>
<summary>Scenario</summary>

- **Given** a run that crashed after posting some of its fake webhook upserts
- **When** the replay runs again for the same brand
- **Then** already-posted agreements are posted again and the re-diff against the stored snapshot produces no duplicate ProductChanged changes

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should re-run safely after a crash because a re-post re-diffs against the snapshot"); // T18`
- `Stage rehearsal, run by hand against the stage account (not CI), evidence pasted in the enablement PR description`
  - `it("should yield no duplicate ProductChanged changes when the replay is re-run after a crash"); // T20`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.
- A stage rehearsal of the replay, run by hand with the ALFA enablement branch deployed (step 6 of 7): script unit tests alone cannot prove it, because consumers stay on the v1 algorithm until the ALFA enablement constant flips.

### UTAC-60: Where the cache TTL has not ended after an enablement or rollback, the replay run shall be an operator-owned step that the replay does not check
<details>
<summary>Scenario</summary>

- **Given** an enablement or rollback deploy whose cache TTL has not ended
- **When** the operator runs the replay
- **Then** the replay does not check the TTL, and the runbook tells the operator to wait the TTL first

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post without checking the cache TTL"); // T18`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-61: If the GET for one CNPJ times out or returns 5xx, then agreements by CNPJ shall report it, continue with the rest and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** a list of CNPJs, and the GET for one CNPJ times out (or returns 5xx)
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as failed, the remaining CNPJs are processed, and the exit code is non-zero

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should report a CNPJ whose GET times out or returns 5xx, continue with the rest and exit non-zero"); // T16`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-62: If CNPJs by brand finds no Account for the brand with the post flag set, then the replay shall post nothing and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** the post flag and a brand that no CRM Account's ContractedBrands includes
- **When** the replay runs
- **Then** CNPJs by brand finds no Account, no webhook request is posted and the exit code is non-zero

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post nothing and exit non-zero when CNPJs by brand finds no Account and the post flag is set"); // T15`
  - `it("should post nothing and exit non-zero when CNPJs by brand finds no Account and the post flag is set"); // T18`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-63: If CNPJs by brand fails or times out on the CRM query, then the replay shall post nothing, report the error and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** the post flag and a brand
- **When** the CRM query of CNPJs by brand fails or times out
- **Then** no webhook request is posted, the error is reported, and the exit code is non-zero

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should post nothing, report the error and exit non-zero when the CRM query fails or times out"); // T15`
  - `it("should post nothing, report the error and exit non-zero when the CRM query fails or times out"); // T18`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-64: The contract tests shall cover the OpenAPI `isBonification` wording, the `bonused` wording for GAMA and the new error shapes
<details>
<summary>Scenario</summary>

- **Given** the OpenAPI spec with the "true only if 100% bonified" wording, the `bonused` wording for GAMA and the new `errorCode`s and 422 shapes
- **When** the contract tests run in `docs/`
- **Then** they cover the wordings and the new error shapes and pass

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should describe isBonification as true only when 100 percent bonified and bonused as counting every targetUser for GAMA"); // T1`
  - `it("should reject a SKU response that omits bonused on a grade"); // T1`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-65: When the v2 algorithm serves a listing or v1 SKU route request, the endpoint shall log one info line after extending the log context with `transactionId`, `cnpj` and `agreementId`
<details>
<summary>Scenario</summary>

- **Given** a listing or v1 SKU route request the v2 algorithm serves
- **When** it is served
- **Then** the log context holds `transactionId`, `cnpj` and `agreementId`, and exactly one info line is logged for the request

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should log one info line after extending the log context with transactionId, cnpj and agreementId"); // T7`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-66: While the flag is off, the v2 algorithm's B2C 2027+ merge shall infer `isSupplementary` from where the student SKU is bonused, output that value and skip the misplaced-SKU validation
<details>
<summary>Scenario</summary>

- **Given** the flag is off (the default), and a 2027 B2C agreement with student SKUs, all in the Remessa with enough quantity
- **And** SKU A bonused only in the Venda, sent with `isSupplementary=false`
- **And** SKU B bonused only in the Bonificado, sent with `isSupplementary=true`
- **And** SKU C bonused in neither, sent with `isSupplementary=true`
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** A is output with `isSupplementary=true`, B with `isSupplementary=false` and C with `isSupplementary=true`
- **And** the agreement is not rejected for placement
- **And** a 2026 agreement and a B2B Venda keep the value Protheus sent, whatever the flag state

</details>

**Automated tests**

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-67: While the flag is off, if a student SKU is bonused in both the Venda and the Bonificado, then the agreement shall be rejected with `AGREEMENT_SKU_LINES_CONFLICT`
<details>
<summary>Scenario</summary>

- **Given** the flag is off and a 2027 B2C agreement with a student SKU bonused in both the Venda and the Bonificado
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry under the Venda's id with `AGREEMENT_SKU_LINES_CONFLICT`, naming the SKU and both contracts
- **And** with the flag on, the same agreement is rejected with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` instead

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`
  - `it("should mark the Venda bonified line supplementary and the Bonificado line standard when a student SKU is bonified in both"); // T5`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
  - `it("should reject with the misplaced code, not the lines conflict code, a student SKU bonified in both the Venda and the Bonificado"); // T5`
  - `it("should reject with the lines conflict code a student SKU bonified in both the Venda and the Bonificado, naming both contracts"); // T5`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-68: Where BKO calls the sales-agreement GETs with its own API key, the API Gateway shall authorize the request, and the existing serverless caller key shall keep working unchanged
<details>
<summary>Scenario</summary>

- **Given** a dedicated BKO API key, created by terraform, with its value handed to the BKO team
- **When** BKO calls the 3 sales-agreement GETs (the agreements listing, the SKUs of an agreement and one SKU) with that key
- **Then** the request is authorized
- **And** a request from the existing serverless caller with its current key is still authorized, with no change on its side

</details>

**Automated tests**

- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should create the backoffice key, accept it on a sales-agreement GET and reject a call with no key, while the serverless caller key still works"); // T14`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-69: If BKO's API key exceeds its usage-plan rate or burst limit, then the API Gateway shall answer 429 for BKO only
<details>
<summary>Scenario</summary>

- **Given** the BKO key has a usage plan with the configured rate and burst limits
- **When** BKO calls the sales-agreement GETs above those limits
- **Then** the API Gateway answers 429 to BKO
- **And** other callers, on their own keys, are unaffected

</details>

**Automated tests**

- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should answer 429 on the excess of a burst above 10 concurrent requests with the BKO key and no 429 with another key"); // T27`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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

### UTAC-79: A v2 SKU request with `contractMerge2=true` and one without it shall never share a cache entry
<details>
<summary>Scenario</summary>

- **Given** both v2 GETs cached, with `contractMerge2` among their cache-key parameters
- **When** the same agreement's v2 listing is called with `contractMerge2=true` and without it
- **Then** each request is cached under its own entry and neither serves the other's response

</details>

**Automated tests**

- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts and the TestDefinitions under definitions/sales-agreements/`
  - `it("should list contractMerge2 in the cacheKeyParameters of both v2 SKU GET routes"); // T29`
- `QA verification, run by hand against the QA account (not CI), evidence pasted in the PR description`
  - `it("should not share a v2 SKU route cache entry between a request with contractMerge2=true and one without it"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-80: If a v2 SKU route is called for a non-Protheus ERP, then it shall answer exactly as today, with and without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** an agreement of an ERP other than Protheus
- **When** the v2 listing and the v2 detail are called with `contractMerge2=true`, and again without it
- **Then** core raises `SalesAgreementSkusV2NotImplementedError` (501) on every call, exactly as today

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should answer 501 as today on both v2 routes for a non-Protheus ERP, with and without contractMerge2"); // T29`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
  - `it("should throw SalesAgreementSkusV2NotImplementedError (501) for a non-Protheus ERP, with and without the opt-in"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-81: When the shadow test runs, its report shall list each agreement's v2 offers diff between the v2 listing with and without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** the v2 routes deployed in Stage for ALFA, BETA and GAMA
- **When** the shadow test runs over the 2027 agreements
- **Then** the report shows, per agreement, the offers added, removed and changed by `contractMerge2=true` on the v2 listing

</details>

**Automated tests**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts`
  - `it("should list the offers diff of the v2 /skus listing with and without contractMerge2 for each agreement"); // T19`

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-82: When a Bonificado bonifies a SKU, the v2 listing with `contractMerge2=true` shall give that SKU's offer the Venda's legacy id
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C agreement with Venda V, a Remessa and Bonificado B, where B bonifies standard student SKU S in grade G
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offer of S has offerId `V:G:STUDENT:<S's product legacyId>`, never one carrying B's id

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should set salesContractLegacyId to the Venda's id on every offer built from the merged agreement, never one carrying the Bonificado's id for a SKU bonified only in the Bonificado"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-83: When the v2 listing is called with `contractMerge2=true`, it shall explode every kit into offers whatever the brand's unpacking flags
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement with kit K, and the brand's unpacking flag off
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** K's children are returned as offers

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
  - `it("should ask Protheus for nested kit child details, whatever the unpacking and KIT_CHILD_DETAILS flags, when the query forces them"); // T29`
- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it("should explode every kit into offers even with the brand's unpacking and KIT_CHILD_DETAILS flags off"); // T29`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should set the ContractQuery field that forces nested kit child details when it loads the merged offer sources"); // T29`

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`, `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-84: When a standalone SKU is sold in the Venda with one grade and bonified in the Bonificado with another, the v1 SKU routes shall still reject the agreement
<details>
<summary>Scenario</summary>

- **Given** standalone standard student SKU S, sold in the Venda with grade X and bonified in the Bonificado with grade Y
- **And** the flag off, and S in the Remessa at or above its Venda quantity
- **When** the v1 `/skus` is called with `contractMerge2=true`
- **Then** it answers 422 with `AGREEMENT_SKU_LINES_CONFLICT`

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
  - `it("should still reject with the lines conflict code, on /skus, a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another"); // T31`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
  - `it("should still reject the whole agreement on a SKU-level violation for the v1 routes"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-85: If one SKU of the merged agreement breaks a SKU-level rule, then the v2 detail of that SKU shall answer 400
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where Venda student SKU Z is absent from the Remessa
- **When** the v2 detail of Z is called with `contractMerge2=true`
- **Then** it answers 400

</details>

**Automated tests**

- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
  - `it.each(SKU_LEVEL_CODES)("should answer 400 on the detail of a SKU rejected with %s, and 200 on the detail of another SKU W that breaks no rule"); // T31`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
  - `it("should pass the merged skuViolations through to data.errors on the listing and to a 400 on the detail"); // T31`

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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

---
## PR Breakdown


Mode: merge

[Pull request dependency overview and phase diagrams](contract-merge-dependency-diagrams.md#pull-request-dependencies)

Every PR targets `main`; one stacks on its predecessor's branch only while that predecessor is in review.

### PR-1. [Done] BKO API key

**Tasks**: [Task 14]

**Depends on**: none

**Covers**: UTAC-68

**Branch**: `feat/proj-791-2027-merge/pr1`

**Linear**: `https://linear.example/acme/issue/PROJ-840`

**Milestone**: Desenvolvimento

It ships first so BKO can start integrating and testing on QA with its own key while the code PRs are in review, because today BKO calls with the shared `uat_test` key and no terraform client exists for it.

[Task 14]: #14-done-bko-api-key-plumbing

### PR-2. [Done] OpenAPI contract

**Tasks**: [Task 1]

**Depends on**: PR-1

**Covers**: UTAC-4, UTAC-28, UTAC-32, UTAC-43, UTAC-64

**Branch**: `feat/proj-791-2027-merge/pr2`

**Linear**: `https://linear.example/acme/issue/PROJ-841`

**Milestone**: Desenvolvimento

[Task 1]: #1-done-openapi-contract-and-contract-tests-contractmerge2-param-cache-key-422-on-skus-wording

### PR-3. [Done] v1 algorithm rename refactor

**Tasks**: [Task 2]

**Depends on**: PR-2

**Covers**: UTAC-1

**Branch**: `feat/proj-791-2027-merge/pr3`

**Linear**: `https://linear.example/acme/issue/PROJ-842`

**Milestone**: Desenvolvimento

[Task 2]: #2-done-rename-todays-use-cases-to-the-v1-algorithm-structure-only

### PR-4. [Done] Pure pipeline core

**Tasks**: [Task 3], [Task 4], [Task 5], [Task 6]

**Depends on**: PR-3

**Covers**: UTAC-6, UTAC-7, UTAC-8, UTAC-9, UTAC-10, UTAC-11, UTAC-12, UTAC-13, UTAC-15, UTAC-16, UTAC-17, UTAC-18, UTAC-19, UTAC-20, UTAC-21, UTAC-22, UTAC-23, UTAC-24, UTAC-25, UTAC-26, UTAC-27, UTAC-32, UTAC-33, UTAC-34, UTAC-35, UTAC-36, UTAC-37, UTAC-38, UTAC-39, UTAC-49, UTAC-66, UTAC-67, UTAC-71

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

**Covers**: UTAC-6, UTAC-7, UTAC-9, UTAC-16, UTAC-18, UTAC-19, UTAC-25, UTAC-27, UTAC-36, UTAC-37, UTAC-38, UTAC-39, UTAC-40, UTAC-42, UTAC-44, UTAC-45, UTAC-65, UTAC-66, UTAC-71

**Branch**: `feat/proj-791-2027-merge/pr5`

**Linear**: `https://linear.example/acme/issue/PROJ-844`

**Milestone**: Desenvolvimento

[Task 7]: #7-done-base-use-case-and-the-alfa-child-listing-sku-list-sku-detail

### PR-6. [Done] Controller wiring for ALFA

**Tasks**: [Task 8]

**Depends on**: PR-5

**Covers**: UTAC-1, UTAC-4, UTAC-5, UTAC-6, UTAC-41, UTAC-42, UTAC-43

**Branch**: `feat/proj-791-2027-merge/pr6`

**Linear**: `https://linear.example/acme/issue/PROJ-845`

**Milestone**: Desenvolvimento

[Task 8]: #8-done-controller-fork-sku-query-params-and-cache-guard-alfa

### PR-7. [Done] ALFA order flows

**Tasks**: [Task 13]

**Depends on**: PR-6

**Covers**: UTAC-1, UTAC-51, UTAC-52

**Branch**: `feat/proj-791-2027-merge/pr7`

**Linear**: `https://linear.example/acme/issue/PROJ-849`

**Milestone**: Desenvolvimento

[Task 13]: #13-done-alfa-order-flows-translate-a-rejection

### PR-8. [Done] BETA child and fork

**Tasks**: [Task 9]

**Depends on**: PR-7

**Covers**: UTAC-1, UTAC-6, UTAC-27, UTAC-36, UTAC-41, UTAC-48, UTAC-49, UTAC-50, UTAC-51, UTAC-71

**Branch**: `feat/proj-791-2027-merge/pr8`

**Linear**: `https://linear.example/acme/issue/PROJ-846`

**Milestone**: Desenvolvimento

[Task 9]: #9-done-beta-child-fork-and-hub-consumer

### PR-9. [Done] GAMA child and fork

**Tasks**: [Task 10], [Task 11]

**Depends on**: PR-8

**Covers**: UTAC-1, UTAC-6, UTAC-14, UTAC-27, UTAC-36, UTAC-41, UTAC-48, UTAC-49, UTAC-50, UTAC-51, UTAC-71

**Branch**: `feat/proj-791-2027-merge/pr9`

**Linear**: `https://linear.example/acme/issue/PROJ-847`

**Milestone**: Desenvolvimento

[Task 10]: #10-done-confirm-the-gama-hub-sends-sold-only-quantity
[Task 11]: #11-done-gama-child-hub-listing-resolver-and-fork

### PR-10. [Done] ALFA consumer fork

**Tasks**: [Task 12]

**Depends on**: PR-9

**Covers**: UTAC-1, UTAC-46, UTAC-48, UTAC-49, UTAC-50, UTAC-51

**Branch**: `feat/proj-791-2027-merge/pr10`

**Linear**: `https://linear.example/acme/issue/PROJ-848`

**Milestone**: Desenvolvimento

[Task 12]: #12-done-alfa-consumer-fork-and-alfa-b2c-callbacks

### PR-11. Script CNPJs by brand

**Tasks**: [Task 15]

**Depends on**: none

**Covers**: UTAC-62, UTAC-63

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-850`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 15]: #15-script-cnpjs-by-brand

### PR-12. Script agreements by CNPJ

**Tasks**: [Task 16]

**Depends on**: PR-6

**Covers**: UTAC-56, UTAC-57, UTAC-61

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-851`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 16]: #16-script-agreements-by-cnpj

### PR-13. Script fake webhook upsert

**Tasks**: [Task 17]

**Depends on**: PR-12

**Covers**: UTAC-53

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-852`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 17]: #17-script-fake-webhook-upsert

### PR-14. Script replay

**Tasks**: [Task 18]

**Depends on**: PR-11, PR-12, PR-13

**Covers**: UTAC-54, UTAC-58, UTAC-59, UTAC-60, UTAC-62, UTAC-63

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-853`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 18]: #18-script-replay

### PR-15. Script shadow test

**Tasks**: [Task 19]

**Depends on**: PR-6, PR-11, PR-12, PR-26

**Covers**: UTAC-55, UTAC-81

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-854`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

Besides the existing v1 comparison without unpacking, the shadow test also compares each agreement's `/v2/.../skus` output with and without `contractMerge2` (offers diff), so it needs PR-26, which gives the v2 listing its final SKU-level errors.

[Task 19]: #19-script-shadow-test

### PR-16. Enable ALFA

**Tasks**: [Task 20]

**Depends on**: PR-6, PR-7, PR-10, PR-14, PR-15, PR-26

**Covers**: UTAC-2, UTAC-3, UTAC-54, UTAC-58, UTAC-59, UTAC-73

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-855`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 20]: #20-enable-alfa

### PR-17. Enable BETA

**Tasks**: [Task 21]

**Depends on**: PR-8, PR-16

**Covers**: UTAC-2, UTAC-73

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-856`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

[Task 21]: #21-enable-beta

### PR-18. Enable GAMA

**Tasks**: [Task 22]

**Depends on**: PR-9, PR-17

**Covers**: UTAC-2, UTAC-73

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-857`

**Milestone**: Habilitação por marca (ALFA, BETA, GAMA)

Only GAMA B2B agreements replay at enablement, because the GAMA hub sync throws the terminal unsupported-business-model error for B2C until PR-22 lands. The GAMA B2C replay waits for PR-22, and this PR does not depend on it.

[Task 22]: #22-enable-gama

### PR-19. isSupplementary on every year

**Tasks**: [Task 23]

**Depends on**: PR-9, PR-18

**Covers**: UTAC-27, UTAC-28

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-858`

**Milestone**: Mudanças sem opt-in e GAMA B2C

[Task 23]: #23-issupplementary-on-every-year-v1-and-v2-algorithms

### PR-20. Remove returnable, document quantity

**Tasks**: [Task 24]

**Depends on**: PR-9, PR-18

**Covers**: UTAC-29, UTAC-30

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-859`

**Milestone**: Mudanças sem opt-in e GAMA B2C

[Task 24]: #24-remove-returnable-and-document-quantity

### PR-21. GAMA isBonification

**Tasks**: [Task 25]

**Depends on**: PR-9, PR-18

**Covers**: UTAC-31

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-860`

**Milestone**: Mudanças sem opt-in e GAMA B2C

[Task 25]: #25-gama-isbonification-for-every-year

### PR-22. GAMA hub B2C consumption

**Tasks**: [Task 26]

**Depends on**: PR-9

**Covers**: UTAC-47

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-861`

**Milestone**: Mudanças sem opt-in e GAMA B2C

Once it lands, the GAMA B2C replay runs with the Task 18 replay script.

[Task 26]: #26-gama-hub-b2c-consumption

### PR-23. BKO usage plan throttle

**Tasks**: [Task 27]

**Depends on**: PR-1, PR-16

**Covers**: UTAC-69

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-862`

**Milestone**: Limite do BKO e retirada do contractMerge2

[Task 27]: #27-bko-usage-plan-throttle

### PR-24. Retire contractMerge2

**Tasks**: [Task 28]

**Depends on**: PR-18

**Covers**: UTAC-70

**Branch**:

**Linear**: `https://linear.example/acme/issue/PROJ-863`

**Milestone**: Limite do BKO e retirada do contractMerge2

[Task 28]: #28-retire-contractmerge2

### PR-25. contractMerge2 on v2 SKU routes, every merge violation answers 422

**Tasks**: [Task 29]

**Depends on**: PR-5, PR-6, PR-8, PR-9

**Covers**: UTAC-72, UTAC-73, UTAC-74, UTAC-75, UTAC-77, UTAC-79, UTAC-80, UTAC-82, UTAC-83, UTAC-87, UTAC-89, UTAC-90, UTAC-91, UTAC-92, UTAC-96, UTAC-97, UTAC-98, UTAC-102, UTAC-103, UTAC-104, UTAC-105

**Branch**: `feat/proj-791-2027-merge/pr11`

**Linear**: one new ticket shared with PR-26, not created yet

**Milestone**: Desenvolvimento

**Gates**: QA and Stage curl evidence on both v2 SKU routes, with and without `contractMerge2`, pasted in the PR description.

Also called PR-25a: the first half of the old PR-25, which was split in two. Until PR-26 lands, any merge violation, agreement-level or SKU-level, answers 422 on both v2 routes, and a grade clash still rejects.

Operational note: it branches off PR-10's branch, `feat/proj-791-2027-merge/pr10`, only because that branch holds every earlier PR today.

[Task 29]: #29-contractmerge2-on-the-v2-sku-routes-offers-every-merge-violation-answers-422

### PR-26. SKU-level errors and the grade clash on v2 SKU routes

**Tasks**: [Task 31]

**Depends on**: PR-25

**Covers**: UTAC-76, UTAC-78, UTAC-84, UTAC-85, UTAC-86, UTAC-88, UTAC-93, UTAC-94, UTAC-95, UTAC-99, UTAC-100, UTAC-101, UTAC-106, UTAC-107, UTAC-108, UTAC-109

**Branch**: `feat/proj-791-2027-merge/pr12`

**Linear**: one new ticket shared with PR-25, not created yet

**Milestone**: Desenvolvimento

**Gates**: QA and Stage curl evidence on both v2 SKU routes with `contractMerge2`, pasted in the PR description.

Also called PR-25b: the second half of the old PR-25, which was split in two. It stacks on PR-25's branch, `feat/proj-791-2027-merge/pr11`.

It must merge before PR-16, because Backoffice migrates to the v2 routes first and already sends `contractMerge2=true`.

[Task 31]: #31-sku-level-errors-and-the-grade-clash-on-the-v2-sku-routes

---
## Open Questions

None.

---
# Appendix

## Task Breakdown

[Task dependency overview and phase diagrams](contract-merge-dependency-diagrams.md#task-dependencies)

### 1. [Done] OpenAPI contract and contract tests (contractMerge2 param; cache key; 422 on /skus; wording)

**Depends on**:
- none

**Brief Description**: Edit the OpenAPI YAML first. Declare `contractMerge2` as an optional string on the three v1 GETs and in each `cacheKeyParameters`, add the 422 on `/skus` (spec and API Gateway mapping), list the new error codes, set `estimatedStudentCount` minimum 0, and reword `isBonification` and `bonused`.

Declare `isSupplementary` as an optional boolean in the shared SKU schema (additive), described as sent by ALFA, BETA and GAMA and omitted by DELTA.

The new error codes include `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, for a 2027+ contract fetched without a mandatory field. The `bonused` wording says a v2 algorithm agreement lists STUDENT, TEACHER, COORDINATOR and OTHER on every grade, at 0 when none is bonified.

Add TestDefinition branches and make `yarn bundle:json-docs && yarn test` pass in `docs/` before any core code.

**Testable Acceptance criteria**:
- Covers UTAC-4, UTAC-28, UTAC-32, UTAC-43 and UTAC-64 through the 9 tests tagged T1.
- UTAC-4: `contractMerge2` is in `cacheKeyParameters` of the three v1 GET routes.
- UTAC-32: `estimatedStudentCount` minimum 0 in both branches.
- UTAC-43: `/skus` declares the 422 in the OpenAPI and the API Gateway response mapping.
- UTAC-64: wording for `isBonification` and GAMA `bonused`, plus the new error shapes.
- UTAC-28: `isSupplementary` is declared as an optional boolean in the shared SKU schema (additive), described as sent by ALFA, BETA and GAMA and omitted by DELTA.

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
- Covers UTAC-49 through the 1 test tagged T3.
- UTAC-49: the error is non-retryable and the classifier maps it to `BUSINESS_ISSUE`.
- UTAC-66: `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` exists, off in all three `.params` files and in `core/.env.local.example`.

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
- Covers UTAC-6, UTAC-7, UTAC-8, UTAC-9, UTAC-10, UTAC-11, UTAC-12, UTAC-13, UTAC-19, UTAC-25, UTAC-26, UTAC-37 and UTAC-71 through the 24 tests tagged T4.
- UTAC-71: a missing mandatory field is reported with its own code, naming the contract and the field.
- UTAC-25: a blank or out-of-range `targetUser` is reported in the same first stop, with its own code.
- UTAC-19, UTAC-26: repeated identical lines on one contract are summed, and a divergent match field is a lines conflict.
- UTAC-6, UTAC-7, UTAC-8, UTAC-9, UTAC-10, UTAC-11, UTAC-12, UTAC-13, UTAC-37: each contract-set rule returns its own error code, and none returns a partial set.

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
- Covers UTAC-6, UTAC-7, UTAC-15, UTAC-16, UTAC-17, UTAC-22, UTAC-23, UTAC-24, UTAC-66 and UTAC-67 through the 23 tests tagged T5.
- UTAC-6, UTAC-7, UTAC-15, UTAC-17: the SKU index keeps each line's source contract, with or without a Bonificado.
- UTAC-23, UTAC-66, UTAC-67: the B2C 2027+ `isSupplementary` class, with the feature flag on and off.
- UTAC-16, UTAC-22, UTAC-23, UTAC-24, UTAC-66, UTAC-67: the SKU-line checks, with the feature flag on and off.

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
- Covers UTAC-6, UTAC-7, UTAC-15, UTAC-16, UTAC-17, UTAC-18, UTAC-20, UTAC-21, UTAC-27, UTAC-32, UTAC-33, UTAC-34, UTAC-35, UTAC-36, UTAC-37, UTAC-38 and UTAC-39 through the 20 tests tagged T6.
- UTAC-6, UTAC-7, UTAC-15, UTAC-16, UTAC-17, UTAC-18, UTAC-20, UTAC-21: the B2C merge output.
- UTAC-27, UTAC-37, UTAC-38, UTAC-39: the B2B translation output, its `isSupplementary` and its warning.
- UTAC-32, UTAC-33, UTAC-34, UTAC-35, UTAC-36: grades from kit-level and standalone SKUs, with four `bonused` entries.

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
- Covers UTAC-6, UTAC-7, UTAC-9, UTAC-16, UTAC-18, UTAC-19, UTAC-25, UTAC-27, UTAC-36, UTAC-37, UTAC-38, UTAC-39, UTAC-40, UTAC-42, UTAC-44, UTAC-45, UTAC-65, UTAC-66 and UTAC-71 through the 34 tests tagged T7.
- UTAC-6, UTAC-7, UTAC-16, UTAC-18, UTAC-19, UTAC-37, UTAC-39, UTAC-66: the happy grids over every valid B2C and B2B combination.
- UTAC-9, UTAC-25, UTAC-40, UTAC-42, UTAC-44, UTAC-45, UTAC-71: rejection wording, the mandatory-field and `targetUser` short-circuit and related-contract fetch failures.
- UTAC-27, UTAC-36, UTAC-38, UTAC-65: the ALFA mapping, grades before unpacking, the B2B warning log and the info log.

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

### 8. [Done] Controller fork, SKU query params and cache guard (ALFA)

**Depends on**:
- Task 1
- Task 7

**Brief Description**: Read `contractMerge2` raw in the controller, fork the v1 or v2 algorithm by brand and an enablement constant (all false), add the `@Query` params the SKU GETs lack, and extend the cache guard test to cover query parameters.

The guard test asserts `contractMerge2` is in `cacheKeyParameters` for every sales-agreement GET listed in `terraform/api-gw/cached-api-methods.json`. Verify cache and 422 behavior on QA and paste the evidence in the PR.

**Testable Acceptance criteria**:
- Covers UTAC-1, UTAC-4, UTAC-5, UTAC-6, UTAC-41, UTAC-42 and UTAC-43 through the 12 tests tagged T8.
- UTAC-1, UTAC-4, UTAC-5, UTAC-6, UTAC-41, UTAC-42, UTAC-43: the e2e forks correctly, and QA shows separate cache entries and a 422.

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
- Covers UTAC-1, UTAC-6, UTAC-27, UTAC-36, UTAC-41, UTAC-48, UTAC-49, UTAC-50, UTAC-51 and UTAC-71 through the 11 tests tagged T9.
- UTAC-1, UTAC-6, UTAC-27, UTAC-40, UTAC-41, UTAC-42, UTAC-44, UTAC-45, UTAC-48, UTAC-49, UTAC-50, UTAC-51, UTAC-65, UTAC-66, UTAC-71 for BETA, including the Vela BETA B2C order fork and its rejection translation.

**Verification**: `yarn workspace integrator-core test -- protheus-beta-merged-agreement sync-hub-beta-sales-agreement create-vela-order-beta-b2c`.

First confirm the BETA Protheus supplementary field on a real payload. Extend the lib type when it is missing, then run `yarn build:lib` before core tests. A field absent from the source reaches the pipeline as not sent, which `classifySupplementary` already treats as `false` per UTAC-23.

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

### 10. [Done] Confirm the GAMA hub sends sold-only quantity

**Depends on**:
- none

**Brief Description**: On one real GAMA SKU with sold and bonified units, read the hub payload and record whether `quantity` is sold-only, closing the LLD risk before the GAMA child relies on it. The finding lands in the description of the GAMA child PR, so this task makes no commit.

**Testable Acceptance criteria**:
- UTAC-29: the PR description states, with the payload excerpt, whether the hub `quantity` excludes bonified units.

**Verification**: the recorded read-only hub response on a real GAMA SKU with sold and bonified units.

**Files (logical order)**:
- none (read-only check; result goes in the PR description)

**Commits (sketch, minimum)**: none; the finding is recorded in the GAMA child PR description

### 11. [Done] GAMA child, hub listing resolver and fork

**Depends on**:
- Task 6
- Task 8
- Task 10
- Task 13

**Brief Description**: Add `ProtheusGamaMergedAgreementUseCase`, the GAMA child of the base, which resolves B2C contracts by CNPJ, year and model from the hub list, with new GAMA agreement fixtures. Register it in `sales-agreements.module.ts`, then fork the controller and the GAMA hub consumer for B2B only; B2C consumption lands in Task 26.

The GAMA child maps the GAMA hub supplementary field into `ContractInput`. Its SKU paths unpack under `FEAT_FLAG_SALES_AGREEMENT_PRODUCT_UNPACKING_GAMA_ENABLED` or `forceProductUnpacking`, as the v1 algorithm does.

Also fork the Vela GAMA B2C order flow (`create-vela-order-gama-b2c-use-case`) to the v2 algorithm by the same enablement constant and translate a rejection with the non-retryable order error Task 13 adds, with its order tests.

**Testable Acceptance criteria**:
- Covers UTAC-1, UTAC-6, UTAC-14, UTAC-27, UTAC-36, UTAC-41, UTAC-48, UTAC-49, UTAC-50, UTAC-51 and UTAC-71 through the 13 tests tagged T11.
- UTAC-1, UTAC-6, UTAC-14, UTAC-27, UTAC-40, UTAC-41, UTAC-42, UTAC-44, UTAC-45, UTAC-48, UTAC-49, UTAC-50, UTAC-51, UTAC-65, UTAC-66, UTAC-71 for GAMA, including the Vela GAMA B2C order fork and its rejection translation.

**Verification**: `yarn workspace integrator-core test -- protheus-gama-merged-agreement sync-hub-gama-sales-agreement create-vela-order-gama-b2c`.

First confirm the GAMA hub supplementary field on a real payload. Extend the lib type when it is missing, then run `yarn build:lib` before core tests. A field absent from the source reaches the pipeline as not sent, which `classifySupplementary` already treats as `false` per UTAC-23.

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
- Covers UTAC-1, UTAC-46, UTAC-48, UTAC-49, UTAC-50 and UTAC-51 through the 6 tests tagged T12.
- UTAC-1, UTAC-46, UTAC-48, UTAC-49, UTAC-50, UTAC-51.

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
- Covers UTAC-1, UTAC-51 and UTAC-52 through the 3 tests tagged T13.
- UTAC-1: the ALFA order flows read the same enablement constant as the GET fork.
- UTAC-51: the Vela ALFA order flow publishes the callback, skips the DLQ and keeps the payload.
- UTAC-52: the Lojix ALFA order flow follows the same policy.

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

### 14. [Done] BKO API key plumbing

**Depends on**:
- none

**Brief Description**: Add BKO's own API key through terraform's existing `api_clients` list.

Add a `backoffice` entry to the `api_clients` list in `terraform/api-gw.tf` (existing names are descriptive, such as `app_vela_b2c` and `pic_acme`), which makes `aws_api_gateway_api_key.default`, a usage plan and `aws_api_gateway_usage_plan_key.default` in `terraform/api-gw/main.tf` create the key `integrator_api_backoffice_api_key`. Its usage plan gets no throttle or quota yet, like every existing usage plan; Task 27 adds the limit.

The key gets no `api_keys_to_save` entry in `terraform/secrets-manager.tf`: only the serverless caller reads its key from Secrets Manager, and every other external client gets its key value from API Gateway (e.g. `aws apigateway get-api-key --include-value`). So there is no secret, no `.secrets` placeholder and no "Manual deploy prerequisite" PR note.

After merge, the key value goes to the BKO team, which switches from `uat_test` to the new key in its own repository (outside this plan).

**Testable Acceptance criteria**:
- Covers UTAC-68 through the 1 test tagged T14.
- UTAC-68: BKO calls the sales-agreement GETs with its own key `integrator_api_backoffice_api_key`; terraform creates it and BKO gets its value, with no Secrets Manager entry or manual deploy prerequisite.

**Verification**: `terraform plan` shows only the new key, its usage plan and its usage-plan association. The repo requires empirical QA verification for infra behavior changes, so after apply on QA run the commands below and paste each command and its output in the PR description.
- `aws apigateway get-api-keys --name-query integrator_api_backoffice_api_key --include-values` returns the key.
- `curl` of a sales-agreement GET on `https://integrator.qa.acme.example` with the new key returns 200, and with no key returns 403.
- The same GET with the serverless caller key still returns 200.

**Files (logical order)**:
- `terraform/api-gw.tf` (the `backoffice` entry in the `api_clients` list)

**Commits (sketch, minimum)**: `integrator` - `feat(terraform): add a dedicated BKO API key`

### 15. Script: CNPJs by brand

**Depends on**:
- none

**Brief Description**: Add a TypeScript script under `scripts/sales-agreement-contract-merge/` built on the batch script's `SFClient`, listing the CNPJs of every Account whose ContractedBrands has the brand. It exits non-zero on an empty result or a CRM failure.

**Testable Acceptance criteria**:
- Covers UTAC-62 and UTAC-63 through the 2 tests tagged T15.
- UTAC-62, UTAC-63: an empty result or a CRM failure exits non-zero.

**Verification**: `yarn test` inside `scripts/sales-agreement-contract-merge/`, whose own jest setup this task adds (the batch script folder it copies has the same layout).

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/package.json`
- `scripts/sales-agreement-contract-merge/cnpjs-by-brand.ts`
- `scripts/sales-agreement-contract-merge/cnpjs-by-brand.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): list CNPJs by brand from the CRM`

### 16. Script: agreements by CNPJ

**Depends on**:
- Task 8

**Brief Description**: Read each school's agreements through the Integrator GET with concurrency and rate parameters. A CNPJ with no 2027 B2C agreement is skipped and reported; a timeout or 5xx is reported, the rest continue, and the exit code is non-zero.

**Testable Acceptance criteria**:
- Covers UTAC-56, UTAC-57 and UTAC-61 through the 3 tests tagged T16.
- UTAC-56, UTAC-57, UTAC-61.

**Verification**: script unit tests with a fake client counting in-flight GETs.

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/agreements-by-cnpj.ts`
- `scripts/sales-agreement-contract-merge/agreements-by-cnpj.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): read agreements by CNPJ with throttling`

### 17. Script: fake webhook upsert

**Depends on**:
- Task 16

**Brief Description**: Build a schema-valid webhook body from the GET listing (five routing fields real, the rest filler) and post it to the brand's webhook. Dry-run by default, post only with the post flag, with throttling.

**Testable Acceptance criteria**:
- Covers UTAC-53 through the 1 test tagged T17.
- UTAC-53: dry-run prints exact requests, posts nothing.

**Verification**: unit test of body building against the bundled OpenAPI webhook schema.

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/fake-webhook-upsert.ts`
- `scripts/sales-agreement-contract-merge/fake-webhook-upsert.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): add the fake webhook upsert`

### 18. Script: replay

**Depends on**:
- Task 15
- Task 16
- Task 17

**Brief Description**: Chain the three scripts for one brand: 2027 agreements read with `contractMerge2=true&dataQualityErrors=true`, one upsert per id from `successes` and `errors[]`. It does not check the cache TTL and posts nothing when no CNPJ list is available.

**Testable Acceptance criteria**:
- Covers UTAC-54, UTAC-58, UTAC-59, UTAC-60, UTAC-62 and UTAC-63 through the 6 tests tagged T18.
- UTAC-54, UTAC-58, UTAC-59, UTAC-60, UTAC-62, UTAC-63.

**Verification**: unit tests with stubbed scripts.

**Files (logical order)**:
- `scripts/sales-agreement-contract-merge/replay.ts`
- `scripts/sales-agreement-contract-merge/replay.spec.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(scripts): add the brand replay`

### 19. Script: shadow test

**Depends on**:
- Task 8
- Task 15
- Task 16
- Task 31

**Brief Description**: Read 2027 agreements of ALFA, BETA and GAMA with and without `contractMerge2=true` and write a gitignored JSON and Markdown report with outcomes, ADD, UPDATE and REMOVE counts, HTTP status and duration, plus the 504 regression rule.

Besides the existing v1 comparison without unpacking, the report also compares each agreement's `/v2/schools/{docNumber}/sales-agreements/{id}/skus` output with and without `contractMerge2=true` and lists the offers diff. That comparison needs Task 31, which gives the v2 listing its final SKU-level errors.

The report also lists every SKU whose student `bonusedQuantity` changes and, with `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on, every supplementary SKU found in a Bonificado. With that feature flag off, it lists the inferred class of each bonified student SKU, for the business team to check.

It lists the spec's known findings: GAMA CNPJ 11222333000181 (contracts 000101 and 000102) as a duplicate-contract rejection, and the 80 ALFA production contracts that arrive with a blank `tipoContrato` and a null `modeloNegocio`, any 2027 one of which rejects its school-year B2C agreement.

**Testable Acceptance criteria**:
- Covers UTAC-55 and UTAC-81 through the 8 tests tagged T19.
- UTAC-55: report carries outcome, ADD, UPDATE, REMOVE, status and duration; a 504 only with the merge marks the report not clean.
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
- Task 18
- Task 19
- Task 31

**Brief Description**: Flip the ALFA enablement constant after its gate passes (shadow report clean, BKO validated on stage, Meu Acme B2C consulted). The PR carries the deploy-day steps from the LLD.

**Testable Acceptance criteria**:
- Covers UTAC-2, UTAC-3, UTAC-54, UTAC-58, UTAC-59 and UTAC-73 through the 6 tests tagged T20.
- UTAC-2, UTAC-3.
- UTAC-54, UTAC-58, UTAC-59: the stage replay rehearsal below.

**Verification**: e2e for the enabled brand, then the deploy-day steps in the LLD.

Before merge, deploy this branch to stage and run the replay rehearsal with the Task 18 script: replay, roll back by flipping the constant, wait for the cache TTL, then replay again. Paste the commands and output in this PR description. This covers UTAC-54, UTAC-58 and UTAC-59.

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
- Covers UTAC-2 and UTAC-73 through the 2 tests tagged T21.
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

Only GAMA B2B agreements replay at enablement: until Task 26 lands, the GAMA hub sync throws the terminal unsupported-business-model error for B2C, so an GAMA B2C replay would be discarded. The GAMA B2C replay waits for Task 26, and this task does not depend on it.

**Testable Acceptance criteria**:
- Covers UTAC-2 and UTAC-73 through the 2 tests tagged T22.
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

Tasks 23, 24 and 25 each change every SKU hash in the product snapshot (new `isSupplementary` field, removed `returnable`, GAMA `isBonification`). Landing one between the shadow test and a replay makes the replay's UPDATE counts diverge from the shadow report, so all three wait for Task 22.

**Testable Acceptance criteria**:
- Covers UTAC-27 and UTAC-28 through the 2 tests tagged T23.
- UTAC-27, UTAC-28.

**Verification**: mapper specs, `yarn contracts:validate`, and `yarn test` in `docs/`.

**Files (logical order)**:
- ALFA, BETA and GAMA SKU mappers under `core/src/modules/sales-agreements/`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): output isSupplementary on every year`

### 24. Remove returnable and document quantity

**Depends on**:
- Task 11
- Task 22

**Brief Description**: Stop returning `returnable` and declare `quantity` as optional sold-only with minimum 0 in the shared schema, described as always sent by ALFA, BETA and GAMA.

It waits for Task 22 for the reason stated in Task 23.

**Testable Acceptance criteria**:
- Covers UTAC-29 and UTAC-30 through the 5 tests tagged T24.
- UTAC-29, UTAC-30.

**Verification**: mapper specs and `yarn test` in `docs/`.

**Files (logical order)**:
- `docs/integrator/schemas/sales-agreements.yaml`
- `docs/test/integrator/endpoints/definitions/sales-agreements/`
- ALFA, BETA and GAMA SKU mappers under `core/src/modules/sales-agreements/`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): drop returnable and document quantity`

### 25. GAMA isBonification for every year

**Depends on**:
- Task 11
- Task 22

**Brief Description**: Compute GAMA `isBonification` as true only when all units are bonified, like ALFA and BETA, for every year and regardless of `contractMerge2`.

It waits for Task 22 for the reason stated in Task 23.

**Testable Acceptance criteria**:
- Covers UTAC-31 through the 1 test tagged T25.
- UTAC-31.

**Verification**: `yarn workspace integrator-core test -- get-skus-from-sales-agreement-protheus-is`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/get-skus-from-sales-agreement-protheus-is/index.ts`

**Commits (sketch, minimum)**: `integrator` - `fix(sales-agreements): compute GAMA isBonification from all items`

### 26. GAMA hub B2C consumption

**Depends on**:
- Task 11

**Brief Description**: Stop throwing the terminal unsupported-business-model error for B2C in the GAMA hub sync, consume B2C in every year, and publish a 2027 one only while GAMA runs the v1 algorithm or when a Remessa exists.

**Testable Acceptance criteria**:
- Covers UTAC-47 through the 1 test tagged T26.
- UTAC-47.

**Verification**: `yarn workspace integrator-core test -- sync-hub-gama-sales-agreement`.

**Files (logical order)**:
- `core/src/modules/sales-agreements/sync-hub-gama-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/sync-hub-sales-agreement/errors/unsupported-business-model.error.ts`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): consume B2C events in the GAMA hub sync`

### 27. BKO usage plan throttle

**Depends on**:
- Task 14
- Task 20

**Brief Description**: Add a throttle of 5 requests per second with a burst of 10 to the BKO key's usage plan so it answers 429 above the limit. No daily or monthly quota count is set, because only rate and burst were decided.

The usage plan is one `for_each` over every client, so the throttle needs a per-client attribute. Add an optional `throttle` attribute (`rate_limit`, `burst_limit`) to the `api_clients` object type with `optional(...)` and set it only on the `backoffice` entry in `terraform/api-gw.tf`. Apply it through a `dynamic "throttle_settings"` block in `aws_api_gateway_usage_plan.default` that renders only when the attribute is set.

**Testable Acceptance criteria**:
- Covers UTAC-69 through the 1 test tagged T27.
- UTAC-69: the BKO key answers 429 above its rate of 5 requests per second and burst of 10 on QA. No daily or monthly quota count is set.

**Verification**: on QA, fire more than 10 concurrent requests with the BKO key and see 429 on the excess; the same burst with another key gets no 429. Paste commands and output in the PR description.
- `terraform plan` shows a change only on the backoffice usage plan, and every other usage plan is unchanged.

Leaving out a daily or monthly quota deviates on purpose from LLD D-25 (`docs/designs/sales-agreements_2027-contract-merge_lld.md`), which says "throttle e quota", because only rate and burst were decided.

**Files (logical order)**:
- `terraform/api-gw/variables.tf`
- `terraform/api-gw/main.tf`
- `terraform/api-gw.tf`

**Commits (sketch, minimum)**: `integrator` - `feat(terraform): add a throttle to the BKO usage plan`

### 28. Retire contractMerge2

**Depends on**:
- Task 22

**Brief Description**: Two weeks after the last brand is enabled with no rollback, remove the querystring, its cache-key entry, the enablement constant and the fork on them, so the v2 algorithm applies to 2027+ by default. The year fork stays: 2026 and older keep running the v1 algorithm use cases.

- The year fork lives in `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`, so this task edits that file rather than deleting it.

- The retirement also covers the v2 SKU routes that Task 29 adds.
  - Remove the `contractMerge2` read in `controller-v2.ts` and the opt-in on the v2 router, keeping the year fork there.

  - Remove the v2 YAML params, the v2 `cacheKeyParameters` entries and the v2 TestDefinition branches for `contractMerge2`.

  - Remove the v2 entries Task 29 adds to the cache-key guard in `docs/test/integrator/endpoints/cache-key-parameters.spec.ts`.

**Testable Acceptance criteria**:
- Covers UTAC-70 through the 4 tests tagged T28.
- UTAC-70: after retirement the GETs return the v2 algorithm result for every 2027+ ALFA, BETA or GAMA agreement with no querystring, and the v1 algorithm result for 2026.
  - `contractMerge2` is no longer in `cacheKeyParameters`.

  - The v2 SKU routes build their offers from the merged agreement for every 2027+ agreement with no querystring, and `contractMerge2` is gone from their `cacheKeyParameters`.

**Verification**: e2e and contract tests after removal, `yarn contracts:validate`.

**Files (logical order)**:
- `docs/integrator/paths/sales-agreements.yaml`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkusFromSalesAgreementV2.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkuFromSalesAgreementV2.ts`
- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts`
- `core/src/modules/sales-agreements/shared/controller.ts`
- `core/src/modules/sales-agreements/shared/controller-v2.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts` (edited: drop the enablement constant and its fork, keep the year fork)

**Commits (sketch, minimum)**: `integrator` - `refactor(sales-agreements): retire contractMerge2`

### 29. contractMerge2 on the v2 SKU routes (offers, every merge violation answers 422)

**Depends on**:
- Task 7
- Task 8
- Task 9
- Task 11

**Brief Description**: Add `contractMerge2` to `GET /v2/schools/{docNumber}/sales-agreements/{id}/skus` and `/skus/{sku}`. Today both routes always explode kits into offers and read `loadOfferSources` of the `*Ver1` SKU use cases (the v1 sibling-contract fetch), ignoring `contractMerge2`.

It blocks Task 31, and through it Tasks 20, 21 and 22, because Backoffice migrates to the v2 routes first and already sends `contractMerge2=true`.

Interim behaviour, until Task 31 lands: any merge violation, agreement-level or SKU-level, answers 422 on both v2 routes, and a grade clash (a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another) still rejects with `AGREEMENT_SKU_LINES_CONFLICT`.

- OpenAPI first: declare `contractMerge2` on both v2 paths in `docs/integrator/paths/sales-agreements.yaml`.
  - Add the contract test branches in `getSkusFromSalesAgreementV2.ts` and `getSkuFromSalesAgreementV2.ts` under `docs/test/integrator/endpoints/definitions/sales-agreements/`.

- Cache key: on `origin/main`, both v2 GETs are listed in `terraform/api-gw/cached-api-methods.json`, so add `contractMerge2` to their `cacheKeyParameters`.
  - Extend the guard in `docs/test/integrator/endpoints/cache-key-parameters.spec.ts` to the two v2 GETs.

  - Drop the guard's v1-only filter: `SALES_AGREEMENT_GET_CACHED_METHODS` keeps only paths starting with `v1/schools/{docNumber}/sales-agreements` today.

- 422: declare the 422 and its API Gateway integration-response mapping on the v2 listing in `docs/integrator/paths/sales-agreements.yaml` (UTAC-91).
  - The v2 detail already maps 422, and the listing, at lines 529-542 of that file, does not.

  - Reword the v2 listing's description, which says it "is partial and always responds 200".

  - The 422 body is `SalesAgreementRejected` (`{message, id, brandSlug, dataQualityErrors}`). The v2 detail declares it beside its existing 422 body with `anyOf`.

- Controller: `controller-v2.ts` reads `@Query('contractMerge2') contractMerge2?: string` on both GETs.
  - It passes `{ isContractMerge2OptedIn: isContractMerge2OptedIn(contractMerge2) }` to the v2 router.

  - `isContractMerge2OptedIn` and `fallBackToVer1WhenAgreementNotFound` move from `shared/controller.ts` to `shared/contract-merge-rollout.ts` and are exported. `controller.ts` imports them.

- Fork: it sits in the v2 router `GetSkusV2FromSalesAgreementUseCase` (`get-skus-v2-from-sales-agreement/index.ts`).
  - Its signatures become `getSku(legacyId, docNumber, erp, skuId, options)` and `listSkus(legacyId, docNumber, erp, options)`, with `options: { isContractMerge2OptedIn: boolean }`.

  - Its default ERP case still throws `SalesAgreementSkusV2NotImplementedError` (501) first, with or without the opt-in.

  - Per Protheus ERP, it calls `shouldUseContractMergeForErp({ erp, isOptedIn })`, so an enabled brand takes the merge without the querystring.

  - It passes `{ useMergedAgreement }` to the brand v2 use case, which threads it through `LoadOfferSourcesOptions` to pick the loader.

  - The merged loader runs with `.catch(fallBackToVer1WhenAgreementNotFound)`, so a 2026 or earlier agreement falls back to today's `*Ver1.loadOfferSources`.

- Merged readers: the base gains `loadMergedOfferSources(agreementId, schoolDocNumber, { disableRetry })`, returning a `SkuOfferSources`. `buildSkuOffersV2` stays unchanged.
  - It holds the kit-level and standalone merged SKUs, `nestedChildSkusByKit`, and `salesContractLegacyId` set to the Venda's id.

  - Its query asks for nested kit child details whatever the unpacking and `KIT_CHILD_DETAILS` flags, through a new `ContractQuery` field the ALFA and BETA `getKitChildParams` honor.

  - The GAMA reader needs no change, since it always asks for kit children when `shouldIncludeKitChildren` is set.

  - It skips `prepareSkusForOutput`: kits are kept, nothing is unpacked, `isShrinked` is not stripped and `validateSkuBonification` does not run.

  - It passes the listing's `disableRetry` into `ContractQuery.disableRetry`, as the v1 agreement listing does. The v2 detail passes none today and keeps it.

  - `isProductUnpackingEnabled(forceProductUnpacking)` stays on the merged readers for the v1 routes.

  - A B2B agreement's offers come from its own Venda, whose id is the `salesContractLegacyId`.

- Agreement-level errors on the v2 routes, per the spec's level table:

| errorCode | Level | v2 listing | v2 detail |
|---|---|---|---|
| `AGREEMENT_B2B_NOT_SALES` | Agreement | 422 | 422 |
| `AGREEMENT_NOT_SALES_LEGACY_ID` | Agreement | 422 | 422 |
| `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` | Agreement | 422 | 422 |
| `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR` | Agreement | 422 | 422 |
| `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` | Agreement | 422 | 422 |
| `AGREEMENT_INVALID_YEAR` | Agreement | 422 | 422 |
| `AGREEMENT_UNRESOLVED_CONTRACT_SET` | Agreement | 422 | 422 |
| `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED` | Agreement | 422, no retry | 422, after the default retry |
| `ERP_TIMEOUT_ERROR`, `ERP_SERVER_INTERNAL_ERROR` | Agreement | 422, no retry | 422, after the default retry |
| `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` | Agreement | 422, no retry | 422, after the default retry |
| `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` | Agreement | 422 | 422 |

- LLD: update `docs/designs/sales-agreements_2027-contract-merge_lld.md` in the same PR.

- Evidence: on QA and Stage, show separate cache entries with and without `contractMerge2` and the 422 on both v2 routes. Paste the commands and output in the PR description.

**Testable Acceptance criteria**:
- Covers UTAC-72, UTAC-73, UTAC-74, UTAC-75, UTAC-77, UTAC-79, UTAC-80, UTAC-82, UTAC-83, UTAC-87, UTAC-89, UTAC-90, UTAC-91, UTAC-92, UTAC-96, UTAC-97, UTAC-98, UTAC-102, UTAC-103, UTAC-104 and UTAC-105 through the 37 tests tagged T29.
- UTAC-72: without `contractMerge2`, before the brand's enablement, or with `contractMerge2=false`, both v2 routes answer as on `origin/main`.

- UTAC-73: once a brand is enabled by deploy, a 2027 v2 listing without `contractMerge2` returns the offers built from the merged agreement.

- UTAC-74, UTAC-97, UTAC-102: with `contractMerge2=true` and a 2027+ ALFA, BETA or GAMA agreement, both v2 routes build their offers from the merged agreement.
  - The offers come from the kit-level and standalone SKUs with `isShrinked` kept, plus each kit's nested children.

  - UTAC-83: every kit explodes into offers whatever the brand's unpacking and `KIT_CHILD_DETAILS` flags.

  - UTAC-82, UTAC-87: every offer carries `salesContractLegacyId` set to the Venda's id, so every GAMA offerId starts with it too.

- UTAC-75: a SKU sold and bonified with the same grade and targetUser gives 1 offer with the sold quantity and price, the bonified units in `bonused` and `isBonification` false.

- UTAC-96: a 2027 B2B agreement's offers come from its own Venda, every offerId starting with that Venda's id.

- UTAC-98: a 2026 or earlier agreement answers both v2 routes as today, even with `contractMerge2=true`.

- UTAC-77: a contract-set or agreement-level violation answers 422 on both v2 routes, with no offer returned.

- UTAC-89: a B2C Remessa or Bonificado legacy id answers 422 with `AGREEMENT_NOT_SALES_LEGACY_ID` on both v2 routes.

- UTAC-103: a fetched 2027+ contract that lacks a mandatory field answers 422 with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` on both v2 routes.

- UTAC-104: a failed contract fetch on the v2 listing answers 422 with no retry of the fetch.

- UTAC-105: a contract fetch that keeps failing on the v2 detail answers 422 after the detail's default retry.

- Interim, until Task 31: a SKU-level violation or a grade clash also answers 422 on both v2 routes.

- UTAC-79, UTAC-92: `contractMerge2` is in the `cacheKeyParameters` of both v2 GETs, and the cache guard spec fails naming the v2 GET that lacks it.
  - A request with `contractMerge2` never shares a cache entry with one without it.

- UTAC-90: the OpenAPI declares `contractMerge2` as an optional boolean query parameter on both v2 SKU paths.

- UTAC-91: through the API Gateway, an agreement-level rejection answers 422 with the `SalesAgreementRejected` body on both v2 routes, not 500.

- UTAC-80: a v2 route called for a non-Protheus ERP answers 501 as today, with and without `contractMerge2`.

- UTAC-81: the shadow test's report (Task 19) lists each agreement's v2 offers diff with and without `contractMerge2`.

**Verification**: in `docs/`, `yarn bundle:json-docs && yarn test`, then `yarn contracts:validate`.
- `yarn workspace integrator-core test -- get-skus-v2-from-sales-agreement shared/use-cases`.

- `cd core && TZ=UTC NODE_OPTIONS='--experimental-vm-modules' yarn -s jest --maxWorkers=1 test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`.

- On QA and Stage, the cache entries and the 422 on both v2 routes, pasted in the PR description.

**Files (logical order)**:
- `docs/integrator/paths/sales-agreements.yaml`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkusFromSalesAgreementV2.ts`
- `docs/test/integrator/endpoints/definitions/sales-agreements/getSkuFromSalesAgreementV2.ts`
- `docs/test/integrator/endpoints/cache-key-parameters.spec.ts`
- `terraform/api-gw/cached-api-methods.json`
- `core/src/modules/sales-agreements/shared/merge-contracts/types.ts`
- `core/src/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-beta/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-is/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.ts`
- `core/src/modules/sales-agreements/shared/contract-merge-rollout.ts`
- `core/src/modules/sales-agreements/shared/controller.ts`
- `core/src/modules/sales-agreements/shared/controller-v2.ts`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-beta/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-is/index.spec.ts`
- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
- `docs/designs/sales-agreements_2027-contract-merge_lld.md`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): honor contractMerge2 on the v2 SKU routes`

### 31. SKU-level errors and the grade clash on the v2 SKU routes

**Depends on**:
- Task 29

**Brief Description**: Replace Task 29's interim whole-agreement 422 for SKU-level violations on the v2 SKU routes. Each violating SKU becomes one `data.errors` entry on the v2 listing, with the other SKUs staying in `data.successes`, and a 400 on that SKU's v2 detail.

The v1 routes keep the whole-agreement 422 for every code.

- SKU-level errors on the v2 routes, per the spec's level table:

| errorCode | Level | v2 listing | v2 detail |
|---|---|---|---|
| `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_B2C_SHIPMENT_QUANTITY_BELOW_SALES` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_B2C_STAFF_SKU_OUTSIDE_SHIPMENT` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_INVALID_TARGET_USER` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_SKU_LINES_CONFLICT` (a grade clash is 2 offers instead, below) | SKU | `data.errors` entry | 400 |

- A SKU that breaks a merge rule is reported with that rule's code only, never with a v2 offer-build code such as `OFFER_CONFLICT_DIVERGENT_BONUSED`.
  - The merge rules run before the offer rules.

- targetUser on the v2 routes: `mergeB2CScope` and `mergeB2BScope` split the `validateMandatoryFields` result by `errorCode`.
  - An `AGREEMENT_INVALID_TARGET_USER` violation with a `sku` drops every line of that SKU code across the contract set before `mergeRepeatedSkuLines`.

  - Dropping every line of the SKU, not only the bad one, keeps a later check from raising a false code such as `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED` on what is left.

  - The violation is reported under its SKU, and the later checks run on the other SKUs.

  - `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, including on a line with a null `sku`, still short-circuits with a 422 on both v2 routes (UTAC-103).

- Violation path: `SkuOfferSources` in `shared/types-v2.ts` gains an optional `skuViolations: SalesAgreementSkuError[]`, so today's `*Ver1` loaders stay unchanged.
  - It holds one entry per dropped SKU, grouping that SKU's violations as `dataQualityErrors`.

  - Each violation carries `product.legacyId`, so a detail called by the product legacy id matches it as well as one called by the `sku` code.

  - `listSkus` in `BaseGetSkusV2FromSalesAgreementUseCase` appends `skuViolations` to `errors`, so `meta.totalErrors` counts them.

  - `getSku` throws a new `SalesAgreementSkuRejectedError` (400) when no built SKU matches and a `skuViolations` entry names the requested SKU, before `SkuNotFoundError`.

  - The new error lives in `shared/errors/sales-agreement-sku-rejected.error.ts` and is exported from `shared/errors/index.ts`.

- Failed kit: a kit line that breaks a SKU-level rule follows main's `buildSkuOffersV2`.
  - It gives one `data.errors` entry per affected SKU, the kit plus each non-shrinked child, each carrying the kit's code, and a 400 on each of their v2 details.

  - No offer comes through the failed kit, and a non-shrinked child also sold standalone is dropped too.

  - A shrinked child also sold standalone keeps its own standalone offer.

- Grade clash: on the v2 routes, a standalone SKU sold in the Venda with grade X and bonified in the Bonificado with grade Y is not rejected.
  - It becomes 2 offers, the Venda's first, per ADR 29 case 1. The v1 routes keep `AGREEMENT_SKU_LINES_CONFLICT`.

  - For a v2 grade-clash row, the line-field comparison skips grade and `isSupplementary`.

  - Discipline is still compared, so a discipline difference stays a SKU-level `AGREEMENT_SKU_LINES_CONFLICT`.

  - The `isSupplementary` placement rule is checked per line (`getPlacementViolations` in `core/src/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.ts`), so with the flag on the row takes the Venda line's `isSupplementary` (UTAC-109).

- LLD: update `docs/designs/sales-agreements_2027-contract-merge_lld.md` in the same PR.

**Testable Acceptance criteria**:
- Covers UTAC-76, UTAC-78, UTAC-84, UTAC-85, UTAC-86, UTAC-88, UTAC-93, UTAC-94, UTAC-95, UTAC-99, UTAC-100, UTAC-101, UTAC-106, UTAC-107, UTAC-108 and UTAC-109 through the 32 tests tagged T31.
- UTAC-78, UTAC-86: a SKU-level violation, a blank or out-of-range targetUser included, drops only that SKU on the v2 listing.
  - The listing answers 200 with one `data.errors` entry for it, counted in `meta.totalErrors`, and keeps every other SKU in `data.successes`.

  - Each entry carries the SKU's `product.legacyId`.

- UTAC-85, UTAC-99: that SKU's v2 detail answers 400, and the detail of a SKU that breaks no rule answers 200.

- UTAC-100: a SKU dropped for its targetUser does not stop the later rules from reporting their violations on the other SKUs.

- UTAC-88: a SKU that breaks a merge rule is reported with that rule's code only, never with a v2 offer-build code.

- UTAC-93, UTAC-94: a kit with only shrinked children that breaks a SKU-level rule gives 1 `data.errors` entry keyed on the kit SKU, and a 400 on the kit's detail.

- UTAC-95, UTAC-101, UTAC-108: each non-shrinked child of a failed kit gets its own `data.errors` entry and a 400 on its detail.
  - No offer comes through the failed kit, and a non-shrinked child also sold standalone is dropped too.

- UTAC-107: a shrinked child of a failed kit that is also sold standalone keeps its own offer.

- UTAC-76: on the v2 routes, a standalone SKU sold in the Venda with grade X and bonified in the Bonificado with grade Y becomes 2 offers.
  - The Venda's offer comes first, and the SKU gets no `data.errors` entry.

  - UTAC-84: the v1 routes still reject the same agreement with `AGREEMENT_SKU_LINES_CONFLICT`.

  - A discipline difference between those two lines stays a SKU-level `AGREEMENT_SKU_LINES_CONFLICT`.

- UTAC-106: with the `isSupplementary` flag on, that grade-clash SKU still gives 2 offers, each with `isSupplementary` false when both lines carry a blank value.

- UTAC-109: with the `isSupplementary` flag on, the grade-clash row takes the Venda line's `isSupplementary` when the two lines differ.

**Verification**: `yarn workspace integrator-core test -- get-skus-v2-from-sales-agreement merge-contracts shared/use-cases`.
- `cd core && TZ=UTC NODE_OPTIONS='--experimental-vm-modules' yarn -s jest --maxWorkers=1 test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

- On QA and Stage, a SKU-level violation as a `data.errors` entry on the listing and a 400 on that SKU's detail, pasted in the PR description.

**Files (logical order)**:
- `core/src/modules/sales-agreements/shared/merge-contracts/types.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.ts`
- `core/src/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.ts`
- `core/src/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-alfa-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-beta-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/use-cases/protheus-gama-merged-agreement.use-case.ts`
- `core/src/modules/sales-agreements/shared/types-v2.ts`
- `core/src/modules/sales-agreements/shared/errors/sales-agreement-sku-rejected.error.ts`
- `core/src/modules/sales-agreements/shared/errors/index.ts`
- `core/src/modules/sales-agreements/shared/use-cases/base-get-skus-v2-from-sales-agreement.use-case.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-beta/index.ts`
- `core/src/modules/sales-agreements/get-skus-v2-from-sales-agreement-is/index.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`
- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`
- `core/test/modules/sales-agreements/shared/use-cases/base-protheus-merged-agreement.use-case.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-alfa/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-beta/index.spec.ts`
- `core/test/modules/sales-agreements/get-skus-v2-from-sales-agreement-is/index.spec.ts`
- `core/test/modules/sales-agreements/shared/controller-v2.e2e.spec.ts`
- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`
- `docs/designs/sales-agreements_2027-contract-merge_lld.md`

**Commits (sketch, minimum)**: `integrator` - `feat(sales-agreements): report SKU-level merge violations per SKU on the v2 SKU routes`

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

- **DECISION:** __Chose__ separate PRs for isSupplementary, returnable and quantity, and GAMA isBonification, __because__ the BKO path stays short.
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
<summary><strong>DECISION:</strong> contractMerge2 on the v2 SKU routes, in a new PR before enablement</summary>

- **DECISION:** __Chose__ adding `contractMerge2` to both v2 SKU routes in PR-25 and PR-26, stacked on PR-10 and merged before PR-16.
  - PR-25 and PR-26 are the two halves of the old PR-25, which was split in two.

  - The merged readers expose a `SkuOfferSources` equivalent, with `salesContractLegacyId` set to the Venda's id, and `buildSkuOffersV2` stays unchanged.

  - __Because__ Backoffice migrates to the v2 routes first and already sends `contractMerge2=true` (PROJ-436, ADR 29).

  - __Discarded__ leaving the v2 routes on the v1 sibling-contract fetch, which ignores `contractMerge2`.

</details>

<details>
<summary><strong>DECISION:</strong> On the v2 SKU routes, errors split by level</summary>

- **DECISION:** __Chose__ a 422 for contract-set and agreement-level codes on both v2 routes.
  - SKU-level codes become one `data.errors` entry for that SKU on the listing and a 400 on that SKU's detail.

  - The pipeline returns SKU-level violations per SKU, on the v2 routes only, and the v1 routes keep the whole-agreement 422.

  - __Because__ the v2 routes have a partial-success contract (ADR 29 amendment of 2026-11-11).

  - __Discarded__ a whole-agreement 422 on the v2 routes.

</details>

<details>
<summary><strong>DECISION:</strong> On the v2 SKU routes, a grade clash becomes 2 offers</summary>

- **DECISION:** __Chose__ to not reject a standalone SKU sold in the Venda with grade X and bonified in the Bonificado with grade Y on the v2 routes.
  - It becomes 2 offers, and a route-specific switch skips the grade and `isSupplementary` comparisons for that SKU (discipline is still compared), while the v1 routes keep `AGREEMENT_SKU_LINES_CONFLICT`.

  - __Because__ ADR 29 case 1 makes the same SKU in different grades valid offers, while v1 cannot express per-grade lines.

  - __Discarded__ keeping `AGREEMENT_SKU_LINES_CONFLICT` on the v2 routes.

</details>

<details>
<summary><strong>DECISION:</strong> Keep isProductUnpackingEnabled on the merged readers for v1</summary>

- **DECISION:** __Chose__ keeping `isProductUnpackingEnabled(forceProductUnpacking)` on the merged readers for the v1 routes.
  - It leaves together with the v1 unpacking when ADR 29's retirement of it lands.

  - __Because__ the v1 unpacking still runs in QA, Stage and orders, and has no removal date.

  - __Discarded__ removing the hook now.

</details>

<details>
<summary><strong>DECISION:</strong> PR-25 depends on PR-5, PR-6, PR-8 and PR-9</summary>

- **DECISION:** __Chose__ PR-5, PR-6, PR-8 and PR-9 as PR-25's dependencies, superseding "stacked on PR-10" in "contractMerge2 on the v2 SKU routes, in a new PR before enablement".
  - Branching off `feat/proj-791-2027-merge/pr10` stays only as an operational note.

  - PR-26, the second half of the old PR-25, depends on PR-25 alone.

  - __Because__ Task 29 depends on Tasks 7, 8, 9 and 11, which PR-5, PR-6, PR-8 and PR-9 carry, and on nothing in PR-10.

  - __Discarded__ keeping PR-10 as the dependency.

</details>

<details>
<summary><strong>DECISION:</strong> On the v2 SKU routes, an invalid targetUser drops only its SKU</summary>

- **DECISION:** __Chose__ to drop every line of a SKU with a blank or out-of-range `targetUser` before `mergeRepeatedSkuLines` on the v2 SKU routes, and report it under that SKU.
  - It supersedes, on the v2 SKU routes only, "The mandatory-field and targetUser check short-circuits; the later checks accumulate". The v1 routes, events and orders keep the short-circuit.

  - __Because__ the spec's level table makes `AGREEMENT_INVALID_TARGET_USER` SKU-level, and dropping every line of the SKU keeps later checks from raising false codes on what is left.

  - __Discarded__ dropping only the bad line, and keeping the short-circuit on the v2 routes.

</details>

<details>
<summary><strong>DECISION:</strong> The v2 SKU fork sits in the v2 router</summary>

- **DECISION:** __Chose__ the v2 router `GetSkusV2FromSalesAgreementUseCase` as the fork site, with an `isContractMerge2OptedIn` option on `getSku` and `listSkus`.
  - `controller-v2.ts` only reads the querystring, and `isContractMerge2OptedIn` and `fallBackToVer1WhenAgreementNotFound` move to `shared/contract-merge-rollout.ts`.

  - __Because__ the router already switches by ERP and keeps the 501 for a non-Protheus ERP, so `shouldUseContractMergeForErp` has the ERP it needs.

  - __Discarded__ forking in `controller-v2.ts`, which would repeat the ERP switch.

</details>

<details>
<summary><strong>DECISION:</strong> SKU-level violations reach the v2 routes through skuViolations</summary>

- **DECISION:** __Chose__ an optional `skuViolations` field on `SkuOfferSources`, appended to `errors` by `listSkus` and thrown as `SalesAgreementSkuRejectedError` (400) by `getSku`.
  - __Because__ the field is optional, today's `*Ver1` loaders stay unchanged, and `meta.totalErrors` already counts `errors`.

  - __Discarded__ throwing from the merged loader, which would fail the whole listing.

</details>

<details>
<summary><strong>DECISION:</strong> A different discipline and a student SKU bonified in both stay SKU-level errors on v2</summary>

- **DECISION:** __Chose__ to keep both cases as SKU-level `data.errors` entries on the v2 routes, landing in PR-26, instead of replacing them with ADR 29's offer rules.
  - The cases are a SKU whose Venda and Bonificado lines differ in discipline, and a student SKU bonified in both contracts.

  - __Because__ an offerId has no discipline dimension, and the bonified-in-both rule protects the supplementary class, which offers do not model.

  - __Discarded__ turning either case into offers.

</details>

<details>
<summary><strong>DECISION:</strong> Fetch failures and a missing mandatory field answer 422 on the v2 GETs</summary>

- **DECISION:** __Chose__ a 422 on both v2 GETs for a failed contract fetch and for `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`.
  - The event side is unchanged: there these stay technical-errors, retried, then sent to the DLQ.

  - __Because__ the client can retry the GET, and a line with a null `sku` has no SKU to drop it under: a broken contract read, not one bad SKU.

  - __Discarded__ dropping the SKU for a missing mandatory field.

</details>

<details>
<summary><strong>DECISION:</strong> Each SKU-level violation carries product.legacyId</summary>

- **DECISION:** __Chose__ to carry the product legacy id on each contract line and on each SKU-level violation as `product.legacyId`.
  - The brand mappers fill it on each `ContractLineInput` in `shared/merge-contracts/types.ts`.

  - __Because__ `getSku` matches `candidate.legacyId === skuId || candidate.sku === skuId`, so a violation that carries only `sku` falls through to a 404 when the detail is asked by legacy id.

  - __Discarded__ a violation that carries only `sku`.

</details>

<details>
<summary><strong>DECISION:</strong> One new Linear ticket for PR-25 and PR-26</summary>

- **DECISION:** __Chose__ one new Linear ticket under the milestone "Desenvolvimento" for both PR-25 and PR-26.
  - PR-25 ships on branch `feat/proj-791-2027-merge/pr11` and PR-26 on `feat/proj-791-2027-merge/pr12`.

  - The old Task 30 is out of this plan and gets its own ticket once Linear PROJ-1157 builds the v2 product sync.

  - __Because__ the two PRs are the halves of one change, `contractMerge2` on the v2 SKU routes.

  - __Discarded__ one ticket per PR.

</details>
