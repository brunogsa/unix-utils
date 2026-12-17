---
# performance-check budget override, approved by the user 2026-11-21.
# A finished, real-sized spec kept whole as a worked example: trimming or
# splitting it would stop it showing the finished shape it exists to show.
# spec-writer opens one section at a time through the contents list below.
words-budget: 32768
lines-budget: 2048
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

From school year 2027, Protheus registers a B2C school as 2 or 3 contracts: a Venda (SALES), a Remessa (SHIPMENT, what ships to the school) and an optional Bonificado (BONUS, the courtesy contract). Today the Integrator merges only the Venda and the Bonificado, keeps the first line of each SKU and never reads the Remessa items. The Backoffice (BKO) Early Shipment feature needs all three contracts to build its remessa orders.

The Integrator must return one merged SALES agreement per B2C school and year for ALFA, BETA and GAMA, carrying the Venda's id and classifying each SKU by `isBonification` and `targetUser`. Invalid registrations must be rejected loudly, with an error the business can act on, and never turned into wrong quantities. This removes the pain behind about 16,000 manual remessa orders in 2026, and supply problems are about 30% of ALFA and BETA support tickets.

Behavior stays unchanged for school years 2026 and earlier, for B2B before 2027 and for any caller that does not opt in, except three changes that ship regardless of opt-in: the error policy, the ALFA B2C SKU flow aligned to BETA and GAMA, and GAMA hub consumption of B2C events. A request opts in with `contractMerge2=true`. Each brand is enabled in its own deploy, ALFA first, then BETA, then GAMA.

Success is a shadow test over all 2027 agreements of every CRM Account whose ContractedBrands has ALFA, BETA or GAMA, validated by the BKO team and the Meu Acme B2C (Vela) team. A brand is enabled only when its shadow report is clean, every remaining rejection is confirmed as a real registration error with a named owner, and BKO has validated the result on stage. The delivery to stage is on 2026-10-07, and if it slips, operations keeps creating remessa orders manually per school.

Prod check after deploy: no

---
## Glossary

- **Algorithm selection** uses the original algorithm for older contracts and requests outside the rollout. From contract year 2027, the merge runs when a request supplies `contractMerge2=true` or the brand is enabled.

- **Backoffice (BKO)** reads agreements for Early Shipment.

- **Bonificado (BONUS)** lists courtesy items.

- **Bonified** means free of charge.

- **CNPJ** is the Brazilian company registration number that identifies the school.

- **Contract set** groups one Venda, one Remessa and an optional Bonificado by CNPJ, year and business model for a business-to-consumer (B2C) school. A business-to-business (B2B) Venda is translated on its own.

- **Grade** groups kit-level and standalone items for the agreement listing.

- **Integrator** reads the contracts and serves the SALES agreement. Protheus webhooks tell the Integrator to process a contract change.

- **OMS** is the order management system that receives agreement events on unfiltered queues.

- **Protheus** is the enterprise resource planning system that holds contracts for ALFA, BETA and GAMA. GAMA exposes those contracts through the hub.

- **Registration error** means the contract data violates a business rule for the agreement.

- **Remessa (SHIPMENT)** lists what ships to the school.

- **SKU** means stock-keeping unit and identifies an item or kit.

- **Supplementary items** are learning boosters. With supplementary validation off, placement classifies them. With it on, supplementary bonified items belong in the Venda and standard bonified items belong in the Bonificado.

- **Unpacking** expands eligible kits into their child items after the grade is calculated.

- **Venda (SALES)** names the sale.

## Evidence and working notes (not exhaustive)

The research behind this spec lives untracked in the working directory, in `proj-791-evidence/` and `proj-791-scratchpad/`. The list below names only the most useful entry points and is not exhaustive: search both folders (`grep -rn`) for anything it does not list.

- `proj-791-evidence/README.md`: the spike's answer and an index of the evidence folders, with how each was collected.
- `proj-791-evidence/merge-simulation/`: the BETA production 2027 Remessa vs Venda and Bonificado comparison, and the offline replay of each merge alternative.
- `proj-791-evidence/protheus-prod-alfa/`: Protheus ALFA production reads for contract year 2027.
- `proj-791-evidence/protheus-prod-same-type-sweep/`: same-type, same-business-model duplicate contracts in ALFA and BETA production.
- `proj-791-evidence/gama-hub-linked-contracts/`: whether the ALFA/BETA contract-discovery calls find linked contracts on Protheus GAMA.
- `proj-791-evidence/merge-warn-count/REPORT.md`: production counts of SKUs with more than one sellable or bonused line.
- `proj-791-scratchpad/notes.md`: findings, decisions and rejected approaches, under fixed headings.
- `proj-791-scratchpad/session-scratchpad/brainstorm-why-brief.md`: the problem-space brief this spec was written from.
- `proj-791-scratchpad/lld-facts.md`: code facts behind the LLD (entry points, feature flags, cache, logs, tests), with file:line references.
- `proj-791-evidence/raw-bodies-contact-data/` holds unredacted school contact data; keep it out of any upload or commit.

---
## Background and Context

From school year 2027, Protheus registers a B2C school as 2 or 3 contracts: Venda (SALES), Remessa (SHIPMENT, what ships to the school) and an optional Bonificado (BONUS, the courtesy contract).

Today the Integrator merges only Venda and Bonificado, keeps the first line of each SKU, and never reads the Remessa items.

The primary consumer is the Backoffice (BKO) "Early Shipment" feature (the Backoffice "Early Shipment B2C" PRD).

- BKO reads one SALES agreement per B2C school and splits the shipment into three order groups by each SKU's `isBonification` and `targetUser`.

- The three groups are student standard, student courtesy, and professor/coordinator.

- Pain removed: about 16,000 manual remessa orders in 2026, and supply problems are about 30% of ALFA/BETA support tickets.

- Remessa generation starts in October 2026; the business deadline is 2026-10-19.

The Integrator must therefore return one SALES agreement per B2C school and year, carrying the Venda's id and merging the 2-3 contracts, for the Protheus brands ALFA, BETA and GAMA.

BKO blocks or flags a CSV line when a school's SALES SKUs lack data, so a 422 from the SKU endpoints blocks that school's remessa.

Invalid registrations must therefore be rejected loudly and actionably, never turned into wrong quantities.

PRD calculation, for context only (not Integrator work): the CSV percentage applies to student standard SKUs only; student courtesy, professor and coordinator go in full.

### Scope split

- P1 (first phase): ALFA end to end (listing, SKU GETs, events, orders reading the same use cases, error policy, shadow test, enablement).

- P2 (second phase): BETA, same shape as P1.

- P3 (third phase): GAMA, including GAMA contract linking and GAMA B2C hub consumption.

- Today the GAMA hub sync discards non-B2B events as terminal; it must consume B2C and B2B agreements and webhooks for every year, with 2026 on today's rules.

### Out of scope

- Any feature or change in the Backoffice or another external system (Protheus, the GAMA and BETA hubs, the Meu Acme Stores, Lojix, OMS, WMS).

  - What the Integrator rollout waits on is listed as a dependency.

- Kit unpacking: the merge runs on contract codes before any unpacking, and two unpack paths read the merged result.

  - The v1 SKU routes keep unpacking under today's brand flags or `forceProductUnpacking`.

  - The v2 SKU routes always explode kits into `offers[]` (ADR 29 in `docs/adrs/`).

  - Retiring the v1 unpacking belongs to ADR 29, outside this spec.

- Feeding the merged agreement into the v2 product event `SalesAgreementProductChangedV2`, which PROJ-1157 creates: a follow-up that blocks nothing, brand enablement included.

  - Orders keep their own kit explosion until they read v2 (ADR 29).

- DELTA and SAP One B2B orders; complementary SKUs (a later PRD); SHIPMENT/BONUS as separate consumer sources.

- Per-SKU partial success (returning only valid SKUs) and per-SKU entries in `dataQualityErrors` on the v1 routes and the agreement listing; the user declined both there.

  - The v2 SKU listing does report SKU-level errors per SKU (see "v2 SKU routes (offers)" under Business rules).

- The 2026 duplicate-lines question (duplicate lines inside one contract), which stays open with Protheus.

- Listing 2026 contracts with a blank business model in `dataQualityErrors`: today's B2C filter keeps dropping them silently, because this spec leaves 2026 output unchanged.

- A Protheus `relatedAgreements` field, for ALFA, BETA and GAMA alike, and an GAMA-only flag.

- A "BKO sees Escola and Cortesia separately" view, `sourceLines`, and a per-CNPJ release gate; all dropped.

- Implementing the error-callback reprocess endpoint, today a stub returning a fixed 202. This spec only requires that business-error payloads stay persisted for a future reprocess.

  - The same team implements it in a later initiative.

### Date and Plan B

- BKO Early Shipment is the tie-breaker over "2.0 architecture purity" and over "data quality cleanup".

- Deliver to stage on 2026-10-07, run internal tests until 2026-10-12, then one week with the business teams (to 2026-10-19). This supersedes an earlier stage target of 2026-10-05.

- Plan B if the date slips: operations keeps creating remessa orders manually per school.

### Business rules

Scope: year >= 2027, brands ALFA, BETA, GAMA (COORDINATOR SKUs follow the same rules in all three brands; business reports no GAMA coordinator SKUs today, but GAMA handles them exactly as ALFA and BETA do).

Year 2026 and earlier is unchanged, and so is any caller that does not send `contractMerge2=true` until its brand is enabled.

The year cut (2027 and later use the v2 algorithm) is a permanent rule, not a rollout artifact.

#### Flow

The same rules run on `GET /v1/schools/:docNumber/sales-agreements`, `GET .../sales-agreements/:id/skus` and `GET .../skus/:sku`, and, once a brand is enabled, on its sync consumer; only the way the result is returned differs.

