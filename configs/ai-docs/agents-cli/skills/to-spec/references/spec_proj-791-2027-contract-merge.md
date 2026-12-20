---
# performance-check budget override, approved by the user 2026-11-21.
# A finished spec kept at its real size as a worked example, already cut to
# the template's section limits; splitting it further would stop it showing
# the finished shape it exists to show.
# spec-writer opens one section at a time through the contents list below.
words-budget: 8192
lines-budget: 1024
---

# Spec: one merged SALES agreement per 2027 B2C school (ALFA, BETA, GAMA)

Design doc (LLD, PT-BR): `docs/designs/sales-agreements_2027-contract-merge_lld.md`, on [PR #2671](https://github.com/acme-org/acme-integrator/pull/2671).

## Contents

- [Executive Summary](#executive-summary)
- [Glossary](#glossary)
- [Evidence and working notes (not exhaustive)](#evidence-and-working-notes-not-exhaustive)
- [Background and Context](#background-and-context)
- [Goals and Success Metrics / KPIs](#goals-and-success-metrics--kpis)
- [Context Diagram](#context-diagram)
- [User Stories](#user-stories)
- [Non-Functional and Technical Requirements](#non-functional-and-technical-requirements)
- [Testable Acceptance Criteria](#testable-acceptance-criteria)
- [Open Questions](#open-questions)
- [Coverage Checklists](#coverage-checklists)
- [Functional Decisions](#functional-decisions)
- [Working Files](#working-files)

## Executive Summary

From 2027, Protheus registers a B2C school as a Venda (SALES), a Remessa (SHIPMENT) and an optional Bonificado (BONUS, courtesy items). Today the Integrator merges only Venda and Bonificado and never reads Remessa items. The Backoffice (BKO) Early Shipment feature needs all three to build its remessa orders.

The Integrator must return one merged SALES agreement per B2C school and year for ALFA, BETA and GAMA, under Venda's id. Each SKU carries `isBonification` and `targetUser`, and an invalid registration gets an actionable error. This removes about 16,000 manual remessa orders a year.

Behavior stays unchanged for school years 2026 and earlier and for any caller that does not opt in, except the error policy, ALFA B2C SKU flow aligned to BETA and GAMA, and GAMA `isBonification`. Opt in with `contractMerge2=true`. Each brand is then enabled in its own deploy, ALFA first, then BETA, then GAMA.

Enable each brand only after a clean 2027 shadow test and BKO stage validation, once every remaining rejection is a confirmed registration error with a named owner.

Stage delivery is due on 2026-10-07. If delivery slips, operations keeps creating remessa orders manually per school.

Prod check after deploy: no

---
## Glossary

<!-- Limit: at most 8 bullets, each at most 4 sentences, with no sub-bullets. -->

- **Bonified** means delivered free of charge. A SKU has `isBonification=true` only when all its units are free.

- **Contract set** groups one Venda, one Remessa and an optional Bonificado by CNPJ (the school's registration number), year and business model. A B2B Venda never joins a set.

- **Registration error** means the contract data breaks a business rule, so the whole agreement fails with an `AGREEMENT_*` code. It is a business error: an error callback, no DLQ.

- **Shadow test** reads every 2027 agreement of ALFA, BETA and GAMA schools with and without `contractMerge2` and reports the difference. A clean report is the gate to enable a brand.

- **SKU** means stock-keeping unit and identifies an item or a kit. The merge compares SKUs on contract codes, before any kit is unpacked.

- **Supplementary items** are learning boosters marked by Protheus `isSupplementary`. The supplementary flag decides whether the merge infers that value from placement or validates placement against it.

- **v1 and v2 algorithm** name the original agreement logic and the new merge. The v2 algorithm runs from contract year 2027 when requests send `contractMerge2=true` or the brand is enabled.

- **Venda, Remessa and Bonificado** are the SALES, SHIPMENT and BONUS contracts of one B2C school and year. The Remessa lists what ships, and Bonificado lists courtesy items.

## Evidence and working notes (not exhaustive)

Untracked research lives in `proj-791-evidence/` and `proj-791-scratchpad/`. Search both folders (`grep -rn`) for other evidence.

- `proj-791-evidence/README.md`: the spike's answer and an index of the evidence folders, with how each was collected.
- `proj-791-evidence/merge-simulation/`: BETA production 2027 Remessa vs Venda and Bonificado comparison, and the offline replay of each merge alternative.
- `proj-791-scratchpad/lld-facts.md`: code facts behind the LLD (entry points, feature flags, cache, logs, tests), with file:line references.
- `proj-791-evidence/raw-bodies-contact-data/` holds unredacted school contact data; keep it out of any upload or commit.

---
## Background and Context

<!-- Limit: at most 512 words, ranked most useful first. -->

BKO Early Shipment reads one SALES agreement per B2C school. It splits the shipment into student standard, student courtesy, and teacher or coordinator orders by SKU `isBonification` and `targetUser`. Remessa generation starts in October 2026, and the deadline is 2026-10-19. SKU endpoint 422s block that school's remessa.

Merge rules in execution order:

- The contract id, the lines list, and each line's SKU code, quantities, price and `targetUser` are checked after fetching. Missing fields stop processing.

- A B2C set needs exactly one Venda and one Remessa, with Bonificado optional. A missing or duplicate contract, a blank business model or type, or a malformed year rejects it.

- A B2B Venda is its own agreement, with no merge. A sold teacher SKU there is accepted with a warning.

- Every Venda student SKU must be in Remessa with at least its Venda quantity. Extra Remessa quantity and Remessa-only student SKUs are ignored.

- Sold versus bonified is read from `isSellable` only in Venda. Bonificado lines and Remessa teacher lines are always bonified, since Protheus fills `isSellable` unreliably there.

- Teacher, coordinator and other SKUs come only from Remessa. One in Venda or Bonificado rejects the agreement.

- Repeated lines of one SKU within one contract are summed, sold with sold and bonified with bonified. A difference in price, grade or another match field rejects the agreement.

- With the supplementary flag off, the default, placement sets `isSupplementary`: bonified in Venda means supplementary. With it on, a bonified SKU in the wrong contract rejects the agreement.

- Protheus fills `isSupplementary` on 1 of 12,577 ALFA items today, so turning the flag on waits for that data.

- Grades come from the final SKUs before unpacking. A teacher-only grade has `estimatedStudentCount` 0.

Any SKU rejection rejects its agreement because grades depend on SKUs. The listing reports it in `errors[]` under Venda's id, the SKU GETs answer 422, and the sync consumer publishes no event and raises an error callback.

Later specs or other teams own:

- The v2 SKU routes and their offers, which follow ADR 29 in `docs/adrs/`.

- OpenAPI SKU schema changes for `quantity` and `returnable`, BKO API key, and retiring `contractMerge2`.

- GAMA hub consumption of B2C events, kit unpacking, and any change in Protheus, BKO, OMS or the Meu Acme Store.

---
## Goals and Success Metrics / KPIs

<!-- Limit: at most 4 bullets, each at most 4 sentences, in SMART wording. -->

- By 2026-10-07, the stage listing returns exactly 1 SALES agreement per 2027 ALFA B2C school, under Venda's id. Every SKU carries `isBonification` and `targetUser`.

- Shadow testing rejects every invalid 2027 registration with an `AGREEMENT_*` code naming the contract, SKU and rule. 0 agreements return quantities that differ from the contracts.

- For 2026 and earlier, and for requests without opt-in, the shadow test diff shows 0 changed responses outside the three listed exceptions.

- Enable ALFA, then BETA, then GAMA. Each needs a clean shadow report, an owner for every remaining rejection and stage validation by BKO and Meu Acme B2C.

---
## Context Diagram

```mermaid
flowchart LR
  protheus["Protheus ALFA / BETA / GAMA hub<br/>Venda, Remessa, Bonificado"]
  integrator["Integrator<br/>merged SALES agreement"]
  bko["Backoffice<br/>Early Shipment"]
  vela["Meu Acme B2C (Vela)<br/>Store and orders"]
  oms["OMS"]
  protheus -->|"contracts, webhooks"| integrator
  integrator -->|"GET with contractMerge2=true"| bko
  integrator -->|"Upserted and ProductChanged events"| vela
  integrator -->|"events, unfiltered queues"| oms
  vela -->|"orders read the same use cases"| integrator
```

---
## User Stories

<!-- Limit: bullets, at most 8. -->

- As a BKO operator, I want one SALES agreement per B2C school with each SKU classified by `isBonification` and `targetUser` so that Early Shipment builds the right order groups.

- As a Protheus data owner on a business team, I want each rejected agreement to name the contract, SKU and broken rule so that I can fix the registration.

- As an Integrator engineer, I want a querystring preview, per-brand enablement and a shadow test so that I can enable and roll back one brand at a time.

- As a Meu Acme B2C engineer, I want 2026 and non-opted-in behavior unchanged until the shadow-test report is reviewed so that the Store and orders do not break unexpectedly.

---
## Non-Functional and Technical Requirements

<!-- Limit: bullets, at most 8, with no sub-bullets. -->

- Opt-in: `contractMerge2=true` on the listing, `/skus` and `/skus/{sku}` selects v2. `false` or absence keeps today's output, and any other value returns 400.

- Enablement: each brand is enabled in code, one deploy each, without per-brand flags. A rollback reverts the deploy and waits for the cache TTL.

- Supplementary flag: `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` is global, off by default and read at startup. Only v2's B2C 2027+ merge reads it.

- Cache: `contractMerge2` joins the API Gateway cache key of the 3 GETs. A cached rejection is served until the TTL ends (prod 900 s, stage 300 s).

- Error policy: a registration error publishes one error callback and deletes the message, without DLQ. This initiative's technical errors retry, then go to the DLQ with no callback.

- Fetch failures: the listing does not retry a related-contract fetch and reports an ERP error code on Venda's id. `/skus` keeps its default retry.

- Scripts: new TypeScript scripts list CNPJs by brand, read agreements at a configurable concurrency, and post fake webhook upserts only with a post flag.

- Observability: v2's flows log `transactionId`, the CNPJ, the agreement id and brand. A sold teacher SKU in a B2B Venda logs a warning.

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

ACs are grouped by topic. Each AC cites its corner or failure items.

**Edge inputs and states**

- **E1:** requests without `contractMerge2`, with `contractMerge2=false`, or for 2026 agreements
- **E2:** a B2C school with no Bonificado
- **E3:** a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`
- **E4:** a SKU repeated within one contract with identical match fields
- **E5:** a Remessa student quantity equal to or above Venda quantity
- **E6:** a grade with only teacher, coordinator or other SKUs

**What can go wrong in the happy path**

- **F1:** a rejected agreement is served from cache after Protheus fixes it
- **F2:** a B2C school lacks Venda or Remessa
- **F3:** a related-contract fetch times out or fails on the listing
- **F4:** an agreement published OK is later rejected on sync
- **F5:** a 2027+ contract fetched without a mandatory field
- **F6:** the agreements-by-CNPJ GET for one CNPJ times out or returns 5xx

#### Compatibility and opt-in

Covers unchanged 2026 and non-opted-in behavior, brand enablement's v2 switch, and cached rejections.

### UTAC-1: While a request has no `contractMerge2` (before enablement), has `contractMerge2=false`, or concerns a 2026 agreement, the GET endpoints, events and orders shall behave exactly as today, except for the changes that ship regardless of opt-in
**Covers:** E1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a brand not yet enabled, or a 2026 agreement of any brand
- **When** any of the 3 GETs is called without the querystring, or events and orders run
- **Then** output, errors, HTTP statuses, events and orders equal today's, and 2026 duplicate lines keep "first line wins"

- **And** the exceptions are:
  - the error policy for this initiative's errors.
  - ALFA B2C SKU flow aligned to BETA and GAMA.
  - GAMA `isBonification`.

- **And** a request with `contractMerge2=false`, or without `contractMerge2`, returns today's output

- **And** a request with `contractMerge2=1` or an empty `contractMerge2` returns 400 from the middleware, since only `true` and `false` are accepted

</details>

<details>
<summary>Proofs</summary>

- Tests verify the renamed v1 use cases preserve existing endpoint behavior.

  - **Planned Evidence Score** - 4/7. Run the existing v1 algorithm specs unchanged against the renamed use cases.

  - **Required Score for category 'Refactor'** - 4/7.

- Tests verify events and orders stay on v1 while enablement is false.

  - **Planned Evidence Score** - 4/7. Run the fork tests with enablement disabled and the unchanged v1 specs.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-2: When a brand has been enabled by deploy, a 2027 GET without the querystring shall return the v2 algorithm result and 2026 shall stay on the v1 algorithm
<details>
<summary>Scenario in Gherkin</summary>

- **Given** ALFA enablement deploy is live and cache TTL has passed
- **When** a 2027 ALFA GET is called without `contractMerge2`, and a 2026 GET likewise
- **Then** 2027 returns v2 output and 2026 returns v1 output

</details>

<details>
<summary>Proofs</summary>

- Tests verify 2027 defaults to v2 after brand enablement and 2026 stays on v1.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-3: When a rejected agreement was served from cache, the GET endpoint shall keep serving that rejection until the cache TTL expires
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement cached (prod TTL 900 s, stage 300 s) and the data then fixed in Protheus
- **When** that GET is repeated before TTL expiry
- **Then** the rejection persists; after TTL the merged agreement is returned

</details>

<details>
<summary>Proofs</summary>

- Tests verify cached rejection persists until TTL expiry and then the merged agreement is returned.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Which contracts form the B2C agreement

Covers merging B2C Venda, Remessa and optional Bonificado into one SALES agreement and contract-set registration errors.

### UTAC-4: When a 2027 B2C school with a Venda and a Remessa (and optionally a Bonificado) is listed with `contractMerge2=true`, the listing endpoint shall return 1 SALES agreement with the Venda's id, header from the Venda and grades from the merged SKUs
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an ALFA 2027 B2C school with 1 Venda, 1 Remessa and 1 Bonificado
- **When** `GET /v1/schools/{CNPJ}/sales-agreements?contractMerge2=true`
- **Then** `successes` holds exactly 1 SALES whose id is Venda's legacy id
- **And** its header fields equal Venda's, and `contractedSegmentsAndGrades` is derived from the SKUs of all three contracts

</details>

<details>
<summary>Proofs</summary>

- Tests verify one SALES agreement has Venda's id, header and merged grades.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `index-contract-set-by-sku.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-5: Where a B2C school has no Bonificado, the listing endpoint shall compose the agreement from the Venda and the Remessa without an error
**Covers:** E2
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school with 1 Venda and 1 Remessa only
- **When** listed with `contractMerge2=true`
- **Then** response contains 1 SALES and `errors` is empty

</details>

<details>
<summary>Proofs</summary>

- Tests verify Venda and Remessa yield one SALES agreement without errors when Bonificado is absent.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `index-contract-set-by-sku.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-6: If a B2B BONUS or SHIPMENT contract is queried, or a B2C BONUS or SHIPMENT is queried directly by its own legacy id, then the endpoint shall return a data-quality error
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a B2B Remessa, and separately a B2C Bonificado
- **When** each is queried by its legacy id with `contractMerge2=true` on `GET /v1/schools/:docNumber/sales-agreements/:id/skus` (and `/skus/:sku`)
- **Then** the B2B contract returns 422 with a data-quality message, and B2C one is rejected for data quality; 2.0 consumers query by Venda's id

</details>

<details>
<summary>Proofs</summary>

- Tests verify direct BONUS and SHIPMENT requests are rejected as data-quality errors.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-7: If a 2027 contract has a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`, then the listing shall reject the school-year B2C agreement with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
**Covers:** E3
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an BETA Cortesia contract with empty `modeloNegocio` (today silently dropped by the B2C filter)
- **And** a contract whose `tipoContrato` holds only spaces
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has an entry for `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` naming the contract
- **And** the whitespace-only case gets `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
- **And** an ALFA contract with `modeloNegocio: null` gets `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`

</details>

<details>
<summary>Proofs</summary>

- Tests verify blank contract classifications return AGREEMENT_BLANK_CONTRACT_CLASSIFICATION and identify the contract.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-8: If a B2C school lacks its Venda or its Remessa, then the listing shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`
**Covers:** F2
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school with a Remessa but no Venda, then one with a Venda but no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** the no-Venda case has 1 entry per orphan contract; the no-Remessa case has 1 entry for Venda's id

</details>

<details>
<summary>Proofs</summary>

- Tests verify missing Venda or Remessa returns AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT under the specified ids.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-9: If a B2C school has two contracts of one type for the same year and business model, then the listing shall reject the agreement with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** 2 Vendas for one 2027 B2C CNPJ (for GAMA, two B2C SALES contracts)
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry per Venda with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`; nothing is merged
- **And** a school with 2 Remessas gets 1 entry under Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
- **And** a school with 2 Bonificados gets 1 entry under Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`

</details>

<details>
<summary>Proofs</summary>

- Tests verify duplicate contract types return AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR without merging.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-10: If a contract has a missing or malformed `anoCompetencia`, then the listing shall reject the agreement with `AGREEMENT_INVALID_YEAR`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a contract with a blank `anoCompetencia`
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` includes `AGREEMENT_INVALID_YEAR` and `successes` excludes that agreement
- **And** a malformed value (e.g. "20X7") behaves the same

</details>

<details>
<summary>Proofs</summary>

- Tests verify invalid year returns AGREEMENT_INVALID_YEAR without an agreement.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Which contract each SKU comes from, and quantities

Covers sold/bonified SKU classification, permitted source contracts, quantity sums and validation.

### UTAC-11: When a standard student SKU is sold in the Venda and bonified in the Bonificado, the merge shall return 1 SKU with separate sold and bonified quantities, the sold price and `isBonification=false`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** standard SKU X with 79 sold in Venda and 10 bonified in Bonificado, and in Remessa with 79 or more
- **When** fetching SKUs with `contractMerge2=true`
- **Then** SKU X appears once, sold quantity 79, bonified quantity 10, sold price, `isBonification=false`

</details>

<details>
<summary>Proofs</summary>

- Tests verify a repeated student SKU has sold 79, bonified 10, the sold price and isBonification=false.

  - **Planned Evidence Score** - 4/7. Run `index-contract-set-by-sku.spec.ts` and `merge-b2c-contracts.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-12: When a supplementary SKU is bonified in the Venda, or a standard SKU is bonified in the Bonificado, the merge shall accept it and set `isBonification=true` when all its items are bonified
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU B fully bonified in Venda, and SKU S fully bonified in Bonificado
- **And** both are in Remessa with sufficient quantity
- **And** with flag on, B is sent as `isSupplementary=true` and S as `false`
- **And** separately, with flag off, the placement sets those values
- **When** fetching SKUs with `contractMerge2=true`
- **Then** both SKUs return with `isBonification=true`, priced from their source contract, under either flag state

</details>

<details>
<summary>Proofs</summary>

- Tests verify all-bonified SKUs retain source prices and isBonification=true under either flag state.

  - **Planned Evidence Score** - 4/7. Run `validate-sku-lines.spec.ts` and `merge-b2c-contracts.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-13: When a student SKU appears only in the Remessa, the merge shall leave it out of the agreement without rejecting it
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a student SKU in Remessa  in neither Venda nor Bonificado
- **When** fetching SKUs with `contractMerge2=true`
- **Then** the SKU is not in output and the agreement passes

</details>

<details>
<summary>Proofs</summary>

- Tests verify a Remessa-only student SKU is omitted without rejecting the agreement.

  - **Planned Evidence Score** - 4/7. Run `index-contract-set-by-sku.spec.ts` and `merge-b2c-contracts.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-14: When the Remessa holds a bonified teacher, coordinator or other SKU, the merge shall include it with its `targetUser`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Remessa with a bonified TEACHER kit and a COORDINATOR kit, an otherwise valid agreement
- **When** fetching SKUs with `contractMerge2=true`
- **Then** both SKUs return with `isBonification=true` and their `targetUser`, and grade `bonused[]` counts them per `targetUser`
- **And** each has `quantity` 0, and `bonused` equal to its Remessa quantity

</details>

<details>
<summary>Proofs</summary>

- Tests verify bonified Remessa staff SKUs retain targetUser and are counted in grade bonused[].

  - **Planned Evidence Score** - 4/7. Run `merge-b2c-contracts.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-15: When a SKU is repeated in one contract with identical match fields, the merge shall sum quantities, sold with sold and bonified with bonified
**Covers:** E4
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 Venda (B2C or B2B) with SKU Y sold 5, sold 3 and bonified 2 on three lines, other fields equal
- **When** fetched with `contractMerge2=true`
- **Then** Y has sold 8 and bonified 2, never summed into each other

</details>

<details>
<summary>Proofs</summary>

- Tests verify repeated SKU quantities total sold 8 and bonified 2 separately.

  - **Planned Evidence Score** - 4/7. Run `merge-repeated-sku-lines.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-16: Where the Remessa student quantity equals or exceeds the Venda quantity, the merge shall leave sold and bonified quantities unchanged
**Covers:** E5
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU with Venda 79, Remessa 79, Bonificado 10
- **And** separately, the same SKU with Remessa 85
- **When** fetched with `contractMerge2=true`
- **Then** in both, sold is 79 and bonified is 10; Remessa quantity alters neither

</details>

<details>
<summary>Proofs</summary>

- Tests verify equal and larger Remessa quantities leave sold 79 and bonified 10 unchanged.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-17: If a Venda student SKU, sold or bonified, is absent from the Remessa on contract codes, or its Remessa quantity is below its Venda quantity, then the agreement shall be rejected
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Venda student SKU Z not in Remessa (compared before kit unpacking)
- **And** separately, a Venda student SKU Y with Venda quantity 79 and Remessa quantity 78
- **When** fetched with `contractMerge2=true`
- **Then** each agreement is rejected and the message names the SKU and rule, with both quantities for SKU Y

</details>

<details>
<summary>Proofs</summary>

- Tests verify missing or insufficient Remessa student SKUs are rejected with the SKU, rule and applicable quantities.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-18: If the flag is on and a bonified student SKU is placed outside "supplementary in the Venda, standard in the Bonificado", then the agreement shall be rejected
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is on
- **And** separately, a supplementary SKU bonified in Bonificado; a standard SKU bonified in Venda
- **And** separately, a bonified Venda SKU missing `isSupplementary` returns `false`, so it counts as standard
- **When** fetching each agreement with `contractMerge2=true`
- **Then** each fails with 1 error entry with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED`, naming the SKU and the placement rule

</details>

<details>
<summary>Proofs</summary>

- Tests verify misplaced bonified student SKUs return AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED with the SKU and rule.

  - **Planned Evidence Score** - 4/7. Run `classify-supplementary.spec.ts` and `validate-sku-lines.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-19: If a B2C Venda or Bonificado holds a teacher, coordinator or other SKU, then the agreement shall be rejected
<details>
<summary>Scenario in Gherkin</summary>

- **Given** separately: a sold TEACHER SKU in Venda; a bonified COORDINATOR SKU in Venda; a TEACHER SKU in Bonificado
- **When** fetching each with `contractMerge2=true`
- **Then** each agreement is rejected, one error entry naming the SKU and rule

</details>

<details>
<summary>Proofs</summary>

- Tests verify staff SKUs in Venda or Bonificado are rejected with the SKU and rule.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-20: If a SKU's `targetUser` is outside STUDENT, TEACHER, COORDINATOR, OTHER or is blank, then the agreement shall be rejected on the v1 routes, events and orders, in B2C and B2B 2027
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a SKU with `targetUser` "ADMIN" in one B2C and one B2B 2027 agreement, a blank one, and whitespace-only
- **When** fetched with `contractMerge2=true` via listing or v1 SKU routes
- **Then** all four agreements fail naming the SKU
- **And** later rejection codes are omitted even if those rules fail

</details>

<details>
<summary>Proofs</summary>

- Tests verify blank or unrecognized targetUser rejects all four agreement cases with the SKU.

  - **Planned Evidence Score** - 4/7. Run `validate-mandatory-fields.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-21: If a SKU repeated in one contract differs in price, discount, targetUser, grade, discipline, volume, usage period, type or digital field, then the agreement shall be rejected, in B2C and B2B 2027
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU Y twice in one Venda at different prices
- **When** fetched with `contractMerge2=true`
- **Then** the agreement fails naming Y and the conflicting field

</details>

<details>
<summary>Proofs</summary>

- Tests verify conflicting repeated SKU fields reject B2C and B2B agreements with the SKU and field.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### SKU fields and grades

Covers every brand's SKU fields and grades derived from merged SKUs.

### UTAC-22: The SKU endpoints shall expose `isSupplementary` for ALFA, BETA and GAMA exactly as Protheus sent it, on every contract year and with or without `contractMerge2`, and output `false` when Protheus sent none, except on the v2 algorithm's B2C 2027+ path with the flag off
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKUs with `isSupplementary` true, false and absent in Protheus payload
- **When** fetched for a 2026 and a 2027 contract, with and without `contractMerge2=true`, and with flag on
- **Then** each SKU shows Protheus's value, without placement inference
- **And** the SKU with no value outputs `false`
- **And** a 2026 or B2B contract, or a request served by v1, shows Protheus's value under either flag state
- **And** v2's B2C 2027+ path with flag off is covered by the flag-off inference AC below
- **And** an DELTA SKU is unchanged and carries no `isSupplementary`

</details>

<details>
<summary>Proofs</summary>

- Tests verify isSupplementary matches Protheus or defaults to false outside the flag-off B2C exception.

  - **Planned Evidence Score** - 4/7. Run `translate-b2b-contract.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-23: An GAMA SKU shall have `isBonification` true only when all of its units are bonified, otherwise false, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an GAMA agreement whose Hub SKU has sold units and bonified units
- **When** `/skus` or `/skus/{sku}` is called
- **Then** the SKU has `isBonification=false`, whatever `isSellable` the Hub sends
- **And** an GAMA SKU with bonified units only has `isBonification=true`, whatever `isSellable` the Hub sends

</details>

<details>
<summary>Proofs</summary>

- Tests verify mixed GAMA SKU units yield isBonification=false regardless of isSellable.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-24: When a grade has only teacher, coordinator or other SKUs, the listing endpoint shall return it with `estimatedStudentCount` 0 and pass OpenAPI validation
**Covers:** E6
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a merged agreement with a grade holding only teacher, coordinator and other SKUs, and OpenAPI validation on (stage)
- **When** listed with `contractMerge2=true`
- **Then** the grade returns with `estimatedStudentCount` 0 and the agreement passes validation

</details>

<details>
<summary>Proofs</summary>

- Tests verify a staff-only grade has estimatedStudentCount 0 and passes OpenAPI validation.

  - **Planned Evidence Score** - 4/7. Run `merge-contracts/derive-contracted-segments-and-grades.spec.ts` and `controller.e2e.spec.ts` in `core/test/modules/sales-agreements/shared/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### B2B

Covers individual B2B Venda translation without merging.

### UTAC-25: When a B2B school has Vendas, the listing endpoint shall return each Venda as its own SALES agreement
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a B2B school with 2 Vendas, one 100% bonified
- **When** listed with `contractMerge2=true`
- **Then** 2 SALES are returned, each with its legacy id, no merge, no pair search

</details>

<details>
<summary>Proofs</summary>

- Tests verify each B2B Venda yields its own SALES agreement and legacy id.

  - **Planned Evidence Score** - 4/7. Run `validate-contract-set.spec.ts` and `translate-b2b-contract.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-26: Where a B2B Venda holds a sold teacher, coordinator or other SKU, the agreement shall be accepted and a warning logged
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2B Venda with sold teacher items
- **When** fetched with `contractMerge2=true`
- **Then** the agreement returns and a warning names the SKU

</details>

<details>
<summary>Proofs</summary>

- Tests verify sold B2B staff SKUs are accepted with a warning naming the SKU.

  - **Planned Evidence Score** - 4/7. Run `translate-b2b-contract.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Rejection in the API responses

Covers listing and SKU GET rejection, fetch failure and missing mandatory field reporting.

### UTAC-27: When an agreement is rejected and `dataQualityErrors=true`, the listing shall omit it from `successes`, give 1 `errors` entry with the Venda's id, one `errorCode` per broken rule and a `solutionMsg` listing every SKU and rule, and count it in `totalErrors`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an agreement broken by 2 SKUs on 2 different rules
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `successes` lacks it, `errors` has 1 entry with 2 error codes, English messages naming both SKUs and contracts, and `totalErrors` includes it
- **And** the entry's message reads "Sales agreement {id} is invalid:" followed by every violation

</details>

<details>
<summary>Proofs</summary>

- Tests verify one error entry lists both codes and English messages, excludes the agreement from successes and increments totalErrors.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-28: If `dataQualityErrors` is not sent and an agreement is rejected, then the listing shall answer 200 with the brand in `X-Failed-Brands` and its agreements missing
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement of brand ALFA
- **When** listed with `contractMerge2=true`, no `dataQualityErrors`
- **Then** status 200, header `X-Failed-Brands` includes ALFA, no ALFA agreements returned

</details>

<details>
<summary>Proofs</summary>

- Tests verify the listing returns 200 with ALFA in X-Failed-Brands and omits ALFA agreements.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-29: If the v1 `/skus` or `/skus/{sku}` is called on a rejected agreement, then the endpoint shall return 422 listing every violation
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement with 2 violations
- **When** `GET /v1/.../sales-agreements/{id}/skus` and `.../skus/{sku}` with `contractMerge2=true`
- **Then** both return 422 listing both violations
- **And** the message reads "Its agreement is invalid:" followed by every violation

</details>

<details>
<summary>Proofs</summary>

- Tests verify both rejected-agreement SKU endpoints return 422 listing both violations.

  - **Planned Evidence Score** - 4/7. Run `merge-contracts/derive-contracted-segments-and-grades.spec.ts` and `controller.e2e.spec.ts` in `core/test/modules/sales-agreements/shared/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-30: If a related-contract fetch times out or fails on the listing, then the endpoint shall not retry and shall report `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` (or `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` for other causes) on the Venda's id
**Covers:** F3
<details>
<summary>Scenario in Gherkin</summary>

- **Given** Remessa fetch times out
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** exactly 1 attempt is made and `errors` has an `ERP_TIMEOUT_ERROR` entry under Venda's id
- **And** a 5xx gives an `ERP_SERVER_INTERNAL_ERROR` entry under Venda's id
- **And** a failure  neither a timeout nor a 5xx (for example a 404 on Remessa's items read) gives `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED`
- **And** a 404 or empty Remessa read means Protheus has no Remessa. Reject Venda with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` instead of returning a fetch error.

- **And** when Venda's own items read fails with neither a timeout nor a 5xx, the entry is `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED`, and only that year's B2C entry (or that B2B Venda) carries it

</details>

<details>
<summary>Proofs</summary>

- Tests verify one related-contract fetch attempt yields ERP_TIMEOUT_ERROR under Venda's id.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-31: If a fetched 2027+ contract lacks a mandatory field, then the agreement shall be rejected on the v1 routes, events and orders with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` before any later rule runs
**Covers:** F5
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school whose Remessa has a line with no SKU code
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has one entry under Venda's id with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, naming the contract and missing field
- **And** later rejection codes are omitted even if those rules fail
- **And** a contract with no id or no lines list, or a line with no quantity or price, is rejected identically
- **And** a 2027 B2B Venda with a line missing its price is rejected identically
- **And** the v1 SKU GETs answer 422 with the same entry

</details>

<details>
<summary>Proofs</summary>

- Tests verify missing mandatory fields trigger AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING before later rules, naming the contract and field.

  - **Planned Evidence Score** - 4/7. Run `validate-mandatory-fields.spec.ts` and `derive-contracted-segments-and-grades.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Events, syncs and orders

Covers sync and order publication for rejected agreements and technical errors.

### UTAC-32: If an agreement that was published OK is later rejected, then the sync consumer shall publish no Upserted and no ProductChanged and raise an error callback, leaving downstream state as last published
**Covers:** F4
<details>
<summary>Scenario in Gherkin</summary>

- **Given** ALFA enabled and a webhook for a Bonificado that now holds a coordinator SKU
- **When** the consumer processes it
- **Then** one error callback, classified `integrator_sales_agreement_rejected`, carries the GET's `errorCode` and `solutionMsg` in its message, neither event is published, and the message is deleted

</details>

<details>
<summary>Proofs</summary>

- Tests verify business rejection sends one classified error callback with GET errors, emits no events and deletes the message.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-33: If a sync consumer hits this initiative's technical error (the related-contract fetch failure), then it shall retry and send the message to the DLQ without an error callback
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Protheus timeout while fetching Remessa, after enablement
- **When** the consumer processes the message
- **Then** it is retried, ends in the DLQ, and no error callback is published

</details>

<details>
<summary>Proofs</summary>

- Tests verify technical fetch failure retries, reaches the DLQ and emits no error callback.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-34: If an Vela order reads a business-rejected agreement, then the order flow shall publish an error callback, skip the DLQ and keep the payload persisted for a future reprocess
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an Vela ALFA B2C order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ
- **And** the error row keeps the payload; other order errors keep today's routing
- **And** if publishing the business-error callback fails, the flow logs and swallows it, and the message is still deleted

</details>

<details>
<summary>Proofs</summary>

- Tests verify a rejected order sends an error callback, deletes the message, skips the DLQ and retains the payload.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Scripts and shadow test

Covers scripts reading every school's agreements and the shadow report gating brand enablement.

### UTAC-35: When the fake webhook upsert script runs without the post flag, it shall print the exact webhook requests and post nothing
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a brand, a CNPJ, a `collectionYear` and Venda's contract number
- **When** the script runs without the post flag
- **Then** it prints the webhook URL and the body for Venda, without posting webhook requests

</details>

<details>
<summary>Proofs</summary>

- Tests verify dry-run output contains Venda webhook URL and body and no webhook request is posted.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

### UTAC-36: When the shadow test runs, it shall produce a per-agreement report with the success or rejection code, the ADD/UPDATE/REMOVE counts against the stored snapshot, and each call's HTTP status and duration
<details>
<summary>Scenario in Gherkin</summary>

- **Given** every CRM Account whose ContractedBrands includes ALFA, BETA or GAMA
- **When** the shadow test reads their 2027 agreements via the GET with `contractMerge2=true&dataQualityErrors=true`, and without `contractMerge2` as baseline
- **Then** the report lists each agreement's success or rejection code and the ADD/UPDATE/REMOVE counts
- **And** a 504 with `contractMerge2=true` where the call without it succeeds flags a regression
- **And** a 504 on both calls records a pre-existing timeout
- **And** the Backoffice and Meu Acme B2C validate it, and every remaining rejection has a named business owner

</details>

<details>
<summary>Proofs</summary>

- Tests verify the per-agreement shadow report contains outcomes, ADD/UPDATE/REMOVE counts, HTTP statuses and durations.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

### UTAC-37: If the GET for one CNPJ times out or returns 5xx, then agreements by CNPJ shall report it, continue with the rest and exit non-zero
**Covers:** F6
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a list of CNPJs, and the GET for one CNPJ times out (or returns 5xx)
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as failed, processing continues for remaining CNPJs, and the exit code is non-zero

</details>

<details>
<summary>Proofs</summary>

- Tests verify a failing CNPJ is reported, remaining CNPJs are processed and the exit code is non-zero.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

#### The `isSupplementary` flag

Covers bonified student SKU classification with the supplementary flag off.

### UTAC-38: While the flag is off, the v2 algorithm's B2C 2027+ merge shall infer `isSupplementary` from where the student SKU is bonused, output that value and skip the misplaced-SKU validation
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is off (the default), and a 2027 B2C agreement with student SKUs, all in Remessa with sufficient quantity
- **And** SKU A bonused only in Venda, sent with `isSupplementary=false`
- **And** SKU B bonused only in Bonificado, sent with `isSupplementary=true`
- **And** SKU C bonused in neither, sent with `isSupplementary=true`
- **When** fetching SKUs with `contractMerge2=true`
- **Then** A is output with `isSupplementary=true`, B with `isSupplementary=false` and C with `isSupplementary=true`
- **And** the algorithm skips placement validation
- **And** a 2026 agreement and a B2B Venda keep Protheus's value, under either flag state

</details>

<details>
<summary>Proofs</summary>

- Tests verify flag-off supplementary values are true for A, false for B and true for C without placement rejection.

  - **Planned Evidence Score** - 4/7. Run `classify-supplementary.spec.ts` and `validate-sku-lines.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-39: While the flag is off, if a student SKU is bonused in both the Venda and the Bonificado, then the agreement shall be rejected with `AGREEMENT_SKU_LINES_CONFLICT`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is off and a 2027 B2C agreement with a student SKU bonused in both Venda and Bonificado
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry for Venda's id with `AGREEMENT_SKU_LINES_CONFLICT`, naming the SKU and both contracts
- **And** with flag on, that agreement fails with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` instead

</details>

<details>
<summary>Proofs</summary>

- Tests verify a SKU bonified in both contracts returns AGREEMENT_SKU_LINES_CONFLICT naming the SKU and both contracts.

  - **Planned Evidence Score** - 4/7. Run `classify-supplementary.spec.ts` and `validate-sku-lines.spec.ts` in `core/test/modules/sales-agreements/shared/merge-contracts/`.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

---
## Open Questions

None

---
# Appendix

## Coverage Checklists

### Boundary checklist

- empty / single / many / max-size / overflow: covered (no-Bonificado school and 2 or 3 contract compositions; many SKUs per grade; no cap introduced)

- null / undefined / missing: covered (blank `modeloNegocio`, `tipoContrato` or `targetUser`; missing Venda or Remessa; absent `isSupplementary`; missing mandatory Protheus field after fetching)

- unicode / whitespace-only / leading-trailing spaces: covered (empty or whitespace-only after trimming means blank for `modeloNegocio`, `tipoContrato` and `targetUser`; SKU codes are compared after trimming, case-sensitive)

- duplicate / out-of-order entries: covered (SKU repeated within one contract is summed; a field conflict rejects; two contracts of one type reject)

- boundary numbers (0, -1, MAX_INT, off-by-one): covered (`estimatedStudentCount` 0 for teacher-only grades; Remessa quantity equal to Venda, and one below it)

- caps and limits - N caps require an explicit N+1 case proving enforcement: N/A - none

- numeric precision (float rounding, division remainders, shares that must reconcile to a total, currency as cents vs float): covered (duplicate-conflict prices and discounts compared as exact decimals, never floats)

- clock / timezone / DST boundaries (midnight, month-end, leap day): covered (year cutoff: 2027 uses v2, 2026 stays on v1)

- timestamp format / offset (ISO-8601 vs epoch, `Z` vs `+00:00`, fractional seconds, naive vs zoned): covered (2027+ cutoff uses `anoCompetencia`; missing or malformed years reject with `AGREEMENT_INVALID_YEAR`)

- combined / composed filters (multiple filters active at once): covered (`contractMerge2` with and without `dataQualityErrors`)

### Failure category checklist

- validation error (4xx): covered (422 on the v1 SKU GETs for a rejected agreement; 400 for an invalid `contractMerge2` value)

- downstream timeout / never-responds: covered (listing: no retry; `/skus` and sync consumer: retry; scripts report and continue)

- downstream 5xx: covered (timeout paths, `ERP_SERVER_INTERNAL_ERROR`)

- partial failure (some items succeed, some fail): covered (any rejected SKU rejects the whole agreement; legacy listing fails the whole brand with `X-Failed-Brands`)

- auth / authz failure: N/A - out-of-scope

- rate limits / throttling (429): N/A - out-of-scope

- concurrency / race / double-submit: covered (ALFA webhook queue and BETA/GAMA hub queue are both FIFO, and this initiative does not change their ordering or the snapshot handling)

- idempotency (repeat-request behavior): covered (a repeated fake webhook upsert republishes that agreement; ProductChanged is a diff against the stored snapshot)

- network drop mid-operation: N/A - timeout

- datastore unavailable / deadlock / constraint violation: covered (business-error callback publication failure is logged and swallowed; message deletion continues)

- crash mid-transaction (what state does the retry see?): covered (unchanged publish order and snapshot update; redelivery re-diffs the snapshot; no new publish step)

- cache in both directions - populate and read back, then clear or invalidate (value gone, refetch reloads): covered (rejection cached up to TTL, then fresh; `contractMerge2` is in the cache key)

- stale cache (serving pre-change data after the change lands): covered (cached rejection after a Protheus fix; rollback waits for TTL)

- resource exhaustion (disk / memory / connection pool / queue backpressure): covered (agreements by CNPJ caps GETs at configured concurrency; the fake webhook upsert throttles posts)

- duplicate delivery (at-least-once redelivery): N/A - snapshot-diff

- out-of-order delivery: N/A - re-resolved

- redelivery after partial processing (consumer crashed mid-message): covered (unchanged publish order and snapshot update; redelivery re-diffs the snapshot; no new publish step)

- poison message / dead-letter path: covered (this initiative's technical error to the DLQ, with existing technical callbacks kept; business error callback, deleted, no DLQ)

## Functional Decisions

<details>
<summary><strong>DECISION:</strong> The merged SALES agreement carries the Venda's id and is built from 2-3 contracts</summary>

- **DECISION:** __Chose__ one SALES per B2C school and year, all fields from Venda except merged-SKU grades, __because__ BKO reads one agreement and splits it by `isBonification` and `targetUser`.

  - __Discarded__ a "BKO sees Escola and Cortesia separately" view with `sourceLines`: BKO needs one merged view.

  - __Discarded__ building grades from student SKUs only: the user relaxed the OpenAPI `estimatedStudentCount` minimum to 0 instead.

</details>

<details>
<summary><strong>DECISION:</strong> Any rejected SKU rejects the whole agreement</summary>

- **DECISION:** __Chose__ agreement-level rejection for every violation (listing omission, 422, no events), __because__ grades depend on the SKUs, so a partial agreement would carry wrong grades.

  - __Discarded__ "a rejected SKU counts as nonexistent and the agreement stays": silently incorrect grades.

  - __Discarded__ per-SKU entries in `dataQualityErrors`: declined by the user; 1 entry per agreement lists every SKU and rule.

</details>

<details>
<summary><strong>DECISION:</strong> A global flag picks how `isSupplementary` is decided: inferred from placement (off) or trusted with placement validated (on)</summary>

- **DECISION:** __Chose__ the global flag `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED`, off by default, __because__ the inference does not depend on Protheus filling that field, while the validation is the long-term rule.

  - __Accepted__ that with flag off a SKU bonused in the wrong contract leaves with the wrong class and no rejection; the shadow test lists the inferred class.

  - __Accepted__ that turning the flag on before Protheus fills that field would reject 18 of 20 ALFA and 4 of 4 BETA schools, so it waits for that field.

</details>

<details>
<summary><strong>DECISION:</strong> `isSellable` decides sold versus bonified only in the Venda</summary>

- **DECISION:** __Chose__ `isSellable` only for Venda. Bonificado lines and Remessa teacher, coordinator and other lines are bonified __because__ 12 of 20 ALFA 2027 schools have courtesy lines with `isSellable=true`.

  - __Accepted__ that a courtesy line Protheus marks as sold is returned as bonified, not detected as a registration error.

</details>

<details>
<summary><strong>DECISION:</strong> B2B keeps one SALES per Venda; B2C needs exactly one contract per type</summary>

- **DECISION:** __Chose__ individual B2B Venda translation and rejection of B2C sets with missing or duplicate types __because__ Integrator cannot choose between two contracts of one type.

  - __Discarded__ merging B2B and B2C contracts of one school: their business models differ.

</details>

<details>
<summary><strong>DECISION:</strong> Error policy: technical errors retry to the DLQ, business errors call back without a DLQ</summary>

- **DECISION:** __Chose__ one error callback classified `integrator_sales_agreement_rejected` for every registration error, with the message deleted, __because__ one classifier covers all rejection codes, including new rules.

  - __Accepted__ that failed callback publication is logged and swallowed, so a rejected message is still deleted.

</details>

<details>
<summary><strong>DECISION:</strong> Rollout by querystring preview and per-brand code enablement, no per-brand flag</summary>

- **DECISION:** __Chose__ `contractMerge2=true` for shadow previews and one deploy per brand __because__ boot-time configuration makes a flag change require an apply, restart and cache flush.

  - __Accepted__ that rollback waits for the cache TTL without flushing it.

</details>

<details>
<summary><strong>DECISION:</strong> The v2 SKU routes move to a follow-up spec</summary>

- **DECISION:** __Chose__ v1 GETs, sync consumers and order flows __because__ BKO Early Shipment reads v1 first. The v2 offer rules (ADR 29 in `docs/adrs/`) add error levels and kit handling.

  - __Discarded__ shipping both route families in one spec: doubling criteria would not advance the 2026-10-07 stage date.

</details>

## Working Files

Untracked repo-root evidence and working notes.

- `design-by-human.md`: human-approved business rules.

- `proj-791-scratchpad/notes.md`: working notes under Findings, Decisions, Rejected, Open questions and Artifacts.

- `proj-791-scratchpad/session-scratchpad/brainstorm-why-brief.md`: problem-space brief with every finding's code evidence and every decision's discarded alternatives.

- `proj-791-evidence/README.md`: index of the read-only evidence, one folder per investigation under `proj-791-evidence/`.

- Committed design doc: `docs/designs/sales-agreements_2027-contract-merge_lld.md`.
