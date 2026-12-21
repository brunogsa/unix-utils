# Local Review Output Template

Use this structure for the exact Markdown verdict path supplied by the coordinator. Standalone paths include the skill, branch, and timestamp.

The agent coordinating the review fills in the placeholders and orders the results.
- `<branch>`, `<base-branch>`: current and base branch names
- Findings are numbered sequentially, ordered by severity
- Action items are grouped by file, then severity

- Put the colored circle before the severity level. Use `🔴 [Important]`, `🟡 [Recommended]` or `🟢 [Nit]`.
  - Choose the rank by the kind of finding, regardless of how severe it feels.

  - `Important`: code behavior is wrong or unguarded.

  - `Recommended`: a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.

  - `Nit`: behavior unchanged and nothing outdated (structure, naming, duplication, readability, wording).

  - Map the priority tag to its rank using "Priority tags" in [`review-principles.md`](review-principles.md).
  - Write only the ranked severity tag. If `/address-verdicts` cannot rank it, it excludes this review from every selection that sets a minimum severity.

The review guide is a separate PR comment.

---

```markdown
# Review: <branch> vs <base-branch>

## Findings

<for each finding, numbered sequentially by severity order>
### N. 🔴 [Important] `path:start_line-line`

**Anchor**: <reviewed-commit SHA> <path>:<start>-<end> RIGHT

<body>
```

Omit the signature footer. The file belongs to the user.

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

After the **Anchor** line, include exactly four parts in order. Start with the bold priority tag, then write the summary, **Suggestion** and **Trade-off of not doing it**.

- Use the [Feedback structure section of the review principles](review-principles.md) for the summary and any context it needs.

- Omit verification labels (CONFIRMED/PLAUSIBLE), "How it happens"/"Scenario"/"Spec gap" sections, predictions about whether to fix or skip the finding, and scope or Scout notes.
  - Follow the [pre-existing finding rules](pre-existing-and-security-findings.md) for issues the branch did not introduce. The PR adapter separately handles findings on lines where GitHub disallows comments.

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