```mermaid
flowchart TD
  req(["GET /sales-agreements, GET /:id/skus or GET /:id/skus/:sku"]):::start
  optin{"contractMerge2=true,<br/>or brand enabled?"}
  year{"Contract year<br/>2027 or later?"}
  v1["v1 algorithm: today's output, unchanged"]
  mand{"Mandatory fields present?<br/><br/>contract id, lines list,<br/>and each line's SKU code, quantities and price"}
  model{"Business model<br/>of the contract?"}
  b2bType{"B2B contract type?"}
  b2bOut["B2B: the Venda alone, translated<br/><br/>no linking, no merge<br/>sold teacher, coordinator, other: accepted, warning logged"]
  link["B2C: link Venda, Remessa and optional Bonificado by CNPJ, year and business model"]
  asm["Check contract counts, modeloNegocio and tipoContrato"]
  asm2["Require Venda ID on SKU reads and verify student quantities in the Remessa"]
  place["Check student SKU placement and supplementary classification"]
  place2["Check teacher, coordinator and other SKUs<br/><br/>only in the Remessa, where every one is bonified"]
  sku["Check targetUser and matching price and fields on repeated SKU lines"]
  ok["Agreement accepted<br/>Sum repeated lines and derive grades before unpacking"]
  rej["Whole agreement rejected<br/>as a registration error"]

  req --> optin
  optin -->|"no"| v1
  optin -->|"yes"| year
  year -->|"no"| v1
  year -->|"yes"| mand
  mand -->|"no: stop here"| rej
  mand -->|"yes"| model
  model -->|"B2B"| b2bType
  b2bType -->|"BONUS or SHIPMENT"| rej
  b2bType -->|"Venda"| b2bOut
  b2bOut --> sku
  model -->|"B2C or blank"| link
  link --> asm
  asm -->|"pass"| asm2
  asm2 -->|"pass"| place
  place -->|"pass"| place2
  place2 -->|"pass"| sku
  sku -->|"pass"| ok
  asm -->|"fail"| rej
  asm2 -->|"fail"| rej
  place -->|"fail"| rej
  place2 -->|"fail"| rej
  sku -->|"fail"| rej

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

The [Assembly](#assembly) and [SKU classification](#sku-classification) sections explain the validation and merge rules.

What each caller returns for each result:

| Result | Listing GET | SKU GETs | Sync consumer (brand enabled) |
|---|---|---|---|
| Accepted | Agreement listed | SKUs returned | Publishes `SalesAgreementUpserted` and `SalesAgreementProductChanged` |
| Rejected | `dataQualityErrors=true`: 1 `errors[]` entry; else 200, brand in `X-Failed-Brands` | v1: 422 listing every violation; v2: per the v2 error-level table | No events; error callback, message deleted, no DLQ |
| Related-contract fetch fails (B2C) | No retry; `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` on the Venda's id | v1: default retry, then today's Protheus-failure status; v2 listing: no retry, then 422; v2 detail: default retry, then 422 | Retried, then DLQ, no callback |

#### Assembly

- **Linking** [B2C only]: contracts of one school link by CNPJ + year + business model, identically for ALFA, BETA and GAMA (GAMA uses a list lookup, no flag).

  - A B2B contract never joins a B2C agreement, and a B2C contract never joins a B2B one.

  - A school with B2C contracts for two years (2027 and 2028) gets one set per year, so each year is its own agreement.

- **B2B** [B2B only]: each B2B Venda is its own SALES agreement, no merge and no pair search; a 100%-bonified B2B school also arrives as a Venda with all items bonified.

- **B2B BONUS or SHIPMENT** [B2B only]: a B2B contract of these types is a registration error.

  - Queried on `GET /v1/schools/:docNumber/sales-agreements/:id/skus` (and `/skus/:sku`) with that contract's id, it returns 422 with a data-quality message.

- **B2C composition** [B2C only]: exactly 1 Venda and 1 Remessa, Bonificado optional; a missing Venda or Remessa rejects the whole agreement.

- **Duplicate contracts** [B2C only]: two or more contracts of one type for the same school, year and business model reject the B2C agreement, since the Integrator cannot know which to merge.

- **Blank fields** [B2C only]: a blank `modeloNegocio` or `tipoContrato` on a 2027 contract rejects the school-year B2C agreement with its own error code.

- **No status filter** [B2C only]: the Protheus contract payload carries no status field (checked on ALFA, BETA and the GAMA hub), so the Integrator cannot filter on status.

  - The shadow test surfaces it: a cancelled or closed contract next to an active one shows up as a duplicate-contract rejection.

- **Presence and quantity check** [B2C only]: every Venda student SKU (sold and bonified) must be in the Remessa with at least its Venda quantity.
  - Otherwise the whole agreement is rejected on the v1 routes, events and orders; on the v2 SKU routes only that SKU is dropped (see the v2 error-level table).

  - Both are compared on contract codes before kit unpacking, after summing repeated lines within each contract; the Venda quantity is the SKU's sold plus bonified quantity in the Venda.

- **Remessa otherwise ignored** [B2C only]: a Remessa quantity above the Venda quantity and extra student SKUs in the Remessa are ignored; Remessa student lines are never classified as sold or bonified.

- **Output** [B2C only]: 1 SALES agreement with the Venda's legacy id, every field from the Venda except `contractedSegmentsAndGrades`.

- **Grades** [B2C and B2B (2027+)]: derived from the agreement's final SKUs, with the same algorithm for ALFA, BETA and GAMA.

  - The rule is the same whether those SKUs came from one contract or were merged from several.

  - Grades count kit-level SKUs and standalone SKUs with no kit parent, before any kit is unpacked; kit children never count.

  - On the 2027+ path, every grade's `bonused[]` always carries four entries, STUDENT, TEACHER, COORDINATOR and OTHER, each set to 0 when no SKU of that `targetUser` in the grade is bonified.

  - `bonused` is never absent from a grade, because OpenAPI requires the field.

  - Today ALFA and BETA add only STUDENT 0 from their mapper, and GAMA lists only values above 0; on the 2027+ path all three gain the zero entries.

  - 2026 output stays as today.

  - On the 2027+ path, a grade code repeated within one segment of the Venda yields one grade whose student count is the sum of the repeated entries.

    - Example: an GAMA 2026 Venda listed grade 11 twice, with 45 and 8 students; the 2027+ path reports 53.

    - 2026 output stays as today, which keeps one entry.

- **Direct query** [B2C only]: a query by the legacy id of a B2C BONUS or SHIPMENT contract is rejected; 2.0 consumers query by the Venda's id.

#### SKU classification

- **Sold versus bonified** [B2C and B2B (2027+)]: Protheus `isSellable` is read only in the Venda; every Bonificado line, and every Remessa teacher, coordinator or other line, is bonified whatever `isSellable` says.

- **`isSellable` outside the Venda** [B2C only]: ignored; Protheus sends it unreliably there (12 of 20 ALFA 2027 schools have courtesy lines with `isSellable=true`).

  - Trade-off: a Bonificado student line or a Remessa teacher, coordinator or other line that Protheus marks as sold is not detected as a registration error; it is returned as bonified.

- **Student sold SKU** [B2C only]: comes only from the Venda.

- **Student bonified placement** [B2C only]: the class of a bonified student SKU (supplementary booster or standard) follows the feature flag `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` (new; it does not exist today).

  - The flag is global (not per brand) and off by default in every environment.

  - Only the v2 algorithm's B2C 2027+ merge reads it; the v1 algorithm, 2026 and earlier, and B2B are untouched.

  - It is read at process startup, so a flip needs a Parameter Store apply, a restart, the cache TTL and a replay.

  - Flag off (default): the class comes from where the student SKU is bonused.

    - A SKU bonused in the Venda is supplementary (`isSupplementary=true`).

    - A SKU bonused in the Bonificado is standard (`isSupplementary=false`).

    - A SKU bonused in neither keeps the value Protheus sent.

    - The output `isSupplementary` is that inferred value, and the misplaced-SKU validation does not run.

    - A student SKU bonused in both the Venda and the Bonificado rejects the agreement with `AGREEMENT_SKU_LINES_CONFLICT`, since the placement would give it two classes.

  - Flag on: `isSupplementary` is trusted as sent.

    - A supplementary SKU may be bonified only in the Venda, and a standard SKU only in the Bonificado.

    - A bonified student SKU in the wrong contract rejects the agreement with `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` on the v1 routes, events and orders; on the v2 SKU routes it drops only that SKU.

    - Still checked in the Bonificado, because placement reads `isSupplementary`, not `isSellable`.

- **No cross-contract sum** [B2C only]: bonified student SKUs are not merged across contracts; placement is inferred (flag off) or validated (flag on), not summed.

- **Sold plus bonified standard SKU** [B2C only]: sold in the Venda and bonified in the Bonificado becomes 1 SKU, quantities kept apart, sold price, `isBonification=false`.

- **Supplementary** [ALFA, BETA and GAMA, all years]: comes from Protheus `isSupplementary`, trusted as sent and output as sent on the Integrator SKU, `false` when Protheus sends none.

  - It is never inferred from placement, except on the v2 algorithm's B2C 2027+ path with the flag off (see "Student bonified placement").

  - The output applies to every contract year, with or without `contractMerge2`; only the flag-off inference and the flag-on placement check belong to the v2 algorithm's B2C 2027+ path.

- **Professor, Coordinator, Other** [B2C only]: come only from the Remessa, always bonified.
  - Any of them in the Venda (sold or bonified) or in the Bonificado rejects the agreement on the v1 routes, events and orders.

  - On the v2 SKU routes it drops only that SKU (see the v2 error-level table).

  - Such a SKU is returned with sold quantity 0, and with `bonused` equal to its Remessa quantity, the shape teacher kits already have in 2026 Vendas.

- **Professor, Coordinator, Other in a B2B Venda** [B2B only]: sold or bonified as `isSellable` says; a sold one is accepted and a warning is logged.

- **`targetUser`** [B2C and B2B (2027+)]: outside STUDENT, TEACHER, COORDINATOR, OTHER, or blank, rejects the agreement on the v1 routes, events and orders.
  - There it is checked right after the fetch, with the mandatory fields, because the duplicate merge and the B2C merge decide by it.

  - On the v2 SKU routes it drops only that SKU, and the later rules keep running for the other SKUs (see the v2 error-level table).

- **Duplicates inside one contract** [B2C and B2B (2027+)]: a repeated SKU is merged, quantities summed, sold with sold and bonified with bonified, never into each other.

- **Duplicate conflict** [B2C and B2B (2027+)]: a difference in one of these fields rejects the agreement on the v1 routes, events and orders, also for B2B 2027.
  - On the v2 SKU routes it drops only that SKU.
  - Fields: price, discount, targetUser, grade, discipline, volume, usage period, type or digital field.
  - 2026 keeps "first line wins".

- **Price** [B2C and B2B (2027+)]: every returned SKU has one; the sold price wins when part is sold and part bonified, and a bonified-only SKU is priced from its source contract.

- **`sku.isBonification`** [all years]: true only if ALL items are bonified, otherwise false, and OpenAPI must say so.
  - Output `isSellable` stays deprecated.
  - `isBonification` stays a validated field under the existing bonification feature flag.
  - ALFA and BETA 2026 output does not change: only the description does, since they already return true only for a SKU with no sold line.

  - GAMA sets it from the Hub's `isSellable`, which does not deliver this rule.
    - GAMA is fixed to compute it like ALFA and BETA, for every year and regardless of `contractMerge2`.
    - This is its own task and does not block enablement.

- **Grade minimum** [B2C and B2B (2027+)]: OpenAPI `estimatedStudentCount` minimum becomes 0 for every grade, matching AsyncAPI, because teacher-only grades fail validation on stage today (OpenAPI validation is on there).

#### Rejection and errors

- **Granularity** [B2C and B2B (2027+)]: on the agreement listing and the v1 SKU routes, any rejected SKU rejects the whole agreement, since grades depend on SKUs.

  - There is no SKU-level reject there; the v2 SKU routes split errors by level instead (see "v2 SKU routes (offers)" below).

- **Listing with `dataQualityErrors=true`** [B2C and B2B (2027+)]: the agreement is omitted from `successes`, appears in `errors[]`, and `totalErrors` counts it.

- **Listing without that parameter** [B2C and B2B (2027+)]: status 200 and the brand goes to header `X-Failed-Brands`, because legacy mode has no per-agreement isolation.

- **Error identity** [B2C and B2B (2027+)]: 1 `errors[]` entry per rejected agreement with the Venda's id; with no Venda, 1 per orphan Remessa or Bonificado; with 2 Vendas, 1 per Venda.

- **SKU-caused reject** [B2C and B2B (2027+)]: 1 entry, one `errorCode` per broken rule, and a `solutionMsg` listing every SKU and rule.
  - Codes and messages are English and name the contracts and SKUs.

- **SKU GETs** [B2C and B2B (2027+)]: the v1 `/skus` and `/skus/{sku}` on a rejected agreement return 422 listing all violations.

- **Rejection codes** [B2C and B2B (2027+)]: each rejection rule returns its own `errorCode`, in upper snake case with the `AGREEMENT_` prefix like today's listing codes.

| Rule | errorCode |
|---|---|
| B2B contract of type BONUS or SHIPMENT | `AGREEMENT_B2B_NOT_SALES` |
| B2C direct query by a Remessa or Bonificado legacy id | `AGREEMENT_NOT_SALES_LEGACY_ID` |
| Missing Venda or Remessa | `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` |
| 2 or more contracts of the same type | `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR` |
| Blank `modeloNegocio` or `tipoContrato` | `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` |
| Venda student SKU missing from the Remessa | `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED` |
| Remessa quantity below the Venda quantity | `AGREEMENT_B2C_SHIPMENT_QUANTITY_BELOW_SALES` |
| Bonified student SKU in the wrong contract (flag on) | `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` |
| Teacher, coordinator or other SKU outside the Remessa | `AGREEMENT_B2C_STAFF_SKU_OUTSIDE_SHIPMENT` |
| Invalid or blank `targetUser` | `AGREEMENT_INVALID_TARGET_USER` |
| Repeated lines of one SKU that conflict; with the flag off, a student SKU bonused in both the Venda and the Bonificado; on the v1 routes only, a grade clash (a standalone SKU sold in the Venda with one grade and bonified in the Bonificado with another), which gives 2 offers on the v2 SKU routes | `AGREEMENT_SKU_LINES_CONFLICT` |
| Missing or malformed contract year | `AGREEMENT_INVALID_YEAR` |
| Contracts of one year that form no agreement, with no other rule naming why | `AGREEMENT_UNRESOLVED_CONTRACT_SET` |
| Missing mandatory field right after the fetch: contract id, lines list, or a line's SKU code, quantities or price (new) | `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` |
| Related-contract or Venda own-items fetch timeout or 5xx | `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` (reused) |
| Related-contract fetch, any other failure | `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` |
| Venda own-items fetch, any other failure (B2C and B2B) | `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED` |

- **422 body** [B2C and B2B (2027+)]: the 422 body of the v1 `/skus` and `/skus/{sku}` is the listing's `errors[]` entry plus a `message`.
  - The v2 SKU routes reuse it for agreement-level codes only.

  - Shape: `{message, id, brandSlug, dataQualityErrors: [{errorCode, solutionMsg}]}`.
  - `id` is the Venda's legacy id.

  - The OpenAPI declares it as that entry schema composed with `message`.

- **422 on the v1 `/skus`** [B2C and B2B (2027+)]: the OpenAPI already declares it with the `SalesAgreementRejected` body.
  - The API Gateway response mapping already maps it, so a core 422 reaches callers as 422; `/skus/{sku}` already maps 422 too.

- **Missing or malformed contract year** [B2C and B2B]: on the 2027+ path, a contract whose year (`anoCompetencia`) is missing or not a valid year cannot be placed on either path.

  - The agreement is rejected as a registration error with `AGREEMENT_INVALID_YEAR`.

  - Falling back to today's output would silently drop that contract's teacher and coordinator SKUs.

  - It applies only under `contractMerge2=true` or on an enabled brand, like every other 2027+ rule.

- **Missing mandatory Protheus field** [B2C and B2B (2027+)]: every field the merge depends on is checked right after the fetch, before any later rule runs.

  - The checked fields are the contract id, the lines list, and each line's SKU code, quantities and price.

  - On the v1 routes, events and orders, the same first stop also rejects a blank or out-of-range `targetUser`, with `AGREEMENT_INVALID_TARGET_USER`.

  - On the v2 SKU routes that `targetUser` code is SKU-level instead: it drops only that SKU, and the later rules keep running for the others.

  - A missing one rejects the agreement with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`, naming the contract and the field, and no later rule runs.

    - On the v1 routes, events and orders, it is a whole-agreement rejection like every other code.

    - On both v2 SKU routes, it answers 422 with the `SalesAgreementRejected` body, as an agreement-level code.

  - Why first: the later rules cannot reason about a contract with no id or a line with no SKU code, and failing at the fetch points straight at the Protheus data.

