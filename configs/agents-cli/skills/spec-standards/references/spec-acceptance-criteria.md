# Writing Testable Acceptance Criteria

Read alongside `spec-writing.md` while filling in the Testable Acceptance Criteria section of `assets/spec-template.md`.

## Scenario format

Write one BDD-style Given / When / Then scenario per criterion. Give each scenario a short title.

- **When** `<action / request>`
- **Then** `<observable outcome>`
- **And** `<additional assertion, if any>` is optional. Use it only if a second assertion does not fit in `Then`.

See "Given/When/Then" below for when to include the optional `Given`.

## Given/When/Then

Include `Given` only when the scenario depends on a precondition, such as seeded database records, a feature flag value or a prior request.

State the precondition behind the title's `While` clause in `Given`. Without it, the reader cannot verify the claim.

Skip `Given` for simple input and output assertions on stateless endpoints.

Make `Then` a checkable assertion about a return value, status code, state change or emitted event.

Never use subjective phrases like "works correctly", "behaves as expected", or "handles it properly". A test cannot disprove those claims.

Self-review rejects any AC whose `Then` requires the author to explain it before someone else can check it.

## Criterion groups (specs and plans)

After the collapsed evidence legend, use exactly these three headings, once each and in this order: `### Happy Path`, `### Failure Scenarios`, `### Corner Cases`.

Write criteria beneath them as `#### UTAC-n: title` or `#### DTAC-n: title`, as appropriate. An empty group contains only `None`. At least one group must contain criteria.
Use historical third-level criterion headings for extraction only.

Begin each nonempty Failure Scenarios or Corner Cases group with its inventory, before the criteria.

- Use one bullet per item: `- **F1:** description` for failures and `- **E1:** description` for corner cases. Assign unique IDs within each inventory.

- Give every corner and failure AC a `**Covers:** <tokens>` line directly under its title, citing at least one item of its own list.

- Cover every item with at least one AC, or mark the item `N/A - <reason>` on its own line. Cite only defined IDs in the criterion's own group.

Ignore fenced examples when checking the groups.

Readers can spot omissions by comparing the short lists with the ACs without opening every scenario.

## Collapsed AC body

Keep each UTAC entry's EARS title visible. Under it, place separate sibling `<details>` blocks with summaries `Scenario in Gherkin` and `Proofs`, in that order.
Put each opening tag, summary tag and closing tag on its own line. Omit `open` so both blocks start closed. Leave blank lines around their Markdown contents.
Readers can scan the titles and expand each scenario or proof independently.

Follow [proof-standards](../../proof-standards/SKILL.md) for the legend and each proof. The template examples show the shape. Replace their content and scores with the agreed checks.

Use the proof tree shown in the spec template in place of a separate “How success is verified” section.
The [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py) owns the syntax used by the format and coverage checks.

## EARS titles

Write each UTAC or DTAC title as one [EARS](https://alistairmavin.com/ears/) sentence summarizing the entire Given/When/Then body. EARS stands for Easy Approach to Requirements Syntax.

Include the outcome so readers can see what must happen without expanding the scenario.

Use EARS only for the title. Keep concrete example values in the Given/When/Then body because EARS has no place for them.

A plan's DTAC title follows the same patterns below, with the delivered check, gate or artifact as `<system>`.

| Pattern | Template | Reach for it when |
|---|---|---|
| Event-driven | `When <trigger>, the <system> shall <response>` | something happens and the system responds - most happy-path ACs |
| Unwanted behaviour | `If <trigger>, then the <system> shall <response>` | the trigger is an error, a violation, or anything undesired |
| State-driven | `While <precondition>, the <system> shall <response>` | the behavior holds only during a state, with no discrete trigger |
| Ubiquitous | `The <system> shall <response>` | an always-on invariant, true with no precondition at all |
| Optional feature | `Where <feature is included>, the <system> shall <response>` | the behavior exists only when a flag or optional module is on |

Combine when both apply: `While <precondition>, when <trigger>, the <system> shall <response>`.

Name the concrete unit under test as `<system>`, such as the sync job, the `POST /agreements` handler, or the retry wrapper. Never use a bare "the system".

- Bad: `UTAC-3: Expired token` - names a scenario, states no outcome, and hides whether this is the happy path or a failure.
- Good: `UTAC-3: If the stored token is expired, then the sync job shall refresh it once before retrying` - trigger, actor, and outcome, and `If` marks it as unwanted behaviour.
- Bad: `DTAC-2: Lint gate` - names the delivery, states no outcome.
- Good: `DTAC-2: When a pull request adds a lint suppression, the CI lint gate shall fail the build` - trigger, the gate the change adds, and its outcome.

## Coverage checklists

Put the boundary and failure-category checklists under Coverage Checklists in the Appendix. Use the canonical coverage taxonomy in `test-standards` for both.

Give each corner case one boundary checklist row. Examples include empty/single/many/max-size/overflow, null/undefined/missing and boundary numbers.

Give each failure mode one failure-category checklist row. Examples include validation errors (4xx), downstream timeouts or 5xx responses, and partial failures.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

Self-review fails if either checklist has missing or unevaluated rows.

For a trivial change such as a one-line config edit, or when a whole checklist is inapplicable, you may replace it with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>`.
