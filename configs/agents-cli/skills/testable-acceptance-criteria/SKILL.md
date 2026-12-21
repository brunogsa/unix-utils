---
name: testable-acceptance-criteria
description: "Use when drafting, editing or reviewing testable acceptance criteria in specs or plans, including UTACs, DTACs, scenarios, coverage inventories and proof formatting."
user-invocable: false
---

# Testable acceptance criteria

Use these rules to write or review a criterion. Return the criterion or the findings to the caller, who edits the document.

The [criterion parser](../../scripts/plan_tasks/criterion_grammar.py) reads the same format in specs and plans.

## Criterion groups

Start the section with the template's collapsed `How evidence is scored` scale. Use these headings once each, in order.

1. `### Happy Path`
2. `### Failure Scenarios`
3. `### Corner Cases`

Write `#### UTAC-n: title` for a user criterion or `#### DTAC-n: title` for a delivery criterion. Read older third-level titles only when extracting existing criteria.

An empty group contains only `None`. At least one group must contain a criterion. Ignore fenced examples when checking groups.

Start each nonempty failure or corner case group with a list of the failures or corner cases it covers. Readers can use this inventory to check coverage without opening every scenario.

- Give each item a unique ID within its inventory. Write `- **F1:** description` for a failure or `- **E1:** description` for a corner case.

- Put `**Covers:** <tokens>` directly below each failure or corner case title. Cite at least one ID and use only IDs in that group's inventory.

- Cover every item with at least one criterion or mark it `N/A - <reason>` on its own line.

## EARS titles

Write one [Easy Approach to Requirements Syntax](https://alistairmavin.com/ears/) sentence per title. Include the outcome so readers can understand the scenario without expanding it.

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

Keep the title visible. Use separate `<details>` blocks at the same level for `Scenario in Gherkin` and `Proofs`, in that order. In plans, insert `Automated tests` between them.

Put each opening tag, `<summary>` line and closing tag on its own line. Leave blank lines around Markdown content. Omit `open` so readers can expand each block independently.

Write one scenario per criterion under its short title.

- **Given** states the starting condition, such as records already in the database or a feature flag. Include any `While` condition. For stateless calls, describe the input.

- **When** names the action or request.
- **Then** specifies an observable return value, status code, state change or event.
- **And** adds a second assertion only if it does not fit in `Then`.

Reject a result such as "works correctly" that a reader cannot check without the author's help.

## Proofs

Replace the template examples with agreed checks. Name the artifact and the result a reader should see in at most two short sentences per item.

Apply [bro](../bro/SKILL.md) and [unslop](../unslop/SKILL.md) to each item.

- Logs show the slow command stopped after two seconds and left no child processes.
  - **Planned Evidence Score** - 5/7. Run the CLI against a controlled project.
  - **Required Score for category 'CI tooling'** - 4/7.

Explain the method after the planned score. Use the category minimum from [proof standards](../proof-standards/SKILL.md). Before approval, flag any planned score below that minimum. Keep both agreed scores unchanged during implementation.

For prose, start with `Review check`, name the check and include the task tag. Put the review questions and `**Answer**` slot after the scores.

For production, start with `After deploy:`, name the owner and timing, and plan for 7/7.

Only [proof-review](../proof-review/SKILL.md) assigns the Actual Evidence Score after inspecting the artifacts. Keep that score in the review record. Leave missing or stale evidence unassessed.