- **Related-contract fetch failure on the listing** [B2C only]: no retry (the caller owns retry); a timeout or 5xx reuses `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` on the Venda's id; other causes get `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED`.

- **Venda own-items fetch failure on the listing** [B2C and B2B]: same timeout and 5xx codes; other causes get `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED`.
  - It fails only that year's B2C entry or that one B2B Venda, never the whole listing.

- **Same failure on the v1 `/skus`** [B2C only]: keeps its default retry and, if it still fails, returns the status it returns today for a Protheus failure.

- **Same failure on the v2 SKU routes** [B2C and B2B (2027+)]: with the merge active, both v2 routes answer 422 with the fetch-failure code.
  - It is an agreement-level error; "Retry on v2" names the retry each route keeps.

#### Events and error policy

- **Rejected agreement** [B2C and B2B (2027+)]: publishes no `SalesAgreementUpserted` and no `SalesAgreementProductChanged`; the last good state stays downstream and a callback alerts.

- **Event content** [B2C and B2B (2027+)]: events carry all `targetUser` types with no Integrator-side filter.

- **Webhooks** [B2C only]: the ALFA/BETA webhook on a Remessa or Bonificado keeps re-resolving to the B2C Venda and publishing for it.

- **Technical error** [B2C and B2B (2027+)]: for this initiative's technical errors (the related-contract fetch failure in the sync consumers), retried, then DLQ, no error callback.

  - Technical errors that already publish a callback today (BETA and GAMA hub sync, Vela and Lojix order flows) keep it.

- **Business (registration) error** [B2C and B2B (2027+)]: publishes an error callback, is not sent to the DLQ, the message is deleted, and the payload stays persisted for a future reprocess.

- **Callback classification** [B2C and B2B (2027+)]: every rejection this initiative adds reaches the error-callback pipeline as one error type, classified as `integrator_sales_agreement_rejected`, a business issue.

  - The rejection's errorCodes and `solutionMsg` travel in the callback's error message.

  - Why: one classifier instead of one per code, and a new rule needs no new classifier; an unclassified error would land as an unknown error.

- **Retry budget** [B2C and B2B (2027+)]: the sync and order queues keep the shared default of 2 receives (1 delivery plus 1 retry) before the DLQ.

  - DLQ messages are kept 14 days.

- **Business-error delete** [B2C and B2B (2027+)]: the consumer deletes a message only for an error marked non-retryable, so every rejection this initiative adds is a non-retryable error.

  - An error that is not of the shared custom-error base type is always retried.

  - So the order flows surface a rejection through a new non-retryable error, never through today's not-found errors.

- **Payload persistence** [B2C and B2B (2027+)]: the business-error payload is persisted by the error-callback pipeline, which stores the callback's request body in the error-callbacks table.

  - There is no other store.

- **Callback publish failure** [B2C and B2B (2027+)]: publishing an error callback today logs and swallows its own failure.

  - This initiative keeps that best-effort behavior: a failed publish never changes the message's fate, so a rejected message is still deleted.

- **ALFA B2C callbacks** [B2C only]: the ALFA B2C agreement sync publishes no error callback today, and its SKU sync swallows errors and publishes under the DELTA flow code.

  - Both gain a ALFA B2C flow code of their own and match BETA and GAMA.

  - The `dataQualityErrors` listing shows both error kinds alike.

- **Policy reach** [B2C and B2B (2027+)]: ALFA, BETA and GAMA sync consumers in every year, plus order flows, for this initiative's errors only; other order errors keep today's routing.

#### v2 SKU routes (offers)

Both v2 SKU routes accept `contractMerge2` exactly as v1 does and build their offers from the merged agreement. Agreement-level errors answer 422 on both routes, while a SKU-level error drops only that SKU from the listing.

The v2 routes come from ADR 29 in `docs/adrs/`: the listing `GET /v2/schools/{docNumber}/sales-agreements/{id}/skus` and the detail `GET /v2/schools/{docNumber}/sales-agreements/{id}/skus/{sku}`. Today they ignore `contractMerge2` and are deployed in Stage for ALFA, BETA and GAMA; ALFA and BETA read the v1 sibling-contract fetch, while GAMA reads only the queried agreement, with no sibling fetch.

- **Delivery** [B2C and B2B (2027+)]: a new PR on top of the stack adds the merge to both v2 routes.

- **`contractMerge2` on v2** [B2C and B2B (2027+)]: both v2 routes take the optional boolean `contractMerge2`, and an absent value means false, as on v1.
  - After a brand's enablement, a 2027+ request without it also gets the v2 algorithm, as on v1.

- **Non-Venda id on v2** [B2C only]: with `contractMerge2=true`, a query by a Remessa or Bonificado legacy id answers 422 with `AGREEMENT_NOT_SALES_LEGACY_ID` on both v2 routes.
  - Without it, the v2 routes keep accepting that id as today.

- **Retry on v2** [B2C and B2B (2027+)]: the merged v2 listing keeps skipping the ERP retry (`disableRetry`), and the v2 detail keeps today's retry.
  - A fetch that still fails answers 422 on both routes: the listing at once, the detail after its retries.

  - Known limitation: both v2 GETs are cached, so a 422 from a fetch failure is cached like any rejection, until the TTL ends (prod 900 s, stage 300 s).

  - A client retry inside the TTL gets the same 422, and a retry after the TTL reaches core again.

- **Offers input** [B2C and B2B (2027+)]: with the merge active, the merged reader feeds `buildSkuOffersV2`.
  - It passes the kit-level and standalone merged SKUs with `isShrinked` kept, plus the nested children of each kit.

  - `salesContractLegacyId` is the Venda's legacy id, so a Bonificado origin uses the Venda's offerId (ADR 29 section B).

  - The offerId stays `<sales contract legacyId>:<gradeCode>:<targetUser>:<product legacyId>`; its last segment is the product's legacy id, not its `sku`.

  - On GAMA, entries sharing a `sku` under distinct legacy ids (a child listed once per kit) give one offer, with the first listed entry's legacy id.

- **GAMA offers** [B2C only]: the GAMA v2 routes have no sibling fetch; with `contractMerge2` they read the merged agreement, so every GAMA offerId carries the Venda's legacy id.

- **Kits** [B2C and B2B (2027+)]: the v2 routes always explode kits into `offers[]`, one per sales contract, grade and targetUser, whatever the brand's unpacking flags.

- **SKU-level error on a kit** [B2C and B2B (2027+)]: a SKU-level code on a kit line drops the kit the way `buildSkuOffersV2` drops a kit that fails to explode.
  - The kit and each of its non-shrinked children get their own `data.errors` entry carrying the kit's code, and the v2 detail of each answers 400.

  - None of that kit's exploded children becomes an offer through the kit.

  - A non-shrinked child of that kit is dropped too, even when it is also sold as a standalone line.

  - A shrinked child gets no entry, and when it is also sold as a standalone line it keeps its own offer.

  - Why: it reuses main's shape for a failed kit (`toKitUnpackingErrors` in `core/src/modules/sales-agreements/shared/use-cases/base-get-skus-v2-from-sales-agreement.use-case.ts`), so the merged path adds no new behavior.

- **Precedence** [B2C and B2B (2027+)]: the merge rules run first, on the contract lines; a SKU they drop never reaches `buildSkuOffersV2`.
  - The existing v2 codes (`OFFER_CONFLICT_*`, `KIT_UNPACKING_*`, `MALFORMED_SKU_*`) and the existing v2 aborts apply unchanged to the surviving SKUs.

- **Sold and bonified with one key** [B2C and B2B (2027+)]: a SKU sold in the Venda and bonified in the Bonificado with the same SKU, grade and targetUser yields 1 offer.
  - The offer takes the sold quantity and price, and the bonified amount goes to `bonused` (ADR 29 section C case 3).

- **Grade clash** [B2C and B2B (2027+)]: a standalone SKU sold in the Venda with grade X and bonified in the Bonificado with grade Y.
  - The v2 SKU routes do not reject it: it becomes 2 offers, one per contract origin, the Venda's offer first (ADR 29 section C case 1).

  - On the v1 routes it keeps rejecting with `AGREEMENT_SKU_LINES_CONFLICT`.

  - A grade clash is always between the two contracts; repeated lines of one SKU that conflict inside one contract stay a SKU-level `AGREEMENT_SKU_LINES_CONFLICT` on v2.

  - With `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on, the 2 offers still form, and the SKU's `isSupplementary` is the Protheus value, `false` when blank.

  - `isSupplementary` sits on the SKU row, not on each offer, so both offers share one value.

  - When the two lines differ, the SKU row takes the Venda line's value, since `buildSkuOffersV2` keeps the product data of the first listed entry and the Venda's line is listed first.

- **Discipline clash and student SKU bonified in both** [B2C and B2B (2027+)]: both stay rejections on v2, at SKU level, with `AGREEMENT_SKU_LINES_CONFLICT`.
  - Each becomes one `data.errors` entry on the v2 listing and a 400 on that SKU's v2 detail; ADR 29's offer rules do not replace them.

- **Agreement-level error** [B2C and B2B (2027+)]: a code about the contract set or the whole agreement answers 422 on both v2 routes.
  - The body is the v1 `SalesAgreementRejected` body: `{message, id, brandSlug, dataQualityErrors: [{errorCode, solutionMsg}]}`.

- **SKU-level error** [B2C and B2B (2027+)]: a code tied to one SKU becomes one `data.errors` entry for that SKU on the v2 listing.
  - The entry reuses today's v2 entry shape, `{sku, offerId?, dataQualityErrors: [{errorCode, solutionMsg}]}`, with the `AGREEMENT_*` code.

  - `AGREEMENT_INVALID_TARGET_USER` is SKU-level here too: it drops only that SKU, and the later rules keep running for the other SKUs.
  - That SKU leaves `successes`, the valid SKUs stay, and the listing still answers 200.

  - The v2 detail of that SKU answers 400.

- **Error levels** [B2C and B2B (2027+)]: every errorCode of "Rejection and errors" has one level on the v2 routes.

| errorCode | Level | v2 listing | v2 detail |
|---|---|---|---|
| `AGREEMENT_B2B_NOT_SALES` | Agreement | 422 | 422 |
| `AGREEMENT_NOT_SALES_LEGACY_ID` | Agreement | 422 | 422 |
| `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` | Agreement | 422 | 422 |
| `AGREEMENT_B2C_DUPLICATE_CONTRACT_TYPE_SAME_YEAR` | Agreement | 422 | 422 |
| `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` | Agreement | 422 | 422 |
| `AGREEMENT_INVALID_YEAR` | Agreement | 422 | 422 |
| `AGREEMENT_UNRESOLVED_CONTRACT_SET` | Agreement | 422 | 422 |
| `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED` | Agreement | 422 | 422 |
| `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` | Agreement | 422 | 422 |
| `ERP_TIMEOUT_ERROR`, `ERP_SERVER_INTERNAL_ERROR` | Agreement | 422 | 422 |
| `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` | Agreement | 422 | 422 |
| `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_B2C_SHIPMENT_QUANTITY_BELOW_SALES` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_B2C_STAFF_SKU_OUTSIDE_SHIPMENT` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_INVALID_TARGET_USER` | SKU | `data.errors` entry | 400 |
| `AGREEMENT_SKU_LINES_CONFLICT`, every lines conflict but a grade clash (v1-only; 2 offers on v2) | SKU | `data.errors` entry | 400 |

- **Mandatory-field and fetch-failure statuses** [B2C and B2B (2027+)]: with the merge active, the mandatory-field code and the 4 fetch-failure codes answer 422 on both v2 routes.
  - They are agreement-level: the mandatory-field code names a contract and a field, and a line with no SKU code has no SKU to carry an entry.

  - Why 422 on a fetch failure: the client can retry, and on the GET that is the better UX there is so far.

  - The event side of the Integrator reads the same data and stays unchanged: a timeout there is a technical-error, retried and later redriven from the DLQ.

  - On the v1 `/skus`, a related-contract fetch failure keeps returning today's Protheus-failure status, not 422.

- **v1 unpacking** [B2C and B2B (2027+)]: the v1 SKU routes keep unpacking the merged result under the brand flags or `forceProductUnpacking`, until ADR 29 retires the v1 unpacking.

- **Logging on v2** [B2C and B2B (2027+)]: the one-info-line rule with `transactionId`, `cnpj` and `agreementId` covers only the listing and the v1 SKU routes.
  - The v2 SKU routes keep their existing log keys (`schoolDocNumber`, `salesAgreementId`, `brandSlug`) and their existing info lines.

  - Those are 2 info lines on the v2 listing (start and success) and 1 on the v2 detail (start).

- **Non-Protheus ERP** [B2C and B2B]: a non-Protheus ERP answers on both v2 routes exactly as today, with and without `contractMerge2`: core raises `SalesAgreementSkusV2NotImplementedError` (501).
  - Neither v2 route's API Gateway response mapping has a 501 entry, so that 501 reaches callers as a 500; the gap is pre-existing and out of scope.

---
## Goals and Success Metrics / KPIs

- Goal 1: the Integrator returns one merged SALES agreement per B2C school and year for ALFA, BETA and GAMA, with correct per-SKU classification.

- Goal 2: invalid registrations are rejected loudly with an error the business can act on, instead of silently producing wrong quantities.

- Goal 3: no behavior change for school years 2026 and earlier, for B2B before 2027, or for any caller that does not opt in, except the changes listed below.

  - The error policy for this initiative's errors: technical error retries then goes to the DLQ; business error calls back with no DLQ.

  - The ALFA B2C SKU flow aligned to BETA and GAMA.

  - GAMA hub consumption of B2C events.

  - These ship regardless of opt-in.

- Success metric and flip bar: a shadow test over ALL 2027 agreements of every CRM Account whose ContractedBrands has ALFA, BETA or GAMA.

- The shadow test diff is validated by the BKO team and the Meu Acme B2C (Vela) team.

- Gate to enable a brand has two required parts.

  - The shadow-test report is clean, and every remaining rejection is confirmed as a real registration error with a named owner.

  - BKO validated the result on stage, and Meu Acme B2C is consulted with the report.

- A brand's gate does not wait for Protheus to fill `isSupplementary`: with the flag off (the default), ALFA and BETA pass once the business team (Negócios) fixes the blank contract classification.

  - Turning the flag on waits for Protheus to fill the field in every enabled brand.

- For GAMA, the gate also cannot pass while the hub lists no Remessa.

- Enablement order is ALFA, then BETA, then GAMA, each when its own gate passes, never all at once.

---
## Context Diagram

```mermaid
flowchart LR
  protheus["Protheus ALFA / BETA / GAMA hub<br/>Venda, Remessa, Bonificado"]
  integrator["Integrator<br/>merged SALES agreement"]
  bko["Backoffice<br/>Early Shipment"]
  vela["Meu Acme B2C (Vela)<br/>Store and orders"]
  oms["OMS"]
  b2b["Meu Acme B2B"]
  protheus -->|"contracts, webhooks"| integrator
  integrator -->|"GET with contractMerge2=true"| bko
  integrator -->|"Upserted and ProductChanged events"| vela
  integrator -->|"events, unfiltered queues"| oms
  b2b -->|"may read the agreement GETs, B2B output unchanged"| integrator
  vela -->|"orders read the same use cases"| integrator
