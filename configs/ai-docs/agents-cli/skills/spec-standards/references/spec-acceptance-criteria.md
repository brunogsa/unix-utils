# Writing Testable Acceptance Criteria

Read alongside `spec-writing.md` while filling in the Testable Acceptance Criteria section of `assets/spec-template.md`.

## Scenario format

Use BDD-style scenarios (Given / When / Then) - one scenario per criterion, each with a short title.

- **When** `<action / request>`
- **Then** `<observable outcome>`
- **And** `<additional assertion, if any>` - optional, only when a second assertion doesn't fit in `Then`.

`Given` is optional too - see "Given/When/Then" below for when to include it.

## Given/When/Then

Include `Given` only when omitting it would make the scenario ambiguous (e.g., DB seeded with specific state, feature flag value, prior request).

Use `Given` when load-bearing - the state it carries is what makes the title's `While` clause load-bearing too; a title claiming a precondition with no `Given` backing it is unverifiable.

Skip it for simple input → output assertions on stateless endpoints.

`Then` must be a concrete, checkable assertion - a return value, status code, state change, or emitted event.

Never use subjective language like "works correctly", "behaves as expected", or "handles it properly" - a vague `Then` can't be proven false, so it can't drive a test.

Self-review rejects any AC whose `Then` isn't independently checkable without asking the author what they meant.

## Criterion groups (specs and plans)

After the collapsed evidence legend, use exactly these three headings, once each and in this order: `### Happy Path`, `### Failure Scenarios`, `### Corner Cases`.

Write criteria beneath them as `#### UTAC-n: title` or `#### DTAC-n: title`, as appropriate. An empty group contains only `None`. At least one group must contain criteria. Historical third-level criterion headings are readable for extraction only.

Begin each nonempty Failure Scenarios or Corner Cases group with its inventory, before the criteria.

- Use one bullet per item: `- **F1:** description` for failures and `- **E1:** description` for corner cases. Assign unique IDs within each inventory.

- Give every corner and failure AC a `**Covers:** <tokens>` line directly under its title, citing at least one item of its own list.

- Cover every item with at least one AC, or mark the item `N/A - <reason>` on its own line. Cite only defined IDs in the criterion's own group.

Ignore fenced examples when checking the groups.

Why: the reader spots an omission by comparing the short list against the ACs, without reading every scenario body.

## Collapsed AC body

Keep each UTAC entry's EARS title visible. Under it, place separate sibling `<details>` blocks with summaries `Scenario in Gherkin` and `Proofs`, in that order.
Each opening tag, summary tag and closing tag occupies its own line. Omit `open` so both blocks are closed by default, and leave blank lines around their Markdown contents. Readers can scan the titles and expand each scenario or proof independently.

Follow [proof-standards](../../proof-standards/SKILL.md) for the legend and each proof. The template examples show the shape. Replace their content and scores with the agreed checks.

Use the proof tree shown in the spec template in place of a separate “How success is verified” section.
The [shared criterion parser](../../../scripts/plan_tasks/criterion_grammar.py) owns the syntax used by the format and coverage checks.

## EARS titles

Write each UTAC or DTAC title as one EARS (Easy Approach to Requirements Syntax, <https://alistairmavin.com/ears/>) sentence summarizing the entire Given/When/Then body - not just naming the scenario.

Readers scan titles only and open the body when they need detail, so a title that omits the outcome loses exactly what a scan-only read needs.

Only the title is EARS - the Given/When/Then body keeps the concrete example values, which EARS has no slot for.

A plan's DTAC title follows the same patterns below, with the delivered check, gate or artifact as `<system>`.

| Pattern | Template | Reach for it when |
|---|---|---|
| Event-driven | `When <trigger>, the <system> shall <response>` | something happens and the system responds - most happy-path ACs |
| Unwanted behaviour | `If <trigger>, then the <system> shall <response>` | the trigger is an error, a violation, or anything undesired |
| State-driven | `While <precondition>, the <system> shall <response>` | the behavior holds only during a state, with no discrete trigger |
| Ubiquitous | `The <system> shall <response>` | an always-on invariant, true with no precondition at all |
| Optional feature | `Where <feature is included>, the <system> shall <response>` | the behavior exists only when a flag or optional module is on |

Combine when both apply: `While <precondition>, when <trigger>, the <system> shall <response>`.

`<system>` is the concrete unit under test - the sync job, the `POST /agreements` handler, the retry wrapper - never a bare "the system".

- Bad: `UTAC-3: Expired token` - names a scenario, states no outcome, and hides whether this is the happy path or a failure.
- Good: `UTAC-3: If the stored token is expired, then the sync job shall refresh it once before retrying` - trigger, actor, and outcome, and `If` marks it as unwanted behaviour.
- Bad: `DTAC-2: Lint gate` - names the delivery, states no outcome.
- Good: `DTAC-2: When a pull request adds a lint suppression, the CI lint gate shall fail the build` - trigger, the gate the change adds, and its outcome.

## Coverage checklists

Both the boundary checklist (corner cases) and the failure-category checklist (failure modes) live in the Appendix, under Coverage Checklists, and share one rule, stated once here instead of twice in the template.

Instantiate one row per item in the corner-cases list (boundary checklist) or the failure-modes list (failure-category checklist) of the canonical coverage taxonomy from `test-standards` - e.g. empty/single/many/max-size/overflow, null/undefined/missing, boundary numbers for the boundary checklist; validation error (4xx), downstream timeout/5xx, partial failure for the failure-category checklist.

Mark each row either `covered (<recap of the covering AC>)` or `N/A - <one-word reason>`.

An unevaluated or partially-instantiated checklist fails self-review.

Opt-out: replace either checklist with `**DECISION:** Skip <boundary|failure-category> checklist because <reason>` when the spec is trivially scoped (e.g., one-line config change) or N/A applies wholesale.
