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

From 2027, Protheus registers a B2C school as a Venda (SALES), a Remessa (SHIPMENT) and an optional Bonificado (BONUS, courtesy items). Today the Integrator merges only the Venda and the Bonificado and never reads the Remessa items. The Backoffice (BKO) Early Shipment feature needs all three to build its remessa orders.

The Integrator must return one merged SALES agreement per B2C school and year for ALFA, BETA and GAMA, under the Venda's id. Each SKU carries `isBonification` and `targetUser`, and an invalid registration gets an actionable error. This removes about 16,000 manual remessa orders a year.

Behavior stays unchanged for school years 2026 and earlier and for any caller that does not opt in, except the error policy, the ALFA B2C SKU flow aligned to BETA and GAMA, and GAMA `isBonification`. A request opts in with `contractMerge2=true`. Each brand is then enabled in its own deploy, ALFA first, then BETA, then GAMA.

A brand is enabled only when its shadow test over all 2027 agreements is clean, every remaining rejection is a confirmed registration error with a named owner, and BKO has validated the result on stage. The delivery to stage is on 2026-10-07. If it slips, operations keeps creating remessa orders manually per school.

Prod check after deploy: no

---
## Glossary

<!-- Limit: at most 8 bullets, each at most 4 sentences, with no sub-bullets. -->

- **Bonified** means delivered free of charge. A SKU has `isBonification=true` only when all its units are free.