```

---
## User Stories

- As a BKO operator, I want one SALES agreement per B2C school with each SKU classified by `isBonification` and `targetUser` so that Early Shipment builds the right order groups.

- As a Protheus data owner on a business team, I want each rejected agreement to name the contract, SKU and broken rule so that I can fix the registration.

- As the Integrator engineer, I want a querystring preview, per-brand enablement and a replay so that I can enable, roll back and republish one brand at a time.

- As a Meu Acme B2C engineer, I want 2026 and non-opted-in behavior unchanged until the shadow-test report is reviewed so that the Store and orders do not break unexpectedly.

---
## Non-Functional and Technical Requirements

### Rollout

- No per-brand feature flag: today's use cases become the v1 algorithm, and the controller picks v1 or v2 algorithm by brand enablement and contract year.

- The v2 algorithm is one base use case with one child per brand, built ALFA first, then BETA, then GAMA.

- The one feature flag, `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED`, enables no brand: it only picks the `isSupplementary` rule of the v2 algorithm's B2C 2027+ merge (see "Student bonified placement").

- Enable each brand in code, one deploy per brand, after its shadow test is clean.

- Configuration is read once at boot, so a flag flip would need apply, restart and cache flush anyway.

- Shadow preview: temporary querystring `contractMerge2=true` on `GET /v1/schools/{CNPJ}/sales-agreements`, `GET .../sales-agreements/{id}/skus` and `GET .../skus/{sku}`; it selects the v2 algorithm, and its name marks that second merge version.

- Only the literal value `true` opts in; `false` or absence means today's output. An empty or other invalid value returns HTTP 400.

- BKO and the shadow test send it; Meu Acme B2C does not; there is no caller allowlist.

- BKO calls the listing with `dataQualityErrors=true`, so a rejected school shows up in `errors[]` instead of being indistinguishable from an absent one.

- Retirement: remove `contractMerge2` two weeks after the last brand is enabled with no rollback; the v2 algorithm then applies to every 2027+ agreement by default.

- The year fork and the v1 algorithm outlive the retirement, since 2026 and earlier always return the v1 algorithm result.

- Rollback: revert the deploy and do not flush the cache; wait for the cache TTL, then replay.

### Scripts (new, TypeScript, in the Integrator repo's `scripts/` folder)

- Three isolated, reusable scripts; the replay and the shadow test chain them.

- They build on `scripts/data-load/sales-agreement-2.0-batch`, which already reads CRM through `SFClient` and the Integrator through `IntegratorHTTPClient`.

- **CNPJs by brand**: given a brand, it queries CRM for every Account whose ContractedBrands includes that brand and outputs their CNPJs.

- **Agreements by CNPJ**: given CNPJs, a `collectionYear` and the query flags, it reads each school's agreements through the Integrator GET at a controlled throughput.
  - The throttle keeps the Protheus calls behind the GET from being overloaded.

  - The concurrency and rate are parameters.

  - A timeout or 5xx on one CNPJ is reported, the other CNPJs continue, and the exit code is non-zero.

- **Fake webhook upsert**: given a brand, a CNPJ, a `collectionYear` and the Venda's contract number, it posts one sales-agreement upsert to that brand's webhook.
  - The ALFA webhook serves ALFA, and the hub webhook serves BETA and GAMA.
  - It throttles too, since the webhook routes have no API Gateway throttling and each event makes the consumer call Protheus.

  - The body carries the contract's current Protheus data, since the ALFA and BETA consumers map the body as received; the plan picks where the script reads it.

  - Dry-run by default, printing the exact requests; it posts only with the post flag, in any environment.

  - The webhook is used instead of the queue because it reaches the same consumers.

  - It also adds the OpenAPI check, the request id for tracing and the per-school message group.

  - It needs only an API key, with no SQS write access.

### Replay

- Chains the scripts for one brand: CNPJs by brand, then agreements by CNPJ for 2027 with `contractMerge2=true&dataQualityErrors=true`, then one fake webhook upsert per agreement.

- It takes agreement ids from both `successes` and `errors[]`, whose id is the Venda's.

- It sends rejected agreements too; each one yields one business error callback, by design, so the business team sees what still blocks.

- Running before the cache TTL ends is an operator-owned step: the runbook says to wait the TTL, and the replay does not check it.

- Used after enabling a brand, to republish all 2027 B2C agreements so downstream state matches the v2 algorithm, and after a rollback.

### Shadow test

- Chains CNPJs by brand and agreements by CNPJ for ALFA, BETA and GAMA.

- It reads all their 2027 agreements with `contractMerge2=true&dataQualityErrors=true`, and without `contractMerge2` for the diff base.

  - This v1 comparison runs without kit unpacking.

- It also reads each agreement's v2 listing `/v2/schools/{docNumber}/sales-agreements/{id}/skus` with and without `contractMerge2`, and reports the offers diff, since v2 is deployed in Stage.

- Each call's HTTP status and duration go into the report, because API Gateway ends a REST request at 29 seconds with a 504 ([API Gateway quotas](https://docs.aws.amazon.com/apigateway/latest/developerguide/limits.html)).

- A 504 with `contractMerge2=true` where the same call without it succeeds is a regression, so the report is not clean.

- A 504 on both calls is listed as a timeout that exists without the merge, and does not block the gate by itself.

- Output: a per-agreement report with success or rejection code, and the ADD/UPDATE/REMOVE counts against the stored snapshot.

- The report also lists every SKU whose student `bonusedQuantity` changes, and every supplementary SKU found in a Bonificado (flag on).

  - With the flag off, it lists the inferred class of each bonified student SKU, for the business team to check.

- Known findings the shadow test must list:

  - GAMA CNPJ 11222333000181 (contracts 000101 and 000102) as a duplicate-contract rejection.

  - 80 ALFA production contracts arrive with a blank `tipoContrato` and a null `modeloNegocio`; any 2027 one rejects its school-year B2C agreement.

- The Backoffice and Meu Acme B2C validate the report, and every remaining rejection has a named business owner.

### Contract and cache

- OpenAPI declares `contractMerge2` and adds it to the API Gateway cache-key parameters and the contract-test query variations; the middleware accepts unknown query params, so it would not otherwise distinguish them.

- OpenAPI also gets `estimatedStudentCount` minimum 0, the `isBonification` "true only if 100% bonified, else false" wording for every year, and the new `errorCode`s and 422 shapes.

- OpenAPI and AsyncAPI describe the grade and SKU `bonused` as counting every `targetUser` for ALFA, BETA and GAMA; today their descriptions name only BETA and ALFA, and DELTA stays student-only.

- OpenAPI declares the SKU `quantity` as the sold quantity only, with minimum 0, optional in the shared SKU schema; this is its own task and does not block enablement.
  - Bonified units are never counted in it, since they are in `bonused`.

  - Its description says ALFA, BETA and GAMA always send it and DELTA omits it.

  - The SKU schema is shared with DELTA, which has no SKU quantity, so `quantity` is optional.

  - The ALFA, BETA and GAMA mappers' unit tests guarantee it is present for those brands.

  - GAMA passes the Hub's value through, so the plan confirms on a real GAMA SKU with sold and bonified units that the Hub sends the sold quantity only.

- OpenAPI declares the SKU `isSupplementary` as a boolean, optional in the shared SKU schema, for every contract year; this is its own task and does not block enablement.

  - Its description says ALFA, BETA and GAMA always send it and DELTA omits it, so an DELTA SKU without it still passes.

  - The schema is shared with DELTA, which has no supplementary concept, so the property is optional.

  - The ALFA, BETA and GAMA mappers' unit tests guarantee it is present for those brands.

- The SKU endpoints stop returning `returnable`, which no consumer uses, and OpenAPI never declares it; this is its own task and does not block enablement.

- The design (brainstorm-how/plan) must keep the `errorCode` names and the 422 body from the "Rejection codes" table and the "422 body" bullet above, before implementation starts.

- The 3 sales-agreement GETs are cached per school: `docNumber` is in every cache key (`docs/integrator/paths/sales-agreements.yaml`), and the listing's key also has `agreementYear`, `brandSlug`, `brandSlugs` and `dataQualityErrors`.

- A rejection stays cached for that school until the TTL ends (prod 900 s, stage 300 s), which is accepted; stage cache may be disabled for business tests.

- The low-traffic kits GET's cache was already turned off by a separate hotfix.

- The v2 SKU routes (see "v2 SKU routes (offers)") get the same treatment: OpenAPI declares `contractMerge2` on both v2 paths, and the contract tests cover it in their query variations.

- OpenAPI and the API Gateway response mapping declare 422 on both v2 routes, so an agreement-level rejection does not reach callers as a 500.

  - The v2 listing gains a 422 with the v1 `SalesAgreementRejected` body, and its description stops saying it always responds 200.

  - The v2 detail's 422 becomes `anyOf` [`UnprocessableEntity`, `SalesAgreementRejected`]; not `oneOf`, since a rejection body also carries `message` and would match both (`docs/integrator/responses.yaml`).

- Both v2 GETs are cached (`terraform/api-gw/cached-api-methods.json`), so `contractMerge2` joins their API Gateway `cacheKeyParameters`; a request with it and one without it never share an entry.

  - The cache-key guard test (`docs/test/integrator/endpoints/cache-key-parameters.spec.ts`) lists both v2 GETs with `contractMerge2` among its query-param cached methods; today it lists only the 3 v1 GETs there.

### Downstream impact

- Enabling or replaying changes the SKU events the v2 algorithm emits: teacher and coordinator SKUs appear or disappear, and grade `bonused[]` and student `bonusedQuantity` grow by the courtesy share.

- This is by design; the Integrator processes them.

- OMS queues are unfiltered and receive the v2 algorithm's events and replay bursts; this is not treated as breaking and OMS is not notified.

- Meu Acme B2B subscribes to no agreement event topic, so it receives none of the v2 algorithm's events; it may read the agreement GETs, and B2B output does not change.
  - Its team still gets the shadow-test report before each brand's gate, as Meu Acme B2C does.

- Vela (ALFA, BETA, GAMA B2C) and Lojix ALFA orders read the same agreement and SKU use cases, so a rejected agreement can no longer translate an order.

- This is an accepted risk with no cycle-1 mitigation.

- Accepted risk: order code never reads `targetUser`, so after enablement an order carrying a teacher SKU from the v2 algorithm passes as a contract SKU.

- The shadow-test report only checks that Lojix's order code does not crash on the new output.

- The Backoffice migrates to the v2 SKU routes first (ADR 29 section G), and it already sends `contractMerge2=true` on the v1 GETs (PROJ-436).

  - `contractMerge2` on the v2 routes keeps its 2027 merge preview working after that migration.

### Observability and dependencies

- New flows extend the log context with `transactionId` plus the domain keys (CNPJ, agreement id, brand); a sold teacher, coordinator or other SKU in B2B logs a warning.

- Dependency: Protheus fills `isSupplementary`, outside this spec, only to turn the flag on; it is unpopulated today (ALFA 1 of 12,577 items, BETA 0 of 15,234, GAMA hub 0 of 60).

  - It does not block enablement: with the flag off (the default) the placement sets the class, so the rollout date does not wait on it.

  - Turning the flag on before the field is filled would reject 18 of 20 ALFA and 4 of 4 BETA 2027 schools.

  - With the flag off, a SKU bonused in the wrong contract leaves with the wrong class and no rejection.

  - The shadow test lists the inferred class for the business team to check.

- Dependency: the GAMA hub lists the 2027 Remessa, outside this spec; it lists none today (0 of 11 B2C CNPJs), so every GAMA B2C 2027 agreement is rejected.

  - The GAMA gate waits until the hub lists it.

- Dependency: the Meu Acme B2C Store drops every non-STUDENT SKU before a brand is enabled.

- Dependency: the Meu Acme B2C Store may read the student `bonusedQuantity`, which grows by the courtesy share once a brand is enabled; its validation of the shadow-test report covers that list.

- Dependency: the BETA hub sent no event for the 2027 Bonificado contracts with a blank `modeloNegocio` (1 on stage, 4 in prod), so no sync consumer ran.

  - Only the `dataQualityErrors` listing and the shadow test surface these rejections.

- The kit-unpacking work for ALFA and BETA is merged and deployed, not a pending PR, so it blocks neither the Integrator nor its shadow test.

  - The shadow test's v1 comparison runs without unpacking, and its v2 comparison diffs offers, which always explode kits.

---
## Testable Acceptance Criteria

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

Covers the 2026 and non-opted-in behavior that stays unchanged, the switch to the v2 algorithm when a brand is enabled, the cache key and cached rejections.

### UTAC-1: While a request has no `contractMerge2` (before enablement), has `contractMerge2=false`, or concerns a 2026 agreement, the GET endpoints, events and orders shall behave exactly as today, except for the changes that ship regardless of opt-in
**Covers:** E1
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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-3: While ALFA is enabled, BETA and GAMA shall stay on the v1 algorithm
<details>
<summary>Scenario</summary>

- **Given** the ALFA enablement deploy is live
- **When** a 2027 BETA and a 2027 GAMA GET are called without `contractMerge2`
- **Then** both return the v1 algorithm output

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-4: Where `contractMerge2` is in the listing's cache key, a request with `contractMerge2=true` and one without it shall never share a cache entry
<details>
<summary>Scenario</summary>

- **Given** `contractMerge2` among the listing's cache-key parameters, guarded by the contract test
- **When** the same school is listed with `contractMerge2=true` and without it
- **Then** each request is cached under its own entry and neither serves the other's response

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-5: When a rejected agreement was served from cache, the GET endpoint shall keep serving that rejection until the cache TTL expires
**Covers:** F1
<details>
<summary>Scenario</summary>

- **Given** a rejected agreement cached (prod TTL 900 s, stage 300 s) and the data then fixed in Protheus
- **When** the same GET is repeated before the TTL ends
- **Then** the rejection is still returned; after the TTL the merged agreement is returned

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### Which contracts form the B2C agreement

Covers how a B2C school's Venda, Remessa and optional Bonificado are linked into one SALES agreement, and the registration errors in the contract set itself.

### UTAC-6: When a 2027 B2C school with a Venda and a Remessa (and optionally a Bonificado) is listed with `contractMerge2=true`, the listing endpoint shall return 1 SALES agreement with the Venda's id, header from the Venda and grades from the merged SKUs
<details>
<summary>Scenario</summary>

- **Given** an ALFA 2027 B2C school with 1 Venda, 1 Remessa and 1 Bonificado
- **When** `GET /v1/schools/{CNPJ}/sales-agreements?contractMerge2=true`
- **Then** `successes` holds exactly 1 SALES whose id is the Venda's legacy id
- **And** its header fields equal the Venda's, and `contractedSegmentsAndGrades` is derived from the SKUs of all three contracts

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-7: Where a B2C school has no Bonificado, the listing endpoint shall compose the agreement from the Venda and the Remessa without an error
**Covers:** E2
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with 1 Venda and 1 Remessa only
- **When** listed with `contractMerge2=true`
- **Then** 1 SALES is returned and `errors` is empty

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/index-contract-set-by-sku.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-8: If the only Remessa of a B2C Venda is registered B2B, then the listing shall reject the B2C agreement for the missing pair and report the B2B Remessa as its own data-quality error
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C Venda and a B2B Remessa for the same CNPJ and year
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has an entry for the Venda's id with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`, and a separate entry under the B2B Remessa's id

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-9: If a B2B BONUS or SHIPMENT contract is queried, or a B2C BONUS or SHIPMENT is queried directly by its own legacy id, then the endpoint shall return a data-quality error
<details>
<summary>Scenario</summary>

