# Local Review Output Template

Use this structure for the exact Markdown verdict path supplied by the coordinator. Standalone paths include the skill, branch, and timestamp.

Placeholders resolved by the orchestrator:
- `<branch>`, `<base-branch>`: current and base branch names
- Findings are numbered sequentially, ordered by severity
- Action items are grouped by file, then severity

- The severity tag: the finding's ordinal rank, with its farol before it - `🔴 [Important]` / `🟡 [Recommended]` / `🟢 [Nit]`
  - Pick it by the finding's kind, not by felt severity.

  - `Important`: code behavior is wrong or unguarded.

  - `Recommended`: a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.

  - `Nit`: behavior unchanged and nothing outdated (structure, naming, duplication, readability, wording).

  - Read it off the priority tag via the "Priority tags" section of [`review-principles.md`](review-principles.md), which owns that mapping.
  - Emit the ordinal, never the priority tag: `/address-verdicts`' severity floor compares ranks, and a tag it cannot rank drops this lens out of every floored selection.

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

No signature footer needed - the file belongs to the user.

## Anchor line

Every code finding's body opens with one **Anchor** line, directly under the heading and before the four parts. It pins the finding to the reviewed commit, the way a GitHub review comment pins a commit, a line range and a side:

```markdown
**Anchor**: <full 40-hex SHA> <path>:<start>-<end> <LEFT|RIGHT>
```

- The SHA is the reviewed commit: `Reviewed commit` in `<RUN_DIR>/stamp.md`, or the `HEAD` the review read.
  - Write it in full, since a short SHA can turn ambiguous as the repo grows.

- Write a one-line finding as `N-N`.

- Use `RIGHT` for lines in the reviewed commit. Use `LEFT` only for removed lines, numbered in the reviewed commit's parent.

- A finding with no path in its heading, like a merged finding, still anchors its primary site here. Its other sites stay in `**Sites file**`.

- Only code findings take an anchor. Metrics, intent, proof-review and verification-evidence findings need none.

`/address-verdicts` adds a **Fix anchor** line when it records `APPLIED (<sha>)`. Never write one while reviewing.

The validator requires the Anchor after 2026-12-25. Through that day an anchorless finding still passes, but a malformed anchor fails at once.

## Body parts

After the **Anchor** line, each finding's body holds exactly four parts: the bold priority tag, the summary, **Suggestion**, **Trade-off of not doing it**.

- Use the [Feedback structure section of the review principles](review-principles.md) for the summary and any context it needs.

- Leave out verification labels (CONFIRMED/PLAUSIBLE), "How it happens"/"Scenario"/"Spec gap" sections, a fix-or-skip prior, and scope or Scout notes.
  - Use the [pre-existing finding rules](pre-existing-and-security-findings.md) for issues the branch did not introduce. The PR adapter handles findings outside commentable lines separately.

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
