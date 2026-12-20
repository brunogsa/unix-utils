# Plan:

Spec:

Issues:

---
## Executive Summary

Follow `design-docs` and `doc-sections-standards` for the summary, with at most four short paragraphs of at most four sentences each.

Prod check after deploy: yes|no

---
## Glossary

Use [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify language and select up to eight terms. Assume readers have no prior project knowledge. Link to an optional Extended Glossary in the Appendix only when further definitions are necessary. Write "None." when no definitions are needed.

---
## AS-IS

Lead with one visible Mermaid map of existing systems and relationships. Add a compact visible legend for any custom markers used. Cite code or other evidence for facts the diagram cannot convey. Keep the section to at most 256 rendered words across all formats, including the diagram, and four short paragraphs of at most four sentences each.

If there is no current system, write only `N/A - <reason>`.

---
## TO-BE

### Architecture

Lead with one visible Mermaid diagram showing the chosen architecture and relationships, with a compact visible legend for any custom markers used.

Each TO-BE subsection has an independent limit of 256 rendered words across all formats combined, excluding Mermaid, and four short paragraphs of at most four sentences each. Move further implementation details to the relevant appendix tasks. The diagram alone is enough when no context is needed.

Link consequential choices to the collapsed Technical Decisions appendix.

For a trivial change, write only `N/A - <reason>`.

### Interfaces & Boundaries

Describe the chosen contracts, signatures or types, state ownership, operation path and the knowledge each caller needs. If a Mermaid diagram clarifies these relationships, place one first.

Identify where external input is validated and converted to typed values, where errors are handled, and how pure rules are separated from thin I/O. Avoid repeated validation inside a trusted domain and keep framework types outside it.

When no interface or boundary changes apply, write only `N/A - <reason>`.

### General Flow

Lead with one visible Mermaid diagram showing the steps and branches of the execution flow, with a compact visible legend for any custom markers used. Use the TO-BE word and paragraph limits for exceptions or limits the diagram cannot convey. Move further implementation details to the relevant appendix tasks. The diagram alone is enough when no context is needed.

For a trivial or no-flow change, write only `N/A - <reason>`.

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

- **Context:**
- **DECISION:** __Chose__ , __because__
  - __Discarded__ : <actual alternative and trade-offs, or reason no other option is feasible>
- **Consequences:**

</details>

<!-- ── execution begins below; entries above are frozen, append-only below ── -->

<details>
<summary><strong>DECISION (Task N):</strong></summary>

- **Context:**
- **DECISION (Task N):** __Chose__ , __because__
  - __Discarded__ : <actual alternative and trade-offs, or reason no other option is feasible>
  - __Supersedes__ __because__
- **Consequences:**

</details>