- **Given** a B2B Remessa, and separately a B2C Bonificado
- **When** each is queried by its own legacy id with `contractMerge2=true` on `GET /v1/schools/:docNumber/sales-agreements/:id/skus` (and `/skus/:sku`)
- **Then** the B2B contract returns 422 with a data-quality message, and the B2C one is rejected as a data-quality error; 2.0 consumers query by the Venda's id

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-10: If a 2027 contract has a blank (null, empty or whitespace-only) `modeloNegocio` or `tipoContrato`, then the listing shall reject the school-year B2C agreement with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
**Covers:** E3
<details>
<summary>Scenario</summary>

- **Given** an BETA Cortesia contract with empty `modeloNegocio` (today silently dropped by the B2C filter)
- **And** a contract whose `tipoContrato` holds only spaces
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has an entry with `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION` naming the contract
- **And** the whitespace-only case gets the same `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`
- **And** an ALFA contract with `modeloNegocio: null` gets the same `AGREEMENT_BLANK_CONTRACT_CLASSIFICATION`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-11: If a B2C school lacks its Venda or its Remessa, then the listing shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`
**Covers:** F2
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Remessa but no Venda, then one with a Venda but no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** the no-Venda case has 1 entry per orphan contract; the no-Remessa case has 1 entry under the Venda's id

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-14: While the GAMA hub lists no Remessa for a 2027 B2C CNPJ, the GAMA listing with `contractMerge2=true` shall reject the agreement with `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`, so the GAMA gate cannot pass
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 B2C CNPJ with a Venda and a Bonificado, no Remessa
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `errors` has the `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT` entry; once the hub lists the Remessa, GAMA links by CNPJ, year and business model and merges as ALFA and BETA do

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### Which contract each SKU comes from, and quantities

Covers how student, teacher, coordinator and other SKUs are taken from the Venda, Remessa and Bonificado, how sold and bonified quantities are kept apart, and the placement and quantity rules that reject an agreement.

### UTAC-15: When a standard student SKU is sold in the Venda and bonified in the Bonificado, the merge shall return 1 SKU with separate sold and bonified quantities, the sold price and `isBonification=false`
<details>
<summary>Scenario</summary>

- **Given** standard SKU X with 79 sold in the Venda and 10 bonified in the Bonificado, and in the Remessa with 79 or more
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** SKU X appears once, sold quantity 79, bonified quantity 10, sold price, `isBonification=false`

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-17: When a student SKU appears only in the Remessa, the merge shall leave it out of the agreement without rejecting it
<details>
<summary>Scenario</summary>

- **Given** a student SKU in the Remessa that is in neither the Venda nor the Bonificado
- **When** the SKUs are fetched with `contractMerge2=true`
- **Then** the SKU is not in the response and the agreement is not rejected

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-19: When a SKU is repeated in one contract with identical match fields, the merge shall sum quantities, sold with sold and bonified with bonified
**Covers:** E4
<details>
<summary>Scenario</summary>

- **Given** a 2027 Venda (B2C or B2B) with SKU Y sold 5, sold 3 and bonified 2 on three lines, other fields equal
- **When** fetched with `contractMerge2=true`
- **Then** Y has sold 8 and bonified 2, never summed into each other

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-20: Where the Remessa student quantity equals or exceeds the Venda quantity, the merge shall leave sold and bonified quantities unchanged
**Covers:** E5
<details>
<summary>Scenario</summary>

- **Given** SKU with Venda 79, Remessa 79, Bonificado 10
- **And** separately: the same SKU with Remessa 85
- **When** fetched with `contractMerge2=true`
- **Then** in both, sold is 79 and bonified is 10; the Remessa quantity alters neither

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-b2c-contracts.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-21: When a Bonificado line, or a Remessa teacher, coordinator or other line, has `isSellable=true`, the merge shall treat it as bonified
<details>
<summary>Scenario</summary>

- **Given** separately: a standard student SKU in the Bonificado with `isSellable=true`; a TEACHER SKU in the Remessa with `isSellable=true`
- **When** fetched with `contractMerge2=true`
- **Then** the first counts in that SKU's bonified quantity; the second is returned with sold quantity 0 and `bonused` equal to its Remessa quantity; neither rejects the agreement

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/classify-supplementary.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/validate-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-24: If a B2C Venda or Bonificado holds a teacher, coordinator or other SKU, then the agreement shall be rejected
<details>
<summary>Scenario</summary>

- **Given** separately: a sold TEACHER SKU in the Venda; a bonified COORDINATOR SKU in the Venda; a TEACHER SKU in the Bonificado
- **When** each is fetched with `contractMerge2=true`
- **Then** each agreement is rejected, one error entry naming the SKU and rule

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-26: If a SKU repeated in one contract differs in price, discount, targetUser, grade, discipline, volume, usage period, type or digital field, then the agreement shall be rejected, in B2C and B2B 2027
<details>
<summary>Scenario</summary>

- **Given** SKU Y twice in one Venda with different prices
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is rejected naming Y and the conflicting field

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/merge-repeated-sku-lines.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### SKU fields

Covers the SKU fields whose output and OpenAPI declaration apply to every contract year: `isSupplementary`, `quantity`, `returnable` and the GAMA `isBonification`.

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-30: The SKU endpoints shall not return `returnable`, and the OpenAPI SKU schema shall not declare it, for every contract year and with or without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** a 2026 or 2027 agreement
- **When** `/skus` or `/skus/{sku}` is called
- **Then** no SKU carries `returnable`, and the OpenAPI SKU schema has no `returnable` property

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### Grades

Covers how grades are derived from the SKUs: `estimatedStudentCount`, `bonused[]` and repeated grade codes.

### UTAC-32: When a grade has only teacher, coordinator or other SKUs, the listing endpoint shall return it with `estimatedStudentCount` 0 and pass OpenAPI validation
**Covers:** E6
<details>
<summary>Scenario</summary>

- **Given** a merged agreement with a grade holding only teacher, coordinator and other SKUs, and OpenAPI validation on (stage)
- **When** listed with `contractMerge2=true`
- **Then** the grade is returned with `estimatedStudentCount` 0 and the agreement is not rejected for it

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-34: When a grade of a 2027+ agreement has bonified teacher SKUs but no bonified student SKU, its `bonused[]` shall hold the TEACHER count and STUDENT, COORDINATOR and OTHER at 0
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 B2C merged agreement with a grade whose only bonified SKUs are teacher SKUs
- **When** it is listed with `contractMerge2=true`
- **Then** the grade's `bonused[]` holds the TEACHER count and STUDENT 0, COORDINATOR 0 and OTHER 0

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### B2B

Covers B2B schools, where each Venda is its own SALES agreement with no merge.

### UTAC-37: When a B2B school has Vendas, the listing endpoint shall return each Venda as its own SALES agreement
<details>
<summary>Scenario</summary>

- **Given** a B2B school with 2 Vendas, one of them 100% bonified
- **When** listed with `contractMerge2=true`
- **Then** 2 SALES are returned, each with its own legacy id, no merge, no pair search

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-contract-set.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-38: Where a B2B Venda holds a sold teacher, coordinator or other SKU, the agreement shall be accepted and a warning logged
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2B Venda with sold teacher items
- **When** fetched with `contractMerge2=true`
- **Then** the agreement is returned and a warning log names the SKU

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-39: When a 2027 B2B Venda is 100% bonified with student and teacher items, the listing shall return it without error
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2B Venda with every item bonified, holding student and teacher SKUs
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** it is returned in `successes` as its own SALES and `errors` is empty

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/translate-b2b-contract.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### Rejection in the API responses

Covers what the listing and the SKU GETs return for a rejected agreement, and how a failed related-contract fetch is reported.

### UTAC-40: When an agreement is rejected and `dataQualityErrors=true`, the listing shall omit it from `successes`, give 1 `errors` entry with the Venda's id, one `errorCode` per broken rule and a `solutionMsg` listing every SKU and rule, and count it in `totalErrors`
<details>
<summary>Scenario</summary>

- **Given** an agreement broken by 2 SKUs on 2 different rules
- **When** listed with `contractMerge2=true&dataQualityErrors=true`
- **Then** `successes` lacks it, `errors` has 1 entry with 2 error codes, English messages naming both SKUs and contracts, and `totalErrors` includes it
- **And** the entry's message reads "Sales agreement {id} is invalid:" followed by every violation

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-41: If `dataQualityErrors` is not sent and an agreement is rejected, then the listing shall answer 200 with the brand in `X-Failed-Brands` and its agreements missing
<details>
<summary>Scenario</summary>

- **Given** a rejected agreement of brand ALFA
- **When** listed with `contractMerge2=true`, no `dataQualityErrors`
- **Then** status 200, header `X-Failed-Brands` includes ALFA, no ALFA agreements returned

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-44: If a related-contract fetch times out or fails on the listing, then the endpoint shall not retry and shall report `ERP_TIMEOUT_ERROR` or `ERP_SERVER_INTERNAL_ERROR` (or `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` for other causes) on the Venda's id
**Covers:** F3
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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-45: If a Remessa fetch in `/skus` still fails after its default retries, then the endpoint shall return the status it returns today for a Protheus failure
<details>
<summary>Scenario</summary>

- **Given** every Remessa fetch attempt fails
- **When** `/skus` is called with `contractMerge2=true`
- **Then** the default retries run and the status equals today's Protheus-failure status

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### Events, syncs and orders

Covers what the sync consumers publish and what the Vela and Lojix order flows do, for valid and for rejected agreements.

### UTAC-46: When a Protheus webhook edits a 2027 ALFA Remessa to add a teacher kit after ALFA enablement, the sync consumer shall publish the Venda's Upserted carrying that SKU plus one ProductChanged ADD
<details>
<summary>Scenario</summary>

- **Given** ALFA is enabled and the school's agreement is valid
- **When** the webhook for the Remessa arrives
- **Then** one `SalesAgreementUpserted` for the Venda's id contains the teacher SKU
- **And** exactly one `SalesAgreementProductChanged` ADD for that SKU

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-48: When a BETA or GAMA Remessa or Bonificado webhook arrives, the sync consumer shall re-resolve to the Venda and publish for it
<details>
<summary>Scenario</summary>

- **Given** BETA (or GAMA) enabled and a webhook for a 2027 B2C Remessa or Bonificado
- **When** the consumer processes it
- **Then** it re-resolves to the Venda and publishes for the Venda's id, as the ALFA webhook does

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-49: If an agreement that was published OK is later rejected, then the sync consumer shall publish no Upserted and no ProductChanged and raise an error callback, leaving downstream state as last published
**Covers:** F4
<details>
<summary>Scenario</summary>

- **Given** ALFA enabled and a webhook for a Bonificado that now holds a coordinator SKU
- **When** the consumer processes it
- **Then** one error callback, classified `integrator_sales_agreement_rejected`, carries the GET's `errorCode` and `solutionMsg` in its message, no event of either kind is published, and the message is deleted

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-50: If a sync consumer hits this initiative's technical error (the related-contract fetch failure), then it shall retry and send the message to the DLQ without an error callback
<details>
<summary>Scenario</summary>

- **Given** a Protheus timeout while fetching the Remessa, after enablement
- **When** the consumer processes the message
- **Then** it is retried, ends in the DLQ, and no error callback is published

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-52: If a rejected agreement is read by an Lojix ALFA order, then the order flow shall follow the same business-error policy
<details>
<summary>Scenario</summary>

- **Given** an Lojix ALFA order for a rejected 2027 agreement, after enablement
- **When** the order flow runs
- **Then** an error callback is published, the message is deleted and not in the DLQ

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### v2 SKU routes

Covers `contractMerge2` on the v2 SKU listing and detail, the offers built from the merged agreement, the v2 error levels, the v2 cache key and the shadow test's offers diff.

### UTAC-72: While a v2 SKU request has no `contractMerge2` (before the brand's enablement) or has `contractMerge2=false`, the v2 listing and detail shall behave exactly as today
<details>
<summary>Scenario</summary>

- **Given** a 2027 ALFA B2C agreement with a Venda, a Remessa and a Bonificado, before ALFA enablement
- **When** `GET /v2/schools/{docNumber}/sales-agreements/{id}/skus` and `.../skus/{sku}` are called without `contractMerge2`, and again with `contractMerge2=false`
- **Then** every response equals today's v2 output, built from the v1 sibling-contract fetch

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-73: When a brand has been enabled by deploy, a 2027 v2 SKU request without `contractMerge2` shall return the offers built from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** the ALFA enablement deploy is live and the cache TTL has passed
- **When** the v2 listing of a 2027 ALFA B2C agreement is called without `contractMerge2`
- **Then** the response equals the same call with `contractMerge2=true`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-74: When the v2 listing is called with `contractMerge2=true`, it shall build the offers from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C agreement with Venda V, a Remessa and Bonificado B
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offers come from the merged kit-level and standalone SKUs, with `isShrinked` kept, plus the nested children of each kit

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-79: A v2 SKU request with `contractMerge2=true` and one without it shall never share a cache entry
<details>
<summary>Scenario</summary>

- **Given** both v2 GETs cached, with `contractMerge2` among their cache-key parameters
- **When** the same agreement's v2 listing is called with `contractMerge2=true` and without it
- **Then** each request is cached under its own entry and neither serves the other's response

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-80: If a v2 SKU route is called for a non-Protheus ERP, then it shall answer exactly as today, with and without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** an agreement of an ERP other than Protheus
- **When** the v2 listing and the v2 detail are called with `contractMerge2=true`, and again without it
- **Then** core raises `SalesAgreementSkusV2NotImplementedError` (501) on every call, exactly as today

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-81: When the shadow test runs, its report shall list each agreement's v2 offers diff between the v2 listing with and without `contractMerge2`
<details>
<summary>Scenario</summary>

- **Given** the v2 routes deployed in Stage for ALFA, BETA and GAMA
- **When** the shadow test runs over the 2027 agreements
- **Then** the report shows, per agreement, the offers added, removed and changed by `contractMerge2=true` on the v2 listing

</details>

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-82: When a Bonificado bonifies a SKU, the v2 listing with `contractMerge2=true` shall give that SKU's offer the Venda's legacy id
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C agreement with Venda V, a Remessa and Bonificado B, where B bonifies standard student SKU S in grade G
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offer of S has offerId `V:G:STUDENT:<S's product legacyId>`, never one carrying B's id

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-83: When the v2 listing is called with `contractMerge2=true`, it shall explode every kit into offers whatever the brand's unpacking flags
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement with kit K, and the brand's unpacking flag off
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** K's children are returned as offers

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-85: If one SKU of the merged agreement breaks a SKU-level rule, then the v2 detail of that SKU shall answer 400
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where Venda student SKU Z is absent from the Remessa
- **When** the v2 detail of Z is called with `contractMerge2=true`
- **Then** it answers 400

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-86: If a SKU has a blank or out-of-range `targetUser`, then the v2 listing shall drop only that SKU
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where SKU T has a blank `targetUser` and SKU W breaks no rule
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** it answers 200 with a `data.errors` entry for T carrying `AGREEMENT_INVALID_TARGET_USER`, and W in `data.successes`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-87: When the GAMA v2 listing is called with `contractMerge2=true`, it shall build every offerId on the Venda's legacy id
<details>
<summary>Scenario</summary>

