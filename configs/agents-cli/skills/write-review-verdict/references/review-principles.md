---
# performance-check budget override, not review content.
# The real redundancy was already trimmed out (1187 -> 1108 words). What remains is the nine
# review dimensions with their scope examples and the four severity tags with PT-BR mappings -
# cutting further deletes reviewer scope. Doubled from the 1024w bundled default.
words-budget: 2048
---
# Review Principles

Each section pairs a review principle with its rule or format.

`prepare-review-context` uses these rules for reviewer behavior. `address-pr-comments` uses them to interpret review comments.

Read this reference by path. Its frontmatter contains only the performance-check budget override, so it cannot run as a skill.

## High confidence standard - skip at 80% or below on EMISSION, keep on VALIDATION

Apply different confidence tests before and after writing a comment.

- **Emission gate (Wave 2):**
  - At **>80% confidence**, write a direct comment with clear reasoning.
  - At **80% confidence or less**, skip the comment entirely.

- **Validation gate (Wave 3 self-check, post-emission):**
  - **When in doubt, KEEP.** Dropping a real finding damages trust more than retaining a false alarm.
  - Drop a claim only when specific evidence disproves it. The cited code might be absent, already meet the request or explicitly prevent the behavior the claim depends on.

Before writing a comment, ask "is this likely real?" Skipping an uncertain comment at this point costs little.

During validation, ask "is this provably wrong?" Dropping an existing comment discards the reviewer's reasoning.

Avoid speculative language like "maybe", "possibly" or "consider" when writing a comment unless you have strong grounds. Do not try to compensate during validation.

## Feedback structure: severity tag → summary → Sugestão → Trade-off de não fazer

Every review comment opens with a bold, bracketed severity tag on its own line, followed by the summary and two bold-labeled sections.

Give each defect its own finding if the author can resolve or reject it independently. Findings may share a line.

- **Severity tag**: one of the tags under "Priority tags" below, in bold.
  - Put the colored circle before the English tag. Use `**🔴 [Important]**`, `**🟡 [Recommended]**` or `**🟢 [Nit]**`.

  - PT-BR output keeps the same English tag line.

  - Match the visible tag exactly to the machine-readable `severity` field.

- **Summary**: one plain sentence naming the visible effect and its cause, with no bold label and no bullet.
  - Example: *"Fees come out 100x too high because the rate unit is wrong."*

  - Describe the effect a person sees. Put internal values such as grid coordinates, JSON keys and offsets in the evidence.

    - Bad: *"The per-client grid fills y 0-19, but widgets already sit at y=6."* Good: *"The 18 new client widgets land on top of 5 existing dashboard widgets."*

  - A reader who stops after the summary must know whether the problem blocks them.

  - If the finding depends on an unfamiliar sequence of events, explain it before stating the problem. Use one paragraph of up to four sentences.

  - Explain the interaction and define essential terms. Use an example if it helps. Count the context toward the body budget.

- **Sugestão** / **Suggestion**: the fix, shown as code whenever possible.
  - Prefer a `suggestion` fence when the replacement fits the commented lines. GitHub shows a before-and-after diff the author can apply, so the current state needs no explanation.

  - Use a `diff` block with `-`/`+` if the change cannot fit on the lines you commented on or touches another file.

  - Add at most one paragraph of 1 to 4 sentences or 2 to 5 bullets and sub-bullets of 1 to 2 sentences each. Omit prose if the code suffices.


- **Trade-off de não fazer** / **Trade-off of not doing it**: what leaving it costs.
  - Use only bullets and sub-bullets. Choose the 2 to 5 most important points and give each 1 to 2 sentences.
  - Each bullet may carry an optional `[+]` / `[-]` marker, for the upside/downside of skipping the fix.
  - Name the scenario the fix prevents. For numbers or units, use real values.
  - Example: *"subtotal R$200 × 3.11% deveria dar R$6.22, mas a função retorna 622"*.
  - Always include this section.

The severity shows urgency, the summary identifies the problem, Sugestão gives the author a fix, and Trade-off de não fazer explains the cost of leaving it.

Limit each body to **≤512 characters**. An IMPORTANT finding may use **≤1024 characters and ≤16 lines**.

Exclude fenced code blocks from both limits so reviewers can show the diff without sacrificing space for the explanation.

Never pad to reach the budget.

## Priority tags - match severity to tone, and each tag to an ordinal rank

The tag sets the tone and gives the severity level. A filter such as `/address-verdicts` §2's `important` or `important+` compares that level with the minimum required.

Classify by the kind of finding so two reviewers can assign the same tag independently.

- **IMPORTANT** (`IMPORTANTE`) - code behavior is wrong or unguarded (correctness, security, data loss, contract break). Must fix before merge. Direct, assertive tone.
  - [Why] A defect that ships or persists is the one kind of finding that must be fixed first.

- **RECOMMENDED** (`RECOMENDADO`) - a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.
  - [Why] Wrong text misleads the next reader and a test gap hides the next regression, though behavior is right today.

- **RECOMMENDED** also covers a structure, duplication or readability finding that breaks a written rule, such as a repo CLAUDE.md line or a metrics limit.
  - [Example] The repo requires enums over open string types and the diff adds an open string type.

- **RECOMMENDED** also covers a diff that changes one copy of duplicated logic and leaves another unchanged, or adds a new copy of existing logic.
  - Cite each copy by `path:line`, even if no rule or automated check covers it.
  - [Why] An unchanged copy drifts from the changed one, so the next fix lands in only one place.

  - [Example] The diff copies a tax formula from `billing/tax.py:20` into `cart/total.py:8`. Cite both locations.

