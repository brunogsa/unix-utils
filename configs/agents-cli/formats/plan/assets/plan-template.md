# Plan:

Spec:

Issues:

Prod check after deploy: yes|no

---
## Executive Summary

Use up to four small paragraphs.

---
## Glossary

Define up to eight terms.

---
## AS-IS

Open with one visible Mermaid map of current systems and relationships. Show a short legend for custom markers. Cite other facts.

Limit all formats combined, including Mermaid, to 256 rendered words. Apply the summary limits.

Without a current system, write only `N/A - <reason>`.

---
## TO-BE

### Architecture

Open with one visible Mermaid diagram of the chosen architecture and relationships. Use the same legend.

Apply AS-IS limits except for Mermaid.

Link consequential choices to the collapsed Technical Decisions appendix.

For trivial changes, write only `N/A - <reason>`.

### Interfaces & Boundaries

Open with Mermaid showing contracts, ownership and trust boundaries.

Show input validation and type conversion.

Without interface or boundary changes, write only `N/A - <reason>`.

### General Flow

Open with one visible Mermaid diagram of steps and branches. Follow AS-IS legend rules. Explain exceptions.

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

<a id="dtac-1"></a>

##### DTAC-1: When <trigger>, the system shall <response>
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<a id="tests-1"></a>

<details>
<summary>Automated tests</summary>

- `path/to/file.test`
  - `it("title"); // T1`

</details>

<a id="proofs-1"></a>

<details>
<summary>Proofs</summary>

- Request and response logs showing the API returned the requested record.
  - **Planned Evidence Score** - 6/7. Call the API in staging and check the saved record.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Failure Scenarios

- **F1:** <failure>

<a id="dtac-2"></a>

##### DTAC-2: If <failure>, then the system shall <response>
**Covers:** F1

<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<a id="tests-2"></a>

<details>
<summary>Automated tests</summary>

- `path/to/file.test`
  - `it("rejects invalid input without saving"); // T2`

</details>

<a id="proofs-2"></a>

<details>
<summary>Proofs</summary>

- Error response and database query showing no saved record.
  - **Planned Evidence Score** - 6/7. Send invalid input to the staging API and read back the database.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Corner Cases

- **E1:** <edge input or state>

<a id="dtac-3"></a>

##### DTAC-3: When <edge input or state>, the system shall <response>
**Covers:** E1

<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<a id="tests-3"></a>

<details>
<summary>Automated tests</summary>

- `path/to/file.test`
  - `it("returns an empty result for an empty batch"); // T3`

</details>

<a id="proofs-3"></a>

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

<a id="pr-1"></a>

### PR-1. Title

<details>
<summary>Show PR details</summary>

**Deliverable**:

State the outcome.

**Tasks**:

- [Task 1. Title](#task-1)

**Dependencies**:

- none

**Acceptance criteria**:

- [DTAC-1: When \<trigger>, the system shall \<response>](#dtac-1)

**Tests**:

- [Planned tests](#tests-1)

**Proofs**:

- [Planned evidence](#proofs-1)

**Launch strategy**:

Explain safe introduction.

**Rollback**:

Describe how to undo it.

</details>

<a id="pr-2"></a>

### PR-2. Title

<details>
<summary>Show PR details</summary>

**Deliverable**:

State the outcome.

**Tasks**:

- [Task 2. Title](#task-2)

**Dependencies**:

- [PR-1. Title](#pr-1)

**Acceptance criteria**:

- [DTAC-2: If \<failure>, then the system shall \<response>](#dtac-2)

**Tests**:

- [Planned tests](#tests-2)

**Proofs**:

- [Planned evidence](#proofs-2)

**Launch strategy**:

Explain safe introduction.

**Rollback**:

Describe how to undo it.

</details>

---
## Open Questions

- **QUESTION:**

---
# Appendix

## Task Breakdown

Show the [task diagram](../FORMAT.md#task-dependency-diagram).

<a id="task-1"></a>

### 1. Title

<details>
<summary>Show task details</summary>

**Dependencies**:

- none

**Brief Description**:

Describe the work.

**Testable Acceptance criteria**:

**Resource estimate**: <CPU workers>, <MiB of RAM>, <exclusive test environment and check, or none>

**Verification**:

- Specify a check and its expected result.

**Files (logical order)**:

**Layers (innermost first, optional)**:

**Commits (sketch, minimum)**:

</details>

<a id="task-2"></a>

### 2. Title

<details>
<summary>Show task details</summary>

**Dependencies**:

- [Task 1. Title](#task-1)

**Brief Description**:

Describe the work.

**Testable Acceptance criteria**:

**Resource estimate**: <CPU workers>, <MiB of RAM>, <exclusive test environment and check, or none>

**Verification**:

- Specify a check and its expected result.

**Files (logical order)**:

**Layers (innermost first, optional)**:

**Commits (sketch, minimum)**:

</details>

## Files to Create or Modify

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
