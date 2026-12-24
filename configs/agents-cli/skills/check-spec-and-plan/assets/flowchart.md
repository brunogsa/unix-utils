---
words-budget: off
lines-budget: off
---

# Check a spec and plan

The [skill](../SKILL.md) defines the checks and explains which failures block approval.

## Glossary

**Coverage** compares the plan's assigned tests with its test design and, when supplied, the spec's acceptance criteria.

**Review toggles** record which optional checks the human selected.

## Flowchart

```mermaid
flowchart TD
  start(["1. Caller supplies the documents and operation"]) --> op{"2. Which check?"}
  op -->|Coverage| coverage["2a. Check test assignments and any supplied spec"]
  op -->|Acceptance criteria only| criteria["2b. Compare the plan's tests with the spec"]
  op -->|Full review| validate["3. Validate links, headings, diagrams, length, coverage and task dependencies"]
  validate --> result{"4. Checks passed?"}
  result -->|No| fix["4a. Report the failure and rerun the affected check after correction"]
  fix --> result
  result -->|Yes| judge["5. Verify self-containment and interview decision coverage, then apply remaining review criteria"]
  judge --> drift{"6. Do the documents disagree?"}
  drift -->|Yes| human["6a. Ask the human to settle the conflict before editing"]
  drift -->|No| report(["7. Return findings and skipped optional checks"])
  human --> report
  coverage --> report
  criteria --> report
```

## Pseudo-code

```text
1, 2   Read the document paths and requested operation.
2a     For coverage, check test distribution and any supplied acceptance criteria.
2b     For acceptance criteria alone, check the paired plan and spec.
3, 4   In a full review, run the applicable deterministic checks.
4a     Report failed checks. After the caller corrects a failure, rerun that check.
5      Return applicable review criteria and interview sources for plan review.
6, 6a  Surface a spec/plan conflict for a human decision before edits.
7      Return diagnostics and identify any optional checks skipped.
```