- **Given** a 2027 GAMA B2C agreement with Venda V, a Remessa and a Bonificado that bonifies a student SKU
- **When** the GAMA v2 listing is called with `contractMerge2=true`
- **Then** every offerId starts with `V:`

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-89: If a v2 SKU route with `contractMerge2=true` is called with a B2C Remessa or Bonificado legacy id, then it shall answer 422 with `AGREEMENT_NOT_SALES_LEGACY_ID`
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Venda, a Remessa R and a Bonificado
- **When** the v2 listing and the v2 detail are called with R's legacy id and `contractMerge2=true`
- **Then** both answer 422 with `AGREEMENT_NOT_SALES_LEGACY_ID`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-90: The OpenAPI shall declare `contractMerge2` as an optional boolean query parameter on both v2 SKU paths
<details>
<summary>Scenario</summary>

- **Given** the bundled OpenAPI
- **When** the contract tests send the v2 listing and the v2 detail with `contractMerge2=true`, with `contractMerge2=false`, and without it
- **Then** every variation validates

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-91: When a v2 SKU route answers an agreement-level rejection through the API Gateway, the caller shall receive 422 with the `SalesAgreementRejected` body, not 500
<details>
<summary>Scenario</summary>

- **Given** a 2027 B2C school with a Venda and no Remessa
- **When** the v2 listing and the v2 detail are called through the API Gateway with `contractMerge2=true`
- **Then** both callers receive 422 with `{message, id, brandSlug, dataQualityErrors}` carrying `AGREEMENT_B2C_MISSING_SALES_OR_SHIPMENT`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-92: The cache-key guard test shall fail when `contractMerge2` is missing from the `cacheKeyParameters` of either v2 SKU GET
<details>
<summary>Scenario</summary>

- **Given** `contractMerge2` removed from the v2 listing's `cacheKeyParameters`
- **When** `docs/test/integrator/endpoints/cache-key-parameters.spec.ts` runs
- **Then** it fails naming the v2 listing

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-93: If a kit line breaks a SKU-level rule, then the v2 listing shall report one `data.errors` entry per affected SKU, so a kit with only shrinked children gets 1 entry, keyed on the kit SKU
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with shrinked children C1 and C2, is absent from the Remessa
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** it has 1 `data.errors` entry with `sku` K carrying `AGREEMENT_B2C_STUDENT_SKU_NOT_SHIPPED`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-94: If a kit line breaks a SKU-level rule, then the v2 detail of that kit SKU shall answer 400
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K is absent from the Remessa
- **When** the v2 detail of K is called with `contractMerge2=true`
- **Then** it answers 400

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-96: When a 2027 B2B Venda is read on the v2 listing with `contractMerge2=true`, it shall build the offers from that Venda alone
<details>
<summary>Scenario</summary>

- **Given** a 2027 ALFA B2B school with Venda V
- **When** the v2 listing of V is called with `contractMerge2=true`
- **Then** every offer comes from V's SKUs and every offerId starts with `V:`

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-97: When a BETA 2027 B2C agreement is read on the v2 listing with `contractMerge2=true`, it shall build the offers from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** a BETA 2027 B2C agreement with a Venda, a Remessa and a Bonificado
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offers equal those built from that brand's merged agreement

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-98: When a 2026 agreement is read on a v2 SKU route with `contractMerge2=true`, it shall answer exactly as today
<details>
<summary>Scenario</summary>

- **Given** a 2026 ALFA B2C agreement
- **When** the v2 listing and the v2 detail are called with `contractMerge2=true`
- **Then** every response equals the same call without `contractMerge2` before this initiative

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-99: When another SKU of the merged agreement breaks a SKU-level rule, the v2 detail of a SKU that breaks no rule shall answer 200
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where Venda student SKU Z is absent from the Remessa and SKU W breaks no rule
- **When** the v2 detail of W is called with `contractMerge2=true`
- **Then** it answers 200

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-101: If a kit line breaks a SKU-level rule, then the v2 listing shall return no offer through that kit
<details>
<summary>Scenario</summary>

- **Given** a merged 2027 B2C agreement where kit K, with non-shrinked children C1 and C2 sold nowhere else, is absent from the Remessa
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** no offer of C1 or C2 comes from K

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-102: When an GAMA 2027 B2C agreement is read on the v2 listing with `contractMerge2=true`, it shall build the offers from the merged agreement
<details>
<summary>Scenario</summary>

- **Given** an GAMA 2027 B2C agreement with a Venda, a Remessa and a Bonificado
- **When** the v2 listing is called with `contractMerge2=true`
- **Then** the offers equal those built from that brand's merged agreement

</details>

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

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### Scripts, replay and shadow test

Covers the fake webhook upsert script, the agreements-by-CNPJ and CNPJs-by-brand scripts, the replay after an enablement or rollback, and the shadow test report.

### UTAC-53: When the fake webhook upsert script runs without the post flag, it shall print the exact webhook requests and post nothing
<details>
<summary>Scenario</summary>

- **Given** a brand, a CNPJ, a `collectionYear` and the Venda's contract number
- **When** the script runs without the post flag
- **Then** it prints the webhook URL and the body for the Venda, and no request is posted to any webhook

</details>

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

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-56: If a CNPJ from CNPJs by brand has no 2027 B2C agreement, then agreements by CNPJ shall report it and skip it
<details>
<summary>Scenario</summary>

- **Given** CNPJs by brand returns CNPJs for the brand, one of them with no 2027 B2C agreement
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as skipped and the other CNPJs are processed

</details>

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-57: When agreements by CNPJ runs with a given concurrency, it shall never have more GETs in flight than that concurrency
<details>
<summary>Scenario</summary>

- **Given** 50 CNPJs and a concurrency of 2
- **When** agreements by CNPJ runs
- **Then** at most 2 GETs are in flight at any moment, and every CNPJ is read once

</details>

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-58: Where a brand's rollback deploy is live, the replay shall post fake webhook upserts that produce REMOVE for the teacher SKUs once the cache TTL has expired
<details>
<summary>Scenario</summary>

- **Given** a brand was enabled, then rolled back by reverting the deploy, TTL expired
- **When** the replay runs for that brand
- **Then** the events published make `ProductChanged` REMOVE the teacher and coordinator SKUs

</details>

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

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-61: If the GET for one CNPJ times out or returns 5xx, then agreements by CNPJ shall report it, continue with the rest and exit non-zero
**Covers:** F6
<details>
<summary>Scenario</summary>

- **Given** a list of CNPJs, and the GET for one CNPJ times out (or returns 5xx)
- **When** agreements by CNPJ runs
- **Then** that CNPJ is reported as failed, the remaining CNPJs are processed, and the exit code is non-zero

</details>

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-62: If CNPJs by brand finds no Account for the brand with the post flag set, then the replay shall post nothing and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** the post flag and a brand that no CRM Account's ContractedBrands includes
- **When** the replay runs
- **Then** CNPJs by brand finds no Account, no webhook request is posted and the exit code is non-zero

