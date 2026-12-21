# Plan:

Spec:

Issues:

---
## Executive Summary

Follow [doc-sections-standards](../../../skills/doc-sections-standards/SKILL.md#executive-summary). Limit prose to four short paragraphs of up to four sentences each.

Prod check after deploy: yes|no

---
## Glossary

Use [doc-sections-standards](../../../skills/doc-sections-standards/SKILL.md#glossary). Simplify wording and define up to eight terms for newcomers.

Link to the Appendix Extended Glossary only for essential extra terms. Write "None." if definitions are unnecessary.

---
## AS-IS

Start with one visible Mermaid map of existing systems and relationships. Include a compact, visible legend for custom markers. Cite evidence for facts beyond the diagram.

Limit all formats combined, including Mermaid, to 256 rendered words. Apply the summary's paragraph and sentence limits.

Without a current system, write only `N/A - <reason>`.

---
## TO-BE

### Architecture

Open with one visible Mermaid diagram of the chosen architecture and its relationships. Follow the AS-IS legend rule.

Apply AS-IS limits per TO-BE subsection, excluding Mermaid text. Put implementation details in the corresponding appendix tasks. Use diagrams alone when sufficient.

Link consequential choices to the collapsed Technical Decisions appendix.

For trivial changes, write only `N/A - <reason>`.

### Interfaces & Boundaries

Describe contracts, signatures or types, state ownership, operation steps and what each caller must know. Start with Mermaid if it clarifies relationships.

Show where the code validates external input, converts types and handles errors. Keep pure business rules separate from small I/O adapters. Avoid rechecking trusted domain data. Keep framework types outside domain logic.

Without interface or boundary changes, write only `N/A - <reason>`.

### General Flow

Lead with one visible Mermaid diagram of execution steps and branches. Follow the AS-IS legend rule. Within TO-BE word and paragraph limits, describe exceptions or limits beyond the diagram.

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

<!-- Limit: at most 64 criteria; a full-run plan copies its spec's UTACs, so the cap counts only its DTACs, and a plan-only plan counts both. -->

<!-- A UTAC copied from the spec keeps its title and scenario verbatim and gains the Automated tests tree. `proof-standards` holds the proof catalog. -->

Every entry holds a visible title and three separate, closed blocks in the order shown.

Keep copied UTACs in their spec groups. Replace an empty group's body with the single line `None`. At least one group must contain criteria.

### Happy Path

#### DTAC-1: When <trigger>, the system shall <response>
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

### Failure Scenarios

- **F1:** <failure>

#### DTAC-2: If <failure>, then the system shall <response>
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

### Corner Cases

- **E1:** <edge input or state>

#### DTAC-3: When <edge input or state>, the system shall <response>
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

### PR-1.

**Tasks**: [Task 1]

**Depends on**:

**Covers**:

**Tests**:

**Revert steps**:

**Flag or smaller first step**:

**Branch**:

**Issue**:

[Task 1]: #1-

### PR-2.

**Tasks**: [Task 2]

**Depends on**:

**Covers**:

**Tests**:

**Revert steps**:

**Flag or smaller first step**:

**Branch**:

**Issue**:

[Task 2]: #2-

---
## Open Questions

- **QUESTION:**

---
# Appendix

## Task Breakdown

<!-- Machine-facing: one entry per task, merged with its details; each PR entry in the body links here. -->

### 1.

**Depends on**:

**Brief Description**:

**Testable Acceptance criteria**:

**Verification**:

**Files (logical order)**:

**Layers (innermost first, optional)**:

**Commits (sketch, minimum)**:

## Files to Create or Modify

<!-- Machine-facing: the body sits inside a <details> block collapsed by default, with this ## heading left outside it. Every other section written for scripts or the executing agent follows the same shape. -->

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
