# Plan:

Spec:

Issues:

---
## Executive Summary

Limit prose to four short paragraphs of up to four sentences each.

Prod check after deploy: yes|no

---
## Glossary

Simplify wording and define up to eight terms for newcomers.

Link to the Appendix Extended Glossary only for essential extra terms. Write "None." if definitions are unnecessary.

---
## AS-IS

Open with one visible Mermaid map of current systems and relationships. Show a short legend for custom markers. Cite other facts.

Limit all formats combined, including Mermaid, to 256 rendered words. Apply the summary's paragraph and sentence limits.

Without a current system, write only `N/A - <reason>`.

---
## TO-BE

### Architecture

Open with one visible Mermaid diagram of the chosen architecture and relationships. Follow AS-IS legend rules.

Apply AS-IS limits per subsection, excluding Mermaid. Keep implementation details in appendix tasks. Omit redundant prose.

Link consequential choices to the collapsed Technical Decisions appendix.

For trivial changes, write only `N/A - <reason>`.

### Interfaces & Boundaries

Describe contracts, signatures or types, state ownership, operation steps and what each caller must know. Start with Mermaid if it clarifies relationships.

Show where the code validates external input, converts types and handles errors. Keep pure business rules separate from small I/O adapters. Avoid rechecking trusted domain data. Keep framework types outside domain logic.

Without interface or boundary changes, write only `N/A - <reason>`.

### General Flow

Open with one visible Mermaid diagram of steps and branches. Follow AS-IS legend rules. Explain remaining exceptions within TO-BE limits.

For trivial changes or those without a flow, write only `N/A - <reason>`.

---
## Testable Acceptance Criteria

<details>
<summary>How evidence is scored</summary>

| Score | What we have |
|---|---|
| 1/7 | Someone says it works. |
| 2/7 | We can point to the code or documentation supporting the claim. |
| 3/7 | We can walk through exactly how the behavior occurs. |
| 4/7 | A test calls the implementation directly and checks the result. |
| 5/7 | We use the product as a caller would, with external dependencies simulated or controlled. |
| 6/7 | We exercise the behavior against real external systems outside production. |
| 7/7 | We verify the behavior in production after deployment. |

</details>

<!-- Maximum 64 DTACs. Omit the user subsection without a spec. -->

### User Testable Acceptance Criteria

<details>
<summary>Criteria copied from the spec</summary>

#### Happy Path

<!-- Copy UTAC titles and scenarios verbatim throughout. Use level five and add Automated tests. -->

#### Failure Scenarios

<!-- Copy entries and inventory. -->

#### Corner Cases

<!-- Copy entries and inventory. -->

</details>

### Delivery Testable Acceptance Criteria

<!-- Use None for empty groups. Keep titles visible. -->

#### Happy Path

##### DTAC-1: When <trigger>, the system shall <response>
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Automated tests</summary>

- `path/to/file.test`
  - `it("title"); // T1`

</details>

<details>
<summary>Proofs</summary>

- Request and response logs showing the API returned the requested record.
  - **Planned Evidence Score** - 6/7. Call the API in staging and check the saved record.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Failure Scenarios

- **F1:** <failure>

##### DTAC-2: If <failure>, then the system shall <response>
**Covers:** F1

<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Automated tests</summary>

- `path/to/file.test`
  - `it("rejects invalid input without saving"); // T2`

</details>

<details>
<summary>Proofs</summary>

- Error response and database query showing no saved record.
  - **Planned Evidence Score** - 6/7. Send invalid input to the staging API and read back the database.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Corner Cases

- **E1:** <edge input or state>

##### DTAC-3: When <edge input or state>, the system shall <response>
**Covers:** E1

<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Automated tests</summary>

- `path/to/file.test`
  - `it("returns an empty result for an empty batch"); // T3`

</details>

<details>
<summary>Proofs</summary>

- Response body showing an empty result for an empty batch.
  - **Planned Evidence Score** - 6/7. Call the staging API with an empty batch.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

---
## PR Breakdown

```mermaid
flowchart TD
    subgraph R1["Round 1 · 1 PR"]
        PR1["PR-1"]
    end
    subgraph R2["Round 2 · 1 PR"]
        PR2["PR-2"]
    end
    PR1 --> PR2
```

### PR-1.

**Tasks**: [Task 1]

**Depends on**: none

**Covers**:

**Tests**:

**Revert steps**:

**Flag or smaller first step**:

**Branch**:

**Issue**:

[Task 1]: #1

### PR-2.

**Tasks**: [Task 2]

**Depends on**: PR-1

**Covers**:

**Tests**:

**Revert steps**:

**Flag or smaller first step**:

**Branch**:

**Issue**:

[Task 2]: #2

---
## Open Questions

- **QUESTION:**

---
# Appendix

## Task Breakdown

Show [task dependencies grouped by PR](../FORMAT.md#task-dependency-diagram) or write `N/A - no task dependencies`. Keep each task with its details.

### 1.

**Depends on**:

**Brief Description**:

**Testable Acceptance criteria**:

**Verification**:

**Files (logical order)**:

**Layers (innermost first, optional)**:

**Commits (sketch, minimum)**:

### 2.

**Depends on**:

**Brief Description**:

**Testable Acceptance criteria**:

**Verification**:

**Files (logical order)**:

**Layers (innermost first, optional)**:

**Commits (sketch, minimum)**:

## Files to Create or Modify

<!-- For every machine-facing section, keep the ## heading outside the collapsed <details> block containing its body. -->

<details>
<summary>Files union</summary>

- `path/to/file`

</details>

## Threat Model

<details>
<summary>Security checklist</summary>

- [ ] untrusted input enters (user input, webhooks, files, LLM output)
- [ ] permissions change (who can see/do what)
- [ ] personal data (PII/LGPD) is stored, logged, or shared
- [ ] a secret/credential is read, written, or could be logged
- [ ] code, shell, or SQL is built from input (injection)

</details>

## Technical Decisions

<details>
<summary><strong>DECISION:</strong></summary>

- **Context:** <what prompted the decision>
- **DECISION:** __Chose__ , __because__

  - __Discarded__ : <actual alternative and trade-offs, or reason no other option is feasible>

- **Consequences:**

</details>

<!-- ── execution begins below; entries above are frozen, append-only below ── -->

<details>
<summary><strong>DECISION (Task N):</strong></summary>

- **Context:** <what prompted the decision>
- **DECISION (Task N):** __Chose__ , __because__

  - __Discarded__ : <actual alternative and trade-offs, or reason no other option is feasible>
  - __Supersedes__ __because__

- **Consequences:**

</details>