</details>

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-63: If CNPJs by brand fails or times out on the CRM query, then the replay shall post nothing, report the error and exit non-zero
<details>
<summary>Scenario</summary>

- **Given** the post flag and a brand
- **When** the CRM query of CNPJs by brand fails or times out
- **Then** no webhook request is posted, the error is reported, and the exit code is non-zero

</details>

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

#### OpenAPI contract and observability

Covers the contract tests for the new OpenAPI wording and error shapes, and the logging of requests the v2 algorithm serves.

### UTAC-64: The contract tests shall cover the OpenAPI `isBonification` wording, the `bonused` wording for GAMA and the new error shapes
<details>
<summary>Scenario</summary>

- **Given** the OpenAPI spec with the "true only if 100% bonified" wording, the `bonused` wording for GAMA and the new `errorCode`s and 422 shapes
- **When** the contract tests run in `docs/`
- **Then** they cover the wordings and the new error shapes and pass

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/controller.e2e.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

### UTAC-65: When the v2 algorithm serves a listing or v1 SKU route request, the endpoint shall log one info line after extending the log context with `transactionId`, `cnpj` and `agreementId`
<details>
<summary>Scenario</summary>

- **Given** a listing or v1 SKU route request the v2 algorithm serves
- **When** it is served
- **Then** the log context holds `transactionId`, `cnpj` and `agreementId`, and exactly one info line is logged for the request

</details>

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

#### The `isSupplementary` flag

Covers the flag-off behavior of the v2 algorithm's B2C 2027+ merge; the flag-on behavior is in the placement and SKU field criteria above.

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

**Proofs**

- `scripts/sales-agreement-contract-merge/**/*.spec.ts` (step 4 of 7): the script test runs the script against stubbed services.

### UTAC-71: If a fetched 2027+ contract lacks a mandatory field, then the agreement shall be rejected on the v1 routes, events and orders with `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING` before any later rule runs
**Covers:** F5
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

**Proofs**

- `core/test/modules/sales-agreements/shared/merge-contracts/validate-mandatory-fields.spec.ts`, `core/test/modules/sales-agreements/shared/merge-contracts/derive-contracted-segments-and-grades.spec.ts` (step 4 of 7): the rule lives in code the test calls directly.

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

- validation error (4xx): covered (422 on the v1 SKU GETs for a rejected agreement; v2 SKU routes per the v2 error-level table)

  - On the v2 SKU routes, an agreement-level code answers 422 and a SKU-level code answers 400 on the detail.

- downstream timeout / never-responds: covered (listing and v2 listing: no retry; `/skus`, v2 detail and the sync consumer: retry; v2 routes then answer 422; scripts report it and go on)

- downstream 5xx: covered (same paths as timeout, `ERP_SERVER_INTERNAL_ERROR`)

- partial failure (some items succeed, some fail): covered (on v1 routes, events and orders any rejected SKU rejects the whole agreement; legacy listing fails the whole brand with `X-Failed-Brands`)

  - The v2 SKU listing drops only that SKU into `data.errors`.

