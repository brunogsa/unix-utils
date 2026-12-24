# Testable acceptance criteria

Specs and plans share this criterion format.

The [criterion parser](../scripts/plan_tasks/criterion_grammar.py) reads the same format in specs and plans.

## Criterion groups

Start the section with the template's collapsed `How evidence is scored` scale.

In specs, use these headings once each, in order.

1. `### Happy Path`
2. `### Failure Scenarios`
3. `### Corner Cases`

Write `#### UTAC-n: title` for a user criterion in specs.

In plans, place `### User Testable Acceptance Criteria` immediately after the scale. Enclose all three groups in one closed-by-default `<details>` block. Omit this subsection in plan-only runs.

Next, place `### Delivery Testable Acceptance Criteria` without an enclosing `<details>` block. Within each subsection, use the same three group names in order at heading level four. Use `##### UTAC-n: title` or `##### DTAC-n: title` respectively.

Keep inventory and criterion IDs scoped to their criterion kind. Read older heading levels only when extracting existing criteria. Limit plans to 64 DTACs.

An empty group contains only `None`. At least one group must contain a criterion. Ignore fenced examples when checking groups.

Start each nonempty failure or corner case group with a list of the failures or corner cases it covers. Readers can use this inventory to check coverage without opening every scenario.

- Give each item a unique ID within its inventory. Write `- **F1:** description` for a failure or `- **E1:** description` for a corner case.

- Put `**Covers:** <tokens>` directly below each failure or corner case title. Cite at least one ID and use only IDs in that group's inventory.

- Cover every item with at least one criterion or mark it `N/A - <reason>` on its own line.

## Anchors in plans

Place `<a id="utac-1"></a>` or `<a id="dtac-1"></a>` immediately before its criterion heading. Anchor tests and proofs at `user-tests-1` and `user-proofs-1` for UTACs or `tests-1` and `proofs-1` for DTACs.

## EARS titles

Write one Easy Approach to Requirements Syntax (EARS) sentence per title. Include the outcome so readers can understand the scenario without expanding it.

Name the concrete system, such as the sync job, the `POST /agreements` handler or the delivered check. Avoid a bare "the system". Keep example values in the scenario.

| Pattern | Template | Use when |
|---|---|---|
| Event-driven | `When <trigger>, the <system> shall <response>` | an event triggers a response |
| Unwanted behaviour | `If <trigger>, then the <system> shall <response>` | the trigger is an error, a violation, or anything undesired |
| State-driven | `While <precondition>, the <system> shall <response>` | the behavior depends on a state alone, with no triggering event |
| Ubiquitous | `The <system> shall <response>` | the rule always applies, with no preconditions |
| Optional feature | `Where <feature is included>, the <system> shall <response>` | the behavior exists only when a flag or optional module is on |

For a trigger that depends on state, use `While <precondition>, when <trigger>, the <system> shall <response>`.

Replace `UTAC-3: Expired token` with `UTAC-3: If the stored token is expired, then the sync job shall refresh it once before retrying`.

Replace `DTAC-2: Lint gate` with `DTAC-2: When a pull request adds a lint suppression, the CI lint gate shall fail the build`.

## Scenario and proof blocks

Keep each title visible within its group. Use separate `<details>` blocks at the same level for `Scenario in Gherkin` and `Proofs`, in that order. In plans, insert `Automated tests` between them.

Put each opening tag, `<summary>` line and closing tag on its own line. Leave blank lines around Markdown content. Omit `open` so readers can expand each block independently.

Write one scenario per criterion under its short title.

- **Given** states the starting condition, such as records already in the database or a feature flag. Include any `While` condition. For stateless calls, describe the input.

- **When** names the action or request.
- **Then** specifies an observable return value, status code, state change or event.
- **And** adds a second assertion only if it does not fit in `Then`.

Reject a result such as "works correctly" that a reader cannot check without the author's help.

## Proofs

Replace the template examples with agreed checks. Name the artifact and the result a reader should see in at most two short sentences per item.

Example for a command-line tool.

- Logs show the slow command stopped after two seconds and left no child processes.
  - **Planned Evidence Score** - 5/7. Run the CLI against a controlled project.
  - **Required Score for category 'CI tooling'** - 4/7.

Explain the method after the planned score. The required score is the minimum for the named category. Both agreed scores stay fixed during implementation.

For prose, start with `Review check`, name the check and include the task tag. Put the review questions and `**Answer**` slot after the scores.

Reserve `After deploy:` for production checks. Name the owner and timing and plan for 7/7.

For a staging check that can run only after merge, keep the ordinary proof leaf and its planned score. Record pending status, owner and timing in the [delivery report](delivery-report.md#open-items).

The Actual Evidence Score belongs in the review record. Missing or stale evidence stays unassessed.
