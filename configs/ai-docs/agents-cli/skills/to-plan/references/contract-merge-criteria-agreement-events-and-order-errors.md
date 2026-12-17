# Contract merge acceptance criteria

[Return to the plan's acceptance criteria](plan_2027-contract-merge.md#testable-acceptance-criteria).

## Agreement events and order errors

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