- **Contract set** groups one Venda, one Remessa and an optional Bonificado by CNPJ (the school's registration number), year and business model. A B2B Venda never joins a set.

- **Registration error** means the contract data breaks a business rule, so the whole agreement is rejected with an `AGREEMENT_*` code. It is a business error: an error callback, no DLQ.

- **Shadow test** reads every 2027 agreement of ALFA, BETA and GAMA schools with and without `contractMerge2` and reports the difference. A clean report is the gate to enable a brand.

- **SKU** means stock-keeping unit and identifies an item or a kit. The merge compares SKUs on contract codes, before any kit is unpacked.

- **Supplementary items** are learning boosters marked by Protheus `isSupplementary`. The supplementary flag decides whether the merge infers that value from placement or validates placement against it.

- **v1 and v2 algorithm** name the original agreement logic and the new merge. The v2 algorithm runs from contract year 2027 when the request sends `contractMerge2=true` or the brand is enabled.

- **Venda, Remessa and Bonificado** are the SALES, SHIPMENT and BONUS contracts of one B2C school and year. The Remessa lists what ships, and the Bonificado lists courtesy items.

## Evidence and working notes (not exhaustive)

The research behind this spec lives untracked in the working directory, in `proj-791-evidence/` and `proj-791-scratchpad/`. Search both folders (`grep -rn`) for anything this list does not name.

- `proj-791-evidence/README.md`: the spike's answer and an index of the evidence folders, with how each was collected.
- `proj-791-evidence/merge-simulation/`: the BETA production 2027 Remessa vs Venda and Bonificado comparison, and the offline replay of each merge alternative.
- `proj-791-scratchpad/lld-facts.md`: code facts behind the LLD (entry points, feature flags, cache, logs, tests), with file:line references.
- `proj-791-evidence/raw-bodies-contact-data/` holds unredacted school contact data; keep it out of any upload or commit.

---
## Background and Context

<!-- Limit: at most 512 words, ranked most useful first. -->

BKO Early Shipment reads one SALES agreement per B2C school. It splits the shipment into student standard, student courtesy, and teacher or coordinator orders by each SKU's `isBonification` and `targetUser`. Remessa generation starts in October 2026, and the business deadline is 2026-10-19. A 422 from the SKU endpoints blocks that school's remessa.

The merge rules, in the order they run:

- The contract id, the lines list, and each line's SKU code, quantities, price and `targetUser` are checked right after the fetch. A missing field stops the agreement there.

- A B2C set needs exactly one Venda and one Remessa, with the Bonificado optional. A missing or duplicate contract, a blank business model or type, or a malformed year rejects it.

- A B2B Venda is its own agreement, with no merge. A sold teacher SKU there is accepted with a warning.

- Every Venda student SKU must be in the Remessa with at least its Venda quantity. Extra Remessa quantity and Remessa-only student SKUs are ignored.

- Sold versus bonified is read from `isSellable` only in the Venda. Bonificado lines and Remessa teacher lines are always bonified, since Protheus fills `isSellable` unreliably there.

- Teacher, coordinator and other SKUs come only from the Remessa. One in the Venda or the Bonificado rejects the agreement.

- Repeated lines of one SKU in one contract are summed, sold with sold and bonified with bonified. A difference in price, grade or another match field rejects the agreement.

- With the supplementary flag off, the default, placement sets `isSupplementary`: bonified in the Venda means supplementary. With it on, a bonified SKU in the wrong contract rejects the agreement.

- Protheus fills `isSupplementary` on 1 of 12,577 ALFA items today, so turning the flag on waits for that data.

- Grades come from the final SKUs before unpacking. A teacher-only grade has `estimatedStudentCount` 0.

Any rejected SKU rejects the whole agreement, because grades depend on the SKUs. The listing reports it in `errors[]` under the Venda's id, the SKU GETs answer 422, and the sync consumer publishes no event and raises an error callback.

Out of scope, each owned by a later spec or another team:

- The v2 SKU routes and their offers, which follow ADR 29 in `docs/adrs/`.

- OpenAPI SKU schema changes for `quantity` and `returnable`, the BKO API key, and retiring `contractMerge2`.

- GAMA hub consumption of B2C events, kit unpacking, and any change in Protheus, BKO, OMS or the Meu Acme Store.

---
## Goals and Success Metrics / KPIs

<!-- Limit: at most 4 bullets, each at most 4 sentences, in SMART wording. -->

- By 2026-10-07, the stage listing returns exactly 1 SALES agreement per 2027 ALFA B2C school, under the Venda's id. Every SKU carries `isBonification` and `targetUser`.

- In the shadow test, every invalid 2027 registration is rejected with an `AGREEMENT_*` code naming the contract, SKU and rule. 0 agreements return quantities that differ from the contracts.

- For 2026 and earlier, and for requests without opt-in, the shadow test diff shows 0 changed responses outside the three listed exceptions.

- A brand is enabled only after a clean shadow report, an owner per remaining rejection,
  and stage validation by BKO and Meu Acme B2C. The order is ALFA, then BETA, then GAMA.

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

- As the Integrator engineer, I want a querystring preview, per-brand enablement and a shadow test so that I can enable and roll back one brand at a time.

- As a Meu Acme B2C engineer, I want 2026 and non-opted-in behavior unchanged until the shadow-test report is reviewed so that the Store and orders do not break unexpectedly.

---
## Non-Functional and Technical Requirements

<!-- Limit: bullets, at most 8, with no sub-bullets. -->

- Opt-in: `contractMerge2=true` on the listing, `/skus` and `/skus/{sku}` selects the v2 algorithm. `false` or absence keeps today's output, and any other value returns 400.

- Enablement: each brand is enabled in code, one deploy per brand, with no per-brand flag. A rollback reverts the deploy and waits for the cache TTL.

- Supplementary flag: `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` is global, off by default and read at startup. Only the v2 algorithm's B2C 2027+ merge reads it.

- Cache: `contractMerge2` joins the API Gateway cache key of the 3 GETs. A cached rejection is served until the TTL ends (prod 900 s, stage 300 s).

- Error policy: a registration error publishes one error callback and deletes the message, with no DLQ. This initiative's technical errors retry, then go to the DLQ with no callback.

- Fetch failures: the listing does not retry a related-contract fetch and reports an ERP error code on the Venda's id. `/skus` keeps its default retry.

- Scripts: new TypeScript scripts list CNPJs by brand, read agreements at a configurable concurrency, and post fake webhook upserts only with a post flag.

- Observability: the v2 algorithm's flows log `transactionId`, the CNPJ, the agreement id and the brand. A sold teacher SKU in a B2B Venda logs a warning.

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

The ACs below are grouped by topic, not by Happy path / Corner cases / Failure modes. Each corner or failure item is cited by the AC that covers it.

**Edge inputs and states**

- **E1:** a request without `contractMerge2`, with `contractMerge2=false`, or for a 2026 agreement
- **E2:** a B2C school with no Bonificado
- **E3:** a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`
- **E4:** a SKU repeated in one contract with identical match fields
- **E5:** a Remessa student quantity equal to or above the Venda quantity
- **E6:** a grade with only teacher, coordinator or other SKUs

**What can go wrong in the happy path**

- **F1:** a rejected agreement is served from cache after Protheus fixes it
- **F2:** a B2C school lacks its Venda or its Remessa
- **F3:** a related-contract fetch times out or fails on the listing
- **F4:** an agreement published OK is later rejected on sync
- **F5:** a fetched 2027+ contract lacks a mandatory field
- **F6:** the agreements-by-CNPJ GET for one CNPJ times out or returns 5xx

#### Compatibility and opt-in

Covers the 2026 and non-opted-in behavior that stays unchanged, the switch to the v2 algorithm when a brand is enabled, and cached rejections.

### UTAC-1: While a request has no `contractMerge2` (before enablement), has `contractMerge2=false`, or concerns a 2026 agreement, the GET endpoints, events and orders shall behave exactly as today, except for the changes that ship regardless of opt-in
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
<summary>Proofs</summary>

- Test results showing the renamed v1 use cases preserve existing endpoint behavior.

  - **Planned Evidence Score** - 4/7. Run the existing v1 algorithm specs unchanged against the renamed use cases.

  - **Required Score for category 'Refactor'** - 4/7.

- Test results showing events and orders stay on v1 while enablement is false.

  - **Planned Evidence Score** - 4/7. Run the fork tests with enablement disabled and the unchanged v1 specs.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-2: When a brand has been enabled by deploy, a 2027 GET without the querystring shall return the v2 algorithm result and 2026 shall stay on the v1 algorithm
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the ALFA enablement deploy is live and the cache TTL has passed
- **When** a 2027 ALFA GET is called without `contractMerge2`, and a 2026 GET likewise
- **Then** the 2027 response equals the v2 algorithm output and the 2026 response equals the v1 algorithm output

</details>

<details>
<summary>Proofs</summary>

- Test results showing 2027 defaults to v2 after brand enablement and 2026 stays on v1.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-3: When a rejected agreement was served from cache, the GET endpoint shall keep serving that rejection until the cache TTL expires
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a rejected agreement cached (prod TTL 900 s, stage 300 s) and the data then fixed in Protheus
- **When** the same GET is repeated before the TTL ends
- **Then** the rejection is still returned; after the TTL the merged agreement is returned

</details>

<details>
<summary>Proofs</summary>

- Test results showing cached rejection persists until TTL expiry and then the merged agreement is returned.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Which contracts form the B2C agreement

Covers how a B2C school's Venda, Remessa and optional Bonificado are linked into one SALES agreement, and the registration errors in the contract set itself.

### UTAC-4: When a 2027 B2C school with a Venda and a Remessa (and optionally a Bonificado) is listed with `contractMerge2=true`, the listing endpoint shall return 1 SALES agreement with the Venda's id, header from the Venda and grades from the merged SKUs
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an ALFA 2027 B2C school with 1 Venda, 1 Remessa and 1 Bonificado
- **When** `GET /v1/schools/{CNPJ}/sales-agreements?contractMerge2=true`
- **Then** `successes` holds exactly 1 SALES whose id is the Venda's legacy id
- **And** its header fields equal the Venda's, and `contractedSegmentsAndGrades` is derived from the SKUs of all three contracts

</details>

<details>
<summary>Proofs</summary>

- Test results showing one SALES agreement has the Venda's id, header and merged grades.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-5: Where a B2C school has no Bonificado, the listing endpoint shall compose the agreement from the Venda and the Remessa without an error
**Covers:** E2
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school with 1 Venda and 1 Remessa only
- **When** listed with `contractMerge2=true`
- **Then** 1 SALES is returned and `errors` is empty

</details>

<details>
<summary>Proofs</summary>

- Test results showing Venda and Remessa yield one SALES agreement without errors when Bonificado is absent.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-6: If a B2B BONUS or SHIPMENT contract is queried, or a B2C BONUS or SHIPMENT is queried directly by its own legacy id, then the endpoint shall return a data-quality error
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a B2B Remessa, and separately a B2C Bonificado
- **When** each is queried by its own legacy id with `contractMerge2=true` on `GET /v1/schools/:docNumber/sales-agreements/:id/skus` (and `/skus/:sku`)
- **Then** the B2B contract returns 422 with a data-quality message, and the B2C one is rejected as a data-quality error; 2.0 consumers query by the Venda's id

</details>

<details>
<summary>Proofs</summary>

- Test results showing direct BONUS and SHIPMENT requests are rejected as data-quality errors.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-7: If a 2027 contract has a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`, then the listing shall reject the school-year B2C agreement with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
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
<summary>Proofs</summary>

- Test results showing blank contract classifications return AGREEMENT_BLANK_CONTRACT_CLASSIFICATION and identify the contract.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-8: If a B2C school lacks its Venda or its Remessa, then the listing shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`
**Covers:** F2
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2C school with a Remessa but no Venda, then one with a Venda but no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** the no-Venda case has 1 entry per orphan contract; the no-Remessa case has 1 entry under the Venda's id

</details>

<details>
<summary>Proofs</summary>

- Test results showing missing Venda or Remessa returns AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT under the specified ids.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-9: If a B2C school has two contracts of one type for the same year and business model, then the listing shall reject the agreement with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** 2 Vendas for one 2027 B2C CNPJ (for GAMA, two B2C SALES contracts)
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry per Venda with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`; nothing is merged
- **And** variant: a school with 2 Remessas gets 1 entry under the Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`
- **And** variant: a school with 2 Bonificados gets 1 entry under the Venda's id with `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR`

</details>

<details>
<summary>Proofs</summary>

- Test results showing duplicate contract types return AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR without merging.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-10: If a contract has a missing or malformed `anoCompetencia`, then the listing shall reject the agreement with `AGREEMENT_INVALID_YEAR`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a contract with a blank `anoCompetencia`
- **When** it is listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has the `AGREEMENT_INVALID_YEAR` entry and no agreement is returned for it
- **And** a malformed value (e.g. "20X7") behaves the same

</details>

<details>
<summary>Proofs</summary>

- Test results showing invalid year returns AGREEMENT_INVALID_YEAR without an agreement.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Which contract each SKU comes from, and quantities

Covers how each SKU is classified as sold or bonified, which contract it may come from, and how its quantities are summed or checked.

### UTAC-11: When a standard student SKU is sold in the Venda and bonified in the Bonificado, the merge shall return 1 SKU with separate sold and bonified quantities, the sold price and `isBonification=false`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** standard SKU X with 79 sold in the Venda and 10 bonified in the Bonificado, and in the Remessa with 79 or more
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** SKU X appears once, sold quantity 79, bonified quantity 10, sold price, `isBonification=false`

</details>

<details>
<summary>Proofs</summary>

- Test results showing a repeated student SKU has sold 79, bonified 10, the sold price and isBonification=false.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-12: When a supplementary SKU is bonified in the Venda, or a standard SKU is bonified in the Bonificado, the merge shall accept it and set `isBonification=true` when all its items are bonified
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
<summary>Proofs</summary>

- Test results showing all-bonified SKUs retain source prices and isBonification=true under either flag state.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-13: When a student SKU appears only in the Remessa, the merge shall leave it out of the agreement without rejecting it
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a student SKU in the Remessa that is in neither the Venda nor the Bonificado
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** the SKU is not in the response and the agreement is not rejected

</details>

<details>
<summary>Proofs</summary>

- Test results showing a Remessa-only student SKU is omitted without rejecting the agreement.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-14: When the Remessa holds a bonified teacher, coordinator or other SKU, the merge shall include it with its `targetUser`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Remessa with a bonified TEACHER kit and a COORDINATOR kit, an otherwise valid agreement
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** both SKUs are returned with `isBonification=true` and their `targetUser`, and grade `bonused[]` counts them per `targetUser`
- **And** each has `quantity` 0, and `bonused` equal to its Remessa quantity

</details>

<details>
<summary>Proofs</summary>

- Test results showing bonified Remessa staff SKUs retain targetUser and are counted in grade bonused[].

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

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

- Test results showing repeated SKU quantities total sold 8 and bonified 2 separately.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-16: Where the Remessa student quantity equals or exceeds the Venda quantity, the merge shall leave sold and bonified quantities unchanged
**Covers:** E5
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU with Venda 79, Remessa 79, Bonificado 10
- **And** separately: the same SKU with Remessa 85
- **When** fetched with `contractMerge2=true`
- **Then** in both, sold is 79 and bonified is 10; the Remessa quantity alters neither

</details>

<details>
<summary>Proofs</summary>

- Test results showing equal and larger Remessa quantities leave sold 79 and bonified 10 unchanged.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-17: If a Venda student SKU, sold or bonified, is absent from the Remessa on contract codes, or its Remessa quantity is below its Venda quantity, then the agreement shall be rejected
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Venda student SKU Z not in the Remessa (compared before kit unpacking)
- **And** separately: a Venda student SKU Y with Venda quantity 79 and Remessa quantity 78
- **When** fetched with `contractMerge2=true`
- **Then** each agreement is rejected and the message names the SKU and the rule, with both quantities for SKU Y

</details>

<details>
<summary>Proofs</summary>

- Test results showing missing or insufficient Remessa student SKUs are rejected with the SKU, rule and applicable quantities.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-18: If the flag is on and a bonified student SKU is placed outside "supplementary in the Venda, standard in the Bonificado", then the agreement shall be rejected
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is on
- **And** separately: a supplementary SKU bonified in the Bonificado; a standard SKU bonified in the Venda
- **And** separately: a bonified Venda SKU sent without `isSupplementary` is output as `false`, so it counts as standard
- **When** each agreement is fetched with `contractMerge2=true`
- **Then** each is rejected with 1 error entry with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED`, naming the SKU and the placement rule

</details>

<details>
<summary>Proofs</summary>

- Test results showing misplaced bonified student SKUs return AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED with the SKU and rule.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-19: If a B2C Venda or Bonificado holds a teacher, coordinator or other SKU, then the agreement shall be rejected
<details>
<summary>Scenario in Gherkin</summary>

- **Given** separately: a sold TEACHER SKU in the Venda; a bonified COORDINATOR SKU in the Venda; a TEACHER SKU in the Bonificado
- **When** each is fetched with `contractMerge2=true`
- **Then** each agreement is rejected, one error entry naming the SKU and rule

</details>

<details>
<summary>Proofs</summary>

- Test results showing staff SKUs in Venda or Bonificado are rejected with the SKU and rule.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-20: If a SKU's `targetUser` is outside STUDENT, TEACHER, COORDINATOR, OTHER or is blank, then the agreement shall be rejected on the v1 routes, events and orders, in B2C and B2B 2027
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a SKU with `targetUser` "ADMIN" in one B2C and one B2B 2027 agreement, a blank one, and a whitespace-only one
- **When** fetched with `contractMerge2=true` on the listing or a v1 SKU route
- **Then** all four agreements are rejected naming the SKU
- **And** no later rule's rejection code is reported for those agreements, even when a later rule would also fail

</details>

<details>
<summary>Proofs</summary>

- Test results showing blank or unrecognized targetUser rejects all four agreement cases with the SKU.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-21: If a SKU repeated in one contract differs in price, discount, targetUser, grade, discipline, volume, usage period, type or digital field, then the agreement shall be rejected, in B2C and B2B 2027
<details>
<summary>Scenario in Gherkin</summary>

- **Given** SKU Y twice in one Venda with different prices
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is rejected naming Y and the conflicting field

</details>

<details>
<summary>Proofs</summary>

- Test results showing conflicting repeated SKU fields reject B2C and B2B agreements with the SKU and field.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### SKU fields and grades

Covers the SKU fields every brand outputs and the grades derived from the merged SKUs.

### UTAC-22: The SKU endpoints shall expose `isSupplementary` for ALFA, BETA and GAMA exactly as Protheus sent it, on every contract year and with or without `contractMerge2`, and output `false` when Protheus sent none, except on the v2 algorithm's B2C 2027+ path with the flag off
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
<summary>Proofs</summary>

- Test results showing isSupplementary matches Protheus or defaults to false outside the flag-off B2C exception.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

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

- Test results showing mixed GAMA SKU units yield isBonification=false regardless of isSellable.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-24: When a grade has only teacher, coordinator or other SKUs, the listing endpoint shall return it with `estimatedStudentCount` 0 and pass OpenAPI validation
**Covers:** E6
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a merged agreement with a grade holding only teacher, coordinator and other SKUs, and OpenAPI validation on (stage)
- **When** listed with `contractMerge2=true`
- **Then** the grade is returned with `estimatedStudentCount` 0 and the agreement is not rejected for it

</details>

<details>
<summary>Proofs</summary>

- Test results showing a staff-only grade has estimatedStudentCount 0 and passes OpenAPI validation.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`,
    `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### B2B

Covers B2B Vendas, which are translated one by one and never merged.

### UTAC-25: When a B2B school has Vendas, the listing endpoint shall return each Venda as its own SALES agreement
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a B2B school with 2 Vendas, one of them 100% bonified
- **When** listed with `contractMerge2=true`
- **Then** 2 SALES are returned, each with its own legacy id, no merge, no pair search

</details>

<details>
<summary>Proofs</summary>

- Test results showing each B2B Venda yields its own SALES agreement and legacy id.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-26: Where a B2B Venda holds a sold teacher, coordinator or other SKU, the agreement shall be accepted and a warning logged
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a 2027 B2B Venda with sold teacher items
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is returned and a warning log names the SKU

</details>

<details>
<summary>Proofs</summary>

- Test results showing sold B2B staff SKUs are accepted with a warning naming the SKU.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Rejection in the API responses

Covers how the listing and the SKU GETs report a rejected agreement, a fetch failure and a missing mandatory field.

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

- Test results showing one error entry lists both codes and English messages, excludes the agreement from successes and increments totalErrors.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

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

- Test results showing the listing returns 200 with ALFA in X-Failed-Brands and omits ALFA agreements.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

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

- Test results showing both rejected-agreement SKU endpoints return 422 listing both violations.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts`,
    `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-30: If a related-contract fetch times out or fails on the listing, then the endpoint shall not retry and shall report `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` (or `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` for other causes) on the Venda's id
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
<summary>Proofs</summary>

- Test results showing one related-contract fetch attempt yields ERP_TIMEOUT_ERROR under the Venda's id.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-31: If a fetched 2027+ contract lacks a mandatory field, then the agreement shall be rejected on the v1 routes, events and orders with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` before any later rule runs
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
<summary>Proofs</summary>

- Test results showing missing mandatory fields trigger AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING before later rules, naming the contract and field.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Events, syncs and orders

Covers what the sync consumers and order flows publish for a rejected agreement and for a technical error.

### UTAC-32: If an agreement that was published OK is later rejected, then the sync consumer shall publish no Upserted and no ProductChanged and raise an error callback, leaving downstream state as last published
**Covers:** F4
<details>
<summary>Scenario in Gherkin</summary>

- **Given** ALFA enabled and a webhook for a Bonificado that now holds a coordinator SKU
- **When** the consumer processes it
- **Then** one error callback, classified `integrator_sales_agreement_rejected`, carries the GET's `errorCode` and `solutionMsg` in its message, no event of either kind is published, and the message is deleted

</details>

<details>
<summary>Proofs</summary>

- Test results showing business rejection sends one classified error callback with GET errors, emits no events and deletes the message.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-33: If a sync consumer hits this initiative's technical error (the related-contract fetch failure), then it shall retry and send the message to the DLQ without an error callback
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a Protheus timeout while fetching the Remessa, after enablement
- **When** the consumer processes the message
- **Then** it is retried, ends in the DLQ, and no error callback is published

</details>

<details>
<summary>Proofs</summary>

- Test results showing technical fetch failure retries, reaches the DLQ and emits no error callback.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-34: If an Vela order reads a business-rejected agreement, then the order flow shall publish an error callback, skip the DLQ and keep the payload persisted for a future reprocess
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an Vela ALFA B2C order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ
- **And** the error row keeps the payload; other order errors keep today's routing
- **And** failure case: if publishing the business-error callback fails, the failure is logged and swallowed, and the message is still deleted

</details>

<details>
<summary>Proofs</summary>

- Test results showing a rejected order sends an error callback, deletes the message, skips the DLQ and retains the payload.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Scripts and shadow test

Covers the scripts that read every school's agreements and the shadow test report that gates each brand.

### UTAC-35: When the fake webhook upsert script runs without the post flag, it shall print the exact webhook requests and post nothing
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a brand, a CNPJ, a `collectionYear` and the Venda's contract number
- **When** the script runs without the post flag
- **Then** it prints the webhook URL and the body for the Venda, and no request is posted to any webhook

</details>

<details>
<summary>Proofs</summary>

- Test results showing dry-run output contains the Venda webhook URL and body and no webhook request is posted.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

### UTAC-36: When the shadow test runs, it shall produce a per-agreement report with the success or rejection code, the ADD/UPDATE/REMOVE counts against the stored snapshot, and each call's HTTP status and duration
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
<summary>Proofs</summary>

- Test results showing the per-agreement shadow report contains outcomes, ADD/UPDATE/REMOVE counts, HTTP statuses and durations.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

### UTAC-37: If the GET for one CNPJ times out or returns 5xx, then agreements by CNPJ shall report it, continue with the rest and exit non-zero
**Covers:** F6
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a list of CNPJs, and the GET for one CNPJ times out (or returns 5xx)
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as failed, the remaining CNPJs are processed, and the exit code is non-zero

</details>

<details>
<summary>Proofs</summary>

- Test results showing a failing CNPJ is reported, remaining CNPJs are processed and the exit code is non-zero.

  - **Planned Evidence Score** - 4/7. Run `scripts/sales-agreement-contract-merge/**/*.spec.ts` against stubbed services.

  - **Required Score for category 'Chore script'** - 4/7.

</details>

#### The `isSupplementary` flag

Covers how the merge classifies bonified student SKUs while the supplementary flag is off.

### UTAC-38: While the flag is off, the v2 algorithm's B2C 2027+ merge shall infer `isSupplementary` from where the student SKU is bonused, output that value and skip the misplaced-SKU validation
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
<summary>Proofs</summary>

- Test results showing flag-off supplementary values are true for A, false for B and true for C without placement rejection.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### UTAC-39: While the flag is off, if a student SKU is bonused in both the Venda and the Bonificado, then the agreement shall be rejected with `AGREEMENT_SKU_LINES_CONFLICT`
<details>
<summary>Scenario in Gherkin</summary>

- **Given** the flag is off and a 2027 B2C agreement with a student SKU bonused in both the Venda and the Bonificado
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has 1 entry under the Venda's id with `AGREEMENT_SKU_LINES_CONFLICT`, naming the SKU and both contracts
- **And** with the flag on, the same agreement is rejected with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` instead

</details>

<details>
<summary>Proofs</summary>

- Test results showing a SKU bonified in both contracts returns AGREEMENT_SKU_LINES_CONFLICT naming the SKU and both contracts.

  - **Planned Evidence Score** - 4/7. Run `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`,
    `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` and check the result.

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

- null / undefined / missing: covered (blank `modeloNegocio`, `tipoContrato` or `targetUser`; missing Venda or Remessa; absent `isSupplementary`; a mandatory Protheus field missing after the fetch)

- unicode / whitespace-only / leading-trailing spaces: covered (a field empty or whitespace-only after trimming counts as blank for `modeloNegocio`, `tipoContrato` and `targetUser`; SKU codes are compared after trimming, case-sensitive)

- duplicate / out-of-order entries: covered (SKU repeated in one contract is summed; a field conflict rejects; two contracts of one type reject)

- boundary numbers (0, -1, MAX_INT, off-by-one): covered (`estimatedStudentCount` 0 for teacher-only grades; Remessa quantity equal to the Venda, and one below it)

- caps and limits - a cap of N owes an explicit N+1 case proving the cap engages: N/A - none

- numeric precision (float rounding, division remainders, shares that must reconcile to a total, currency as cents vs float): covered (duplicate-conflict prices and discounts compared as exact decimals, never floats)

- clock / timezone / DST boundaries (midnight, month-end, leap day): covered (year cut: 2027 uses the v2 algorithm, 2026 stays on the v1 algorithm)

- timestamp format / offset (ISO-8601 vs epoch, `Z` vs `+00:00`, fractional seconds, naive vs zoned): covered (the 2027+ cut reads `anoCompetencia`; a missing or malformed year rejects the agreement with `AGREEMENT_INVALID_YEAR`)

- combined / composed filters (multiple filters active at once): covered (`contractMerge2` with `dataQualityErrors` present and absent)

### Failure category checklist

- validation error (4xx): covered (422 on the v1 SKU GETs for a rejected agreement; 400 for an invalid `contractMerge2` value)

- downstream timeout / never-responds: covered (listing: no retry; `/skus` and the sync consumer: retry; scripts report it and go on)

- downstream 5xx: covered (same paths as timeout, `ERP_SERVER_INTERNAL_ERROR`)

- partial failure (some items succeed, some fail): covered (any rejected SKU rejects the whole agreement; legacy listing fails the whole brand with `X-Failed-Brands`)

- auth / authz failure: N/A - out-of-scope

- rate limits / throttling (429): N/A - out-of-scope

- concurrency / race / double-submit: covered (the ALFA webhook queue and the BETA/GAMA hub queue are both FIFO, and this initiative does not change their ordering or the snapshot handling)

- idempotency (repeat-request behavior): covered (a re-posted fake webhook upsert republishes the same agreement; ProductChanged is a diff against the stored snapshot)

- network drop mid-operation: N/A - timeout

- datastore unavailable / deadlock / constraint violation: covered (failing to publish a business-error callback is logged and swallowed, and the message is still deleted)

- crash mid-transaction (what state does the retry see?): covered (publish order and snapshot update unchanged; redelivery re-diffs against the snapshot; no new publish step)

- cache in both directions - populate and read back, then clear or invalidate (value gone, refetch reloads): covered (rejection cached up to TTL, then fresh; `contractMerge2` is in the cache key)

- stale cache (serving pre-change data after the change lands): covered (cached rejection after a Protheus fix; rollback waits for TTL)

- resource exhaustion (disk / memory / connection pool / queue backpressure): covered (agreements by CNPJ caps its GETs in flight at a set concurrency; the fake webhook upsert throttles posts)

- duplicate delivery (at-least-once redelivery): N/A - snapshot-diff

- out-of-order delivery: N/A - re-resolved

- redelivery after partial processing (consumer crashed mid-message): covered (publish order and snapshot update unchanged; redelivery re-diffs against the snapshot; no new publish step)

- poison message / dead-letter path: covered (this initiative's technical error to the DLQ, with existing technical callbacks kept; business error callback, deleted, no DLQ)

## Functional Decisions

<details>
<summary><strong>DECISION:</strong> The merged SALES agreement carries the Venda's id and is built from 2-3 contracts</summary>

- **DECISION:** __Chose__ one SALES per B2C school and year, all fields from the Venda except merged-SKU grades, __because__ BKO reads one agreement and splits it by `isBonification` and `targetUser`.

  - __Discarded__ a "BKO sees Escola and Cortesia separately" view with `sourceLines`: one merged view serves BKO.

  - __Discarded__ building grades from student SKUs only: the user relaxed the OpenAPI `estimatedStudentCount` minimum to 0 instead.

</details>

<details>
<summary><strong>DECISION:</strong> Any rejected SKU rejects the whole agreement</summary>

- **DECISION:** __Chose__ agreement-level rejection for every violation (listing omission, 422, no events), __because__ grades depend on the SKUs, so a partial agreement would carry wrong grades.

  - __Discarded__ "a rejected SKU counts as nonexistent and the agreement stays": grades would be wrong silently.

  - __Discarded__ per-SKU entries in `dataQualityErrors`: declined by the user; 1 entry per agreement lists every SKU and rule.

</details>

<details>
<summary><strong>DECISION:</strong> A global flag picks how `isSupplementary` is decided: inferred from placement (off) or trusted with placement validated (on)</summary>

- **DECISION:** __Chose__ the global flag `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED`, off by default, __because__ the inference does not depend on Protheus filling the field, while the validation is the long-term rule.

  - __Accepted__ that with the flag off a SKU bonused in the wrong contract leaves with the wrong class and no rejection; the shadow test lists the inferred class.

  - __Accepted__ that turning the flag on before Protheus fills the field would reject 18 of 20 ALFA and 4 of 4 BETA schools, so it waits for the field.

</details>

<details>
<summary><strong>DECISION:</strong> `isSellable` decides sold versus bonified only in the Venda</summary>

- **DECISION:** __Chose__ to read `isSellable` only in the Venda and treat every Bonificado line and every Remessa teacher,
  coordinator or other line as bonified, __because__ 12 of 20 ALFA 2027 schools have courtesy lines with `isSellable=true`.

  - __Accepted__ that a courtesy line Protheus marks as sold is returned as bonified, not detected as a registration error.

</details>

<details>
<summary><strong>DECISION:</strong> B2B keeps one SALES per Venda; B2C needs exactly one contract per type</summary>

- **DECISION:** __Chose__ to translate each B2B Venda alone and to reject a B2C set with a missing or duplicate contract type,
  __because__ the Integrator cannot know which of two same-type contracts to merge.

  - __Discarded__ merging B2B and B2C contracts of one school: their business models differ.

</details>

<details>
<summary><strong>DECISION:</strong> Error policy: technical errors retry to the DLQ, business errors call back without a DLQ</summary>

- **DECISION:** __Chose__ one error callback classified `integrator_sales_agreement_rejected` for every registration error, with the message deleted, __because__ one classifier serves every rejection code and a new rule needs no new classifier.

  - __Accepted__ that a failed callback publish is logged and swallowed, so a rejected message is still deleted.

</details>

<details>
<summary><strong>DECISION:</strong> Rollout by querystring preview and per-brand code enablement, no per-brand flag</summary>

- **DECISION:** __Chose__ `contractMerge2=true` for the shadow preview and one enablement deploy per brand,
  __because__ configuration is read once at boot, so a flag flip would need an apply, a restart and a cache flush anyway.

  - __Accepted__ that a rollback waits for the cache TTL instead of flushing the cache.

</details>

<details>
<summary><strong>DECISION:</strong> The v2 SKU routes move to a follow-up spec</summary>

- **DECISION:** __Chose__ to keep this spec to the v1 GETs, the sync consumers and the order flows,
  __because__ BKO Early Shipment reads the v1 GETs first, and the v2 offer rules (ADR 29 in `docs/adrs/`) add their own error levels and kit handling.

  - __Discarded__ shipping both route families in one spec: it doubled the criteria without moving the 2026-10-07 stage date.

</details>

## Working Files

Local, untracked files at the repo root that hold this spec's evidence and working notes; none is committed.

- `design-by-human.md`: the human-approved business rules this spec builds on.

- `proj-791-scratchpad/notes.md`: working notes under Findings, Decisions, Rejected, Open questions and Artifacts.

- `proj-791-scratchpad/session-scratchpad/brainstorm-why-brief.md`: the problem-space brief, with every finding's code evidence and every decision's discarded alternatives.

- `proj-791-evidence/README.md`: index of the read-only evidence, one folder per investigation under `proj-791-evidence/`.

- Committed design doc: `docs/designs/sales-agreements_2027-contract-merge_lld.md`.
