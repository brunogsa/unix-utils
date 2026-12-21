# Review finding

A standard [review report](../review-report.md) numbers each finding by severity. A code finding has a heading, an anchor and a four-part body.

```markdown
### N. 🔴 [Important] `path:start_line-line`
```

The ranked severity tag precedes routing tags. Use the [review writer’s rubric](../../skills/write-review-report/SKILL.md) to choose the rank. A minimum severity filter excludes reports with unranked tags.

See [variants](finding-variants.md) for merged headings, selections, outcomes, posted threads and planned tests. Use the [TAC proof finding](tac-proof-finding.md) for proof on another person’s PR.

## Anchor line

Open each code finding's body with one **Anchor** line directly below the heading, before the four parts.

Like a GitHub review comment, the anchor identifies the reviewed commit, line range and side.

```markdown
**Anchor**: <full 40-hex SHA> <path>:<start>-<end> <LEFT|RIGHT>
```

- Use the SHA of the commit you reviewed. Find it in `Reviewed commit` in `<RUN_DIR>/stamp.md`, or use the `HEAD` you read during the review.
  - Write it in full, since a short SHA can turn ambiguous as the repo grows.

- Write a one-line finding as `N-N`.

- Use `RIGHT` for lines in the reviewed commit. Use `LEFT` only for removed lines, numbered in the reviewed commit's parent.

- Even if the heading omits the path, as a merged finding might, anchor the main location here. Keep the other locations in `**Sites file**`.

- Only code findings take an anchor. Metrics, intent, proof-review and verification-evidence findings need none.

`/address-verdicts` adds a **Fix anchor** line when it records `APPLIED (<sha>)`. Never write one while reviewing.

The validator requires the Anchor after 2026-12-25. Through that date, it accepts a missing anchor. It rejects malformed anchors immediately.

## Body parts

After any anchor, a standard finding has exactly four parts. The bold severity tag stands alone, followed by the summary and two bold-labeled sections.

Give each defect its own finding if the author can resolve or reject it independently. Findings may share a line.

- **Severity tag**: the ranked tag in bold.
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

Omit verification labels (CONFIRMED/PLAUSIBLE), "How it happens"/"Scenario"/"Spec gap" sections, predictions about whether to fix or skip the finding, and scope or Scout notes.

## Worked example

````markdown
### 1. 🔴 [Important] `src/billing/fees.ts:42-42`

**Anchor**: 3f9c2a7e5b1d4c8f6a0e2b9d7c5a3f1e8b6d4c2a src/billing/fees.ts:42-42 RIGHT

**🔴 [Important]**

Fees come out 100x too high because `ratePercent` (e.g. `3.11`) is multiplied as if it were a fraction.

**Suggestion**

```suggestion
  const fee = subtotal * (ratePercent / 100);
```

**Trade-off of not doing it**

- [-] A R$200 subtotal at 3.11% charges R$622 instead of R$6.22.
  - [-] Every invoice built since this change carries the same factor.
- [+] None - a one-line fix with no caller change.

### 2. 🟢 [Nit] `src/orders/validate.ts:18-31`

**Anchor**: 3f9c2a7e5b1d4c8f6a0e2b9d7c5a3f1e8b6d4c2a src/orders/validate.ts:18-31 RIGHT

**🟢 [Nit]**

`validateOrder` re-implements the postal-code check that `isValidPostalCode` in `src/shared/address.ts:12` already owns.

**Suggestion**

```diff
-  const ok = /^\d{5}-?\d{3}$/.test(order.zip);
-  if (!ok) throw new InvalidZipError(order.zip);
+  if (!isValidPostalCode(order.zip)) throw new InvalidZipError(order.zip);
```

**Trade-off of not doing it**

- [-] The two regexes drift on the next format change, so one flow accepts what the other rejects.
- [+] No behavior change today - both regexes match the same inputs.
````
