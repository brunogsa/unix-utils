# Local Review Output Template

Used by Wave 5 (local mode) to write `${out_file}` (branch + timestamp, e.g. `./verdict_auto-review_feat-my-branch_2026-04-26_HH:MM.md`) to the user's CWD. The branch segment distinguishes runs across branches; the timestamp preserves ordering across runs within a branch.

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

Local mode carries no review guide block - the guide is a PR comment, and `/auto-review` has no PR.

---

```markdown
# Auto Review: <branch> vs <base-branch>

## Findings

<for each finding, numbered sequentially by severity order>
### N. 🔴 [Important] `path:start_line-line`
<body>
```

No signature footer needed - the file belongs to the user.

This template is also the shared shape for the `refactor` lens's verdict file.

## Body parts

Each finding's body holds exactly four parts: the bold priority tag, a one-sentence summary, **Suggestion**, **Trade-off of not doing it**.

- Leave out verification labels (CONFIRMED/PLAUSIBLE), "How it happens"/"Scenario"/"Spec gap" sections, a fix-or-skip prior, and scope or Scout notes.
  - Out-of-diff or pre-existing items go in the Wave 6 terminal summary instead, or become their own `[Pre-Existing]`-marked finding at their real severity when they sit in the diff, per `pre-existing-and-security-findings.md`.

## Worked example

````markdown
### 1. 🔴 [Important] `src/billing/fees.ts:42-42`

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