- **NIT** (`NIT`) - behavior stays unchanged and nothing is outdated. A preference about structure, naming or readability violates no written rule or metric limit. Stay friendly and avoid nitpicking.
  - [Why] A change that alters no behavior and breaks no rule costs nothing if left undone, so it never outranks a defect.
  - [Example] A local variable name that could read better, with no rule behind it.
  - Drop comments of the [low-value kinds](#skip-low-value-comments) entirely. These cover formatting, linting and subjective refactors.

Use exactly three severities. Questions have no severity of their own. If confirmation puts a candidate in the old 60-80% range, record it on a Dropped line in the verdict.

Mark defects the change did not introduce `[Pre-Existing]`. Security review covers categories the built-in `/security-review` skips. Read `pre-existing-and-security-findings.md` for both rules and for deleting standalone documents.

A demand over a NIT sounds hostile. A casual IMPORTANT warning risks going unnoticed.

## Review in priority order - most critical first

1. **Correctness** - logic, bugs, race conditions, ordering.
2. **Corner cases** - unusual inputs, failures, timeouts, empty or large datasets and internationalization.
3. **Testing** - tests explain expected behavior, cover corner cases and give consistent results.
4. **Code quality** - clear names, no unexplained numbers and related code kept together.
5. **Logging** - useful messages that tell readers what to do, use appropriate log levels and omit personal information.
6. **Design & Simplicity** - apply the SOLID principles (SRP, OCP, LSP, ISP, DIP), simplify complex code and consolidate repeated logic.
7. **DRY / KISS** - remove duplication, keep simple.
8. **Performance** - frequently executed code, Big O, I/O, memory and N+1 queries.
9. **Security** - injection, path traversal, deserialization, authentication, authorization, secrets, server-side request forgery and remote code execution.

Time-limited reviews need to find IMPORTANT defects first. Spending the available time on NIT issues before checking correctness can leave bugs undetected.

## Only review modified code

**CRITICAL**: review lines added (+), changed (- then +), removed (-). Do NOT review untouched code.

Reviewing untouched code slows merges. The exception is unchanged code that breaks because of the change.

## Attribute a finding to the branch that wrote the line

On a stacked branch, use `git log -S '<line text>'` to find the commit that introduced the flagged line.
If the commit belongs to a lower branch, name that branch in the fix.

Fixing only the reviewed branch leaves the lower PR broken. A forward merge cannot carry the fix back to it.

## Every comment leads to a clear next step

Explain what should change. Include suggestions or questions.

End each comment with an action the author can take. Observations like "this is interesting..." leave the author guessing.

## Skip low-value comments

**Skip**: formatting/style, linting errors, test failures, minor naming preferences, subjective refactoring.

**UNLESS** the check results from Wave 1 show the lint error or test failure **inside the diff**.

Report those failures as IMPORTANT or RECOMMENDED, following the rules shared by all reviewers.

**DO** flag typos users can see, misleading names and formatting problems a checker confirms in comments retained by [docs-review](../../docs-review/SKILL.md).

Leave routine formatting to the linter so reviewers can focus on issues tools miss.

A check failing inside the diff suggests the author never ran it. Relying on that tool alone would leave the failure unreported.

## Reference format: file:line or file:line-range

- Single line: `src/services/auth.ts:42`
- Range (preferred): `src/services/auth.ts:42-48`

The line number locates the issue. A range also tells the author how much surrounding code to read.

## Action items grouped by file, then priority

```
## Action Items

### src/services/auth.ts
- 🔴 [Important] Line 42: Validate userId before query
- 🟡 [Recommended] Line 67: Extract retry logic to helper function

### src/controllers/user.ts
- 🔴 [Important] Line 23: Add input sanitization for email parameter
- 🟢 [Nit] Line 45: Consider more descriptive variable name
```

Grouping findings by file lets authors finish one file at a time. Sorting by priority within each file puts IMPORTANT findings before NITs.

## Read the PR in this order

1. **PR description** - business context and decisions first.
2. **Test titles** - scan `it('should ...')` lines for expected behavior, without reading implementation.
3. **Core implementation** - read the controller or consumer first to see how it coordinates the work. Then read the use cases and pure functions for the business logic.

4. **Test bodies** - once the implementation is understood, verify the tests are meaningful.

This order gives readers the context and expected behavior before they check the implementation and its tests. If time is short, steps 1 through 3 suffice.

## Avoid these review anti-patterns

- Prefer small, targeted changes over broad rewrites.
- Don't ask questions without explaining their impact.
- Check existing patterns against the coding standards before recommending them. Never extend a forbidden pattern.
- Check callers first. Ask the author only when the code and Git history leave the question open.
- Base the recommendation on what you found. For example, "X is always sent by Y, so make it required".
- Don't suggest a fix that reintroduces what another finding in the same report flags.
- **CRITICAL:** If a Suggestion changes a signature, return value contract or error contract, list every caller in Trade-off. Include the grep count, paths and what each caller sees afterward.

Authors can merge targeted fixes more readily than rewrites. They may ignore questions with no stated impact.
Recommending a forbidden pattern can introduce the very defect the standards prevent. Asking authors to look up facts in code shifts the reviewer's work onto them.

Contradictory fixes force authors to choose which finding to leave unresolved. An unchecked contract change can break callers the reviewer missed.

Match the output language to the invoking context. See `pre-existing-and-security-findings.md`.