- auth / authz failure: covered (BKO's dedicated key is authorized, and the existing serverless caller key keeps working)

- rate limits / throttling (429): covered (BKO's key gets 429 above its configured rate and burst limits, and other callers are unaffected)

- concurrency / race / double-submit: covered (the ALFA webhook queue and the BETA/GAMA hub queue (`integrator__hub__sales_agreement_upserted__integrator.fifo`) are both FIFO, and this initiative does not change their ordering or the snapshot handling)

- idempotency (repeat-request behavior): covered (replay republishes the same agreement; ProductChanged is a diff against the stored snapshot)

- network drop mid-operation: N/A - timeout

- datastore unavailable / deadlock / constraint violation: covered (failing to publish a business-error callback is logged and swallowed, and the message is still deleted)

- crash mid-transaction (what state does the retry see?): covered (publish order and snapshot update unchanged; redelivery re-diffs against the snapshot; no new publish step)

- cache in both directions - populate and read back, then clear or invalidate (value gone, refetch reloads): covered (rejection cached up to TTL, then fresh; `contractMerge2` is in the cache key)

- stale cache (serving pre-change data after the change lands): covered (cached rejection after a Protheus fix; rollback waits for TTL)

- resource exhaustion (disk / memory / connection pool / queue backpressure): covered (explicit opt-out)
  - replay posts to the webhooks at a controlled rate.
  - shadow test GETs hit the API Gateway cache.
  - dry-run is a safety measure, not load mitigation.

- duplicate delivery (at-least-once redelivery): N/A - snapshot-diff

- out-of-order delivery: N/A - re-resolved

- redelivery after partial processing (consumer crashed mid-message): covered (publish order and snapshot update unchanged; redelivery re-diffs against the snapshot; no new publish step)

- poison message / dead-letter path: covered (this initiative's technical error to the DLQ, with existing technical callbacks kept; business error callback, deleted, no DLQ)

## Functional Decisions

<details>
<summary><strong>DECISION:</strong> The merged SALES agreement carries the Venda's id and is built from 2-3 contracts</summary>

- **DECISION:** __Chose__ one SALES per B2C school and year, all fields from the Venda except merged-SKU grades, __because__ BKO reads one agreement and splits it by `isBonification` and `targetUser`.

  - __Discarded__ a "BKO sees Escola and Cortesia separately" view with `sourceLines`: dropped, one merged view serves BKO.

  - __Discarded__ building grades from student SKUs only: the user relaxed the OpenAPI `estimatedStudentCount` minimum to 0 instead.

  - __Accepted__ that on the 2027+ path a grade's `bonused[]` always carries STUDENT, TEACHER, COORDINATOR and OTHER, 0 when none, on ALFA, BETA and GAMA; 2026 output is unchanged.

</details>

<details>
<summary><strong>DECISION:</strong> Any rejected SKU rejects the whole agreement</summary>

- **DECISION:** __Chose__ agreement-level rejection for every violation (listing omission, 422, no events), __because__ grades depend on the SKUs, so a partial agreement would carry wrong grades.

  - This holds on the listing, v1 routes, events and orders; the v2 SKU routes split violations by level (see the v2 error-level table).

  - __Discarded__ "a rejected SKU counts as nonexistent and the agreement stays": grades would be wrong silently.

  - __Discarded__ per-SKU entries in `dataQualityErrors`: declined by the user; 1 entry per agreement lists every SKU and rule.

</details>

<details>
<summary><strong>DECISION:</strong> A global flag picks how `isSupplementary` is decided: inferred from placement (off) or trusted with placement validated (on)</summary>

- **DECISION:** __Chose__ the global flag `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED`, off by default, __because__:

  - the inference (A) does not depend on Protheus filling the field.

  - the validation (B) is the long-term rule, checked against the registry.

  - Flag off (A): a SKU bonused in the Venda is supplementary, in the Bonificado standard, in neither it keeps the value sent; no placement validation.

  - Flag on (B): the former rule, `isSupplementary` trusted as sent, supplementary bonified only in the Venda, standard only in the Bonificado, no cross-contract sum.

  - __Accepted__ that with the flag off a SKU bonused in the wrong contract leaves with the wrong class and no rejection; the shadow test lists the inferred class.

  - __Accepted__ that turning the flag on before Protheus fills the field would reject 18 of 20 ALFA and 4 of 4 BETA schools, so it waits for the field.

  - __Discarded__ inferring only, with no flag: unverifiable against Protheus registration.

  - __Discarded__ validating only, with no flag: it would block ALFA and BETA until Protheus fills the field.

</details>

<details>
<summary><strong>DECISION:</strong> Professor, Coordinator and Other items come only from the Remessa</summary>

- **DECISION:** __Chose__ to reject a B2C agreement whose Venda or Bonificado holds any teacher/coordinator/other item, __because__ prod 2027 data shows them only in the Remessa.

  - __Discarded__ summing Bonificado and Remessa for those SKUs (the earlier committed design): replaced by the placement rule.

  - __Scoped__ the sold-teacher rejection to B2C, because two prod 2027 B2B Vendas carry 382 teacher/coordinator items.

</details>

<details>
<summary><strong>DECISION:</strong> Duplicate lines inside one contract are merged in 2027+</summary>

- **DECISION:** __Chose__ to sum quantities and reject on any match-field conflict, __because__ the user overrode "first line wins"; 2026 keeps first line wins (its question stays open with Protheus).

  - __Discarded__ first line wins for 2027: the RFC dispatch choice, overridden by the user.

</details>

<details>
<summary><strong>DECISION:</strong> `isSellable` decides sold versus bonified only in the Venda, and `sku.isBonification` is true only when all items are bonified</summary>

- **DECISION:** __Chose__ `isSellable` in the Venda only, Bonificado and Remessa teacher/coordinator/other lines always bonified, and the all-items-bonified definition, __because__ the user ruled `isSellable` applies only to Venda agreements.

  - OpenAPI wording updated; output `isSellable` stays deprecated.

  - __Discarded__ reading `isSellable` in every contract (the earlier spec choice), which rejected 12 of 20 ALFA schools over courtesy lines.

  - __Accepted__ that a line marked sold outside the Venda is returned as bonified, not rejected; the supplementary placement check (flag on) is unaffected.

  - __Accepted__ that GAMA `isBonification` is recomputed like ALFA and BETA instead of copied from the Hub's `isSellable`, changing GAMA 2026 output.

</details>

<details>
<summary><strong>DECISION:</strong> B2B keeps one SALES per Venda; B2C needs exactly one contract per type</summary>

- **DECISION:** __Chose__ no merge for B2B and a one-per-type rule for B2C, __because__ the business RFC returns only the B2B Venda.

  - Meu Acme B2B already supports several B2B agreements per CNPJ and year (confirmed by the user).

  - The B2C link is CNPJ + year + business model.

  - A hub also lists one B2B legacy id under several CNPJs.

  - __Discarded__ an GAMA `relatedAgreements` field plus an GAMA-only flag: the user wants the three brands equal and it depends on Protheus GAMA.

</details>

<details>
<summary><strong>DECISION:</strong> Error policy: technical errors retry to the DLQ, business errors call back without a DLQ</summary>

- **DECISION:** __Chose__ one policy for ALFA/BETA/GAMA sync consumers in every year and for order flows (this initiative's errors only), __because__ only the team that can act should be alerted.

  - Business teams cannot act on timeouts.

  - __Discarded__ an error callback on technical failures.

  - __Discarded__ orders keeping callback + retry + DLQ: the user chose one policy with a future reprocess replaying business errors.

</details>

<details>
<summary><strong>DECISION:</strong> The GETs keep fail-fast on related-contract fetch</summary>

- **DECISION:** __Chose__ no retry on the listing (the caller owns retry) and the default retry on `/skus`, __because__ the listing disables ERP retry on purpose.

  - __Supersedes__ an earlier "related-contract fetch is retried" answer, for the listing.

</details>

<details>
<summary><strong>DECISION:</strong> Rollout by querystring preview, per-brand code enablement, no per-brand flag</summary>

- **DECISION:** __Chose__ `contractMerge2=true` as a temporary preview (the name marks the second merge version), and one deploy per brand (ALFA, BETA, GAMA).

  - The controller forks between the v1 and v2 algorithm use cases.

  - Rollback is a revert plus a TTL wait, then replay; retirement is two weeks after the last brand.

  - __Because__ configuration is read once at boot, so a flag flip needs a restart and cache flush anyway.

  - __Discarded__ a per-brand feature flag.

  - __Discarded__ a cache flush on rollback: wait the TTL.

  - __Discarded__ a per-CNPJ release gate and a caller allowlist.

  - __Discarded__ a shadow diff in prod logs: the querystring plus an offline shadow test was chosen.

  - __Accepted__ that the replay posts to the brand's webhook instead of the queue: same consumers, plus the OpenAPI check, tracing and the per-school message group.

  - __Accepted__ three isolated TypeScript scripts (CNPJs by brand, agreements by CNPJ, fake webhook upsert) that the replay and the shadow test chain.

</details>

<details>
<summary><strong>DECISION:</strong> GAMA B2C hub consumption ships in P3 with GAMA</summary>

- **DECISION:** __Chose__ the GAMA hub sync consuming B2C and B2B agreements and webhooks, __because__ GAMA is to be treated like ALFA and BETA.

  - It applies to every year, with 2026 on today's rules.

  - __Discarded__ keeping GAMA B2C hub events discarded.

  - __Supersedes__ "GAMA B2C consumption ships first, before any brand is enabled".

</details>

<details>
<summary><strong>DECISION:</strong> No notification to OMS; kit-unpacking work does not block the shadow test</summary>

- **DECISION:** __Chose__ not to notify OMS (not a breaking change) and to run the shadow test's v1 comparison without kit unpacking, __because__ the user judged both so.

  - The kit-unpacking work is merged and deployed now, not a pending PR; the shadow test's v2 comparison diffs offers, which always explode kits.

  - __Discarded__ notifying OMS with the shadow-test report.

  - __Discarded__ treating the unpacking PRs as blocking the ALFA/BETA shadow test.

</details>

<details>
<summary><strong>DECISION:</strong> Accepted risk: rejected agreements cannot translate Vela and Meu Acme B2C orders</summary>

- **DECISION:** __Chose__ to accept the risk without a cycle-1 mitigation, __because__ the user decided so.

  - __Discarded__ "operations trims the order before OMS" as mitigation: the PRD lets operations edit only percentage, date and note.

</details>

<!-- ── execution begins below; entries above are frozen, append-only below ── -->

<details>
<summary><strong>DECISION:</strong> COORDINATOR SKUs get the same handling in GAMA as in ALFA and BETA</summary>

- **DECISION:** __Chose__ the same COORDINATOR rules for all three brands, __because__:
  - business reports no GAMA coordinator SKUs today but one may appear.
  - a future GAMA coordinator SKU must not need a code change.

  - __Discarded__ excluding COORDINATOR on GAMA: it would need a code change the day one appears.

</details>

<details>
<summary><strong>DECISION:</strong> SKU codes are compared after trimming, case-sensitive (assumption)</summary>

- **DECISION:** __Chose__ to compare SKU codes after trimming whitespace and case-sensitive, __because__ no other normalization is assumed.

  - __Assumed__ Protheus SKU codes differ at most by leading or trailing spaces; the shadow test confirms it.

</details>

<details>
<summary><strong>DECISION:</strong> Shadow test compares 504 timeouts</summary>

- **DECISION:** __Chose__ to flag as a regression a 504 that only the `contractMerge2=true` call gets, __because__ ALFA already times out on stage without the merge.

  - __Discarded__ recording durations without ever failing the gate.

  - __Discarded__ failing the gate on any 504 with the merge on.

</details>

<details>
<summary><strong>DECISION:</strong> B2C-only merge; B2B and B2C never merged together</summary>

- **DECISION:** __Chose__ to merge only B2C contracts and to return each B2B Venda translated but unmerged, __because__ B2B has a single contract per school.

  - This settles the business model of related contracts for ALFA, BETA and GAMA, which an earlier draft deferred.

  - __Discarded__ linking B2B and B2C contracts of one school: they are never merged together.

</details>

<details>
<summary><strong>DECISION:</strong> The Remessa must cover the Venda quantity</summary>

- **DECISION:** __Chose__ to reject a B2C agreement when a Venda student SKU's Remessa quantity is below its Venda quantity, __because__ the user ruled the Remessa must cover the Venda.

  - __Assumed__ the Venda quantity is the SKU's sold plus bonified quantity in the Venda.

  - __Discarded__ ignoring Remessa quantities (the earlier spec choice).

</details>

<details>
<summary><strong>DECISION:</strong> A grade code repeated within one Venda segment is summed in 2027+</summary>

- **DECISION:** __Chose__ to sum the student counts of a grade code repeated within one Venda segment.

  - __Because__ the repeated entries are distinct student groups of the same grade, and dropping one loses real students.

  - __Discarded__ rejecting the agreement as a registration error: the user chose summing.

  - __Discarded__ keeping one entry (today's behavior): it loses student counts.

</details>

<details>
<summary><strong>DECISION:</strong> Rejection codes and 422 body</summary>

- **DECISION:** __Chose__ UPPER_SNAKE `AGREEMENT_*` codes matching today's listing codes and a 422 body that reuses the listing's `errors[]` entry, __because__ callers parse one shape on both endpoints.

  - __Discarded__ a `{message}`-only 422: callers get one joined string and no codes.

</details>

<details>
<summary><strong>DECISION:</strong> Callback classification</summary>

- **DECISION:** __Chose__ one error type and one classifier for every rejection, __because__ adding a rule needs no new classifier.

  - __Discarded__ one classifier per code: about 14 classes, enum entries and classifiers.

</details>

<details>
<summary><strong>DECISION:</strong> Technical-error callback scope</summary>

- **DECISION:** __Chose__ dropping the callback only for this initiative's technical errors, __because__ existing timeout callbacks may be watched and removing them was never asked.

  - __Discarded__ removing every technical callback in the sales-agreement sync.

  - __Discarded__ removing every technical callback in sync plus order flows.

</details>

<details>
<summary><strong>DECISION:</strong> Contract with a missing or malformed year</summary>

- **DECISION:** __Chose__ rejecting a 2027+ contract with a missing or malformed year (`AGREEMENT_INVALID_YEAR`), __because__ a fallback to today's output silently drops the teacher and coordinator SKUs.

  - __Discarded__ falling back to today's output with a warning.

</details>

<details>
<summary><strong>DECISION:</strong> `isSupplementary` on every year and path</summary>

- **DECISION:** __Chose__ outputting `isSupplementary` for ALFA, BETA and GAMA on every contract year and path, __because__ the OpenAPI cannot make a field required by contract year.

  - A 2027-only field would fail validation on 2026 responses.

  - __Discarded__ output on the 2027+ path only, with the field optional in the OpenAPI.

  - __Accepted__ that the OpenAPI declaration is its own task and does not block enablement, like `quantity`.

</details>

<details>
<summary><strong>DECISION:</strong> `isSupplementary` and `quantity` are optional in the shared SKU schema</summary>

- **DECISION:** __Chose__ optional `isSupplementary` and `quantity`, __because__ the SKU schema is shared with DELTA, which has neither concept.

  - Each description says ALFA, BETA and GAMA always send the property and DELTA omits it.

  - The ALFA, BETA and GAMA mappers' unit tests guarantee presence for those brands.

  - __Discarded__ DELTA sending `false`, which would claim "standard SKU" for a brand with no such concept.

  - __Discarded__ required and nullable with DELTA sending null.

</details>

<details>
<summary><strong>DECISION:</strong> On the v2 SKU routes, merge violations split into agreement-level and SKU-level</summary>

- **DECISION:** __Chose__ to answer 422 on both v2 routes for an agreement-level code, and one `data.errors` entry on the listing plus a 400 on that SKU's detail for a SKU-level code.

  - __Because__ ADR 29's v2 response already reports per-SKU errors beside the offers, so one bad SKU need not hide the others.

  - SKU-level: a blank or out-of-range `targetUser`, a discipline clash, and a student SKU bonified in both contracts (`AGREEMENT_SKU_LINES_CONFLICT`).

  - On v2 the `targetUser` check no longer stops the run: the later rules keep running for the other SKUs.

  - The v1 routes, events and orders keep agreement-level rejection for every violation.

</details>

<details>
<summary><strong>DECISION:</strong> A SKU-level violation on a kit line drops the kit the way `buildSkuOffersV2` drops a failed kit</summary>

- **DECISION:** __Chose__ one `data.errors` entry per affected SKU, the kit and each of its non-shrinked children, each carrying the kit's code.

  - No offer goes through that kit for its exploded children, and the v2 detail of each affected SKU answers 400.

  - On main, `toKitUnpackingErrors` gives that entry per affected SKU, and the v2 detail answers 400 for each (`core/src/modules/sales-agreements/shared/use-cases/base-get-skus-v2-from-sales-agreement.use-case.ts`).

  - A non-shrinked child of that kit is dropped too, even when it is also sold standalone, as a kit that fails to explode in `buildSkuOffersV2` drops it.

  - That rule lives in `core/src/modules/sales-agreements/shared/sku-offers-v2/build-sku-offers-v2.ts`.

  - A shrinked child gets no entry, and when it is also sold standalone it keeps its own offer.

  - __Because__ the merged path reuses main's offer builder, so following main's shape for a failed kit adds no new behavior.

  - __Discarded__ keeping the standalone offer of every child, which would make the merged path differ from a failed kit on main.

  - __Discarded__ a single entry keyed on the kit SKU, which diverged from main and left a dropped child sold standalone with no error naming it.

</details>

<details>
<summary><strong>DECISION:</strong> Merge rules run before the v2 offer rules</summary>

- **DECISION:** __Chose__ to run the merge rules first on the contract lines, so a SKU they drop never reaches `buildSkuOffersV2`.

  - __Because__ one SKU then carries one cause: the merge code, never an `OFFER_CONFLICT_*` code on top of it.

  - The existing v2 codes and aborts apply unchanged to the surviving SKUs.

</details>

<details>
<summary><strong>DECISION:</strong> The v2 detail 422 declares `anyOf`, not `oneOf`</summary>

- **DECISION:** __Chose__ `anyOf` [`UnprocessableEntity`, `SalesAgreementRejected`] for the v2 detail 422.

  - __Because__ a rejection body also carries `message`, so it matches both branches and `oneOf` would reject it, as the comment in `docs/integrator/responses.yaml` already states.

  - __Discarded__ `oneOf`, which would fail validation on every rejection body.

</details>

<details>
<summary><strong>DECISION:</strong> The mandatory-field and fetch-failure codes answer 422 on both v2 SKU routes</summary>

- **DECISION:** __Chose__ 422 on both v2 routes with the merge active for the mandatory-field code and the 4 fetch-failure codes, all agreement-level, with the `SalesAgreementRejected` body.

  - The mandatory-field code is `AGREEMENT_PROTHEUS_MANDATORY_FIELD_MISSING`.

  - The fetch-failure codes are `ERP_TIMEOUT_ERROR`, `ERP_SERVER_INTERNAL_ERROR`, `AGREEMENT_B2C_RELATED_CONTRACT_FETCH_FAILED` and `AGREEMENT_CONTRACT_ITEMS_FETCH_FAILED`.

  - __Because__ the client can retry, and on the GET that is the better UX there is so far.

  - The event side of the Integrator reads the same data and stays unchanged: retrying stays recommended there, since a timeout is a technical-error, retried and later redriven from the DLQ.

  - The v2 listing keeps skipping the ERP retry (`disableRetry`), and the v2 detail keeps today's retry before it answers 422.

  - The v1 `/skus` keeps returning today's Protheus-failure status for a related-contract fetch failure.

</details>

<details>
<summary><strong>DECISION:</strong> The v2 SKU routes keep their existing log keys and info lines</summary>

- **DECISION:** __Chose__ to keep the v2 SKU routes' log context keys (`schoolDocNumber`, `salesAgreementId`, `brandSlug`) and their existing info lines.

  - The v2 listing logs 2 info lines (start and success), and the v2 detail logs 1 (start).

  - The one-info-line rule with `transactionId`, `cnpj` and `agreementId` stays scoped to the listing and the v1 SKU routes.

  - __Because__ the v2 lines already ship in Stage, and renaming their keys would break any log query written against them.

</details>

<details>
<summary><strong>DECISION:</strong> A grade clash gives 2 offers on v2, one per contract origin</summary>

- **DECISION:** __Chose__ 2 offers on both v2 SKU routes for a grade clash, one per contract origin, the Venda's first.

  - A grade clash is a standalone SKU sold in the Venda with grade X and bonified in the Bonificado with grade Y.

  - The v1 routes keep rejecting it with `AGREEMENT_SKU_LINES_CONFLICT`.

  - Every other lines conflict stays a SKU-level `AGREEMENT_SKU_LINES_CONFLICT` on v2: a `data.errors` entry on the listing and a 400 on the detail.

  - With `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on, the 2 offers still form, and the SKU row's `isSupplementary` is the Protheus value, `false` when blank.

  - __Because__ ADR 29 section C case 1 already gives 2 offers for this case.

</details>

<details>
<summary><strong>DECISION:</strong> With the flag on, a grade-clash SKU row takes the Venda line's `isSupplementary`</summary>

- **DECISION:** __Chose__ the Venda line's `isSupplementary` for the SKU row when the Venda and Bonificado lines of a grade clash differ, with `FEAT_FLAG_SALES_AGREEMENT_SUPPLEMENTARY_VALIDATION_ENABLED` on.

  - `isSupplementary` sits on the SKU row, not on each offer, so the 2 offers share one value.

  - The misplaced-SKU rule (`AGREEMENT_B2C_STUDENT_BONUSED_SKU_MISPLACED`) keeps applying unchanged.

  - __Because__ `buildSkuOffersV2` keeps the product data of the first listed entry (`core/src/modules/sales-agreements/shared/sku-offers-v2/build-sku-offers-v2.ts`), and the Venda's line is listed first, so the merged path adds no new behavior.

</details>

## Working Files

Local, untracked files at the repo root that hold this spec's evidence and working notes; none is committed.

- `design-by-human.md`: the human-approved business rules this spec builds on.

- `proj-791-scratchpad/notes.md`: working notes under Findings, Decisions, Rejected, Open questions and Artifacts.

- `proj-791-scratchpad/session-scratchpad/brainstorm-why-brief.md`: the problem-space brief, with every finding's code evidence and every decision's discarded alternatives.

- `proj-791-scratchpad/session-scratchpad/linear-spec-mapping.md` and `linear-project-issues.md`: how the tracker's issues map onto this spec's scope.

- `proj-791-scratchpad/session-scratchpad/rules-flow.mmd` and `rules-flow.png`: the validation-rules flowchart source and render.

- `proj-791-scratchpad/lld-facts.md`, `lld-dispatch.md` and `rfc-dispatch.md`: code facts and briefs behind the LLD and the RFC absorption.

- `proj-791-evidence/README.md`: index of the read-only evidence (Protheus and Integrator reads, log queries, sweeps, the merge simulation), one folder per investigation under `proj-791-evidence/`.

  - `proj-791-evidence/raw-bodies-contact-data/` holds school contact data; never share or upload it.

- Committed design doc: `docs/designs/sales-agreements_2027-contract-merge_lld.md`.
  - It absorbed the former ADR 25, which was removed; the single-agreement decision and its discarded alternatives are in its D-01 section.
