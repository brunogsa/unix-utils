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

Lead with a visible Mermaid map of existing systems and relationships. Add a compact visible legend for any custom markers used. Cite code or other evidence for facts the diagram cannot convey. Keep the section to at most 256 words and four short paragraphs of at most four sentences each.

If there is no current system, write only `N/A - <reason>`.

---
## TO-BE

### Architecture & Interfaces

Lead with a visible Mermaid diagram showing the architecture and relationships, with a compact visible legend for any custom markers used. Complement it with at most four short paragraphs of at most four sentences each. Move further implementation details to the relevant appendix tasks. The diagram alone is enough when no context is needed.

For a nontrivial design, compare two viable approaches with proposed signatures or types, boundaries, state ownership, one operation path and the knowledge each caller needs. Recommend one and explain the trade-offs.

Identify where external input is validated and converted to typed values, where errors are handled, and how pure rules are separated from thin I/O. Avoid repeated validation inside a trusted domain and keep framework types outside it.

For a trivial change, write only `N/A - <reason>`.

### General Flow

Lead with a visible Mermaid diagram showing the steps and branches of the execution flow, with a compact visible legend for any custom markers used. Use at most four short paragraphs of at most four sentences each for exceptions or limits the diagram cannot convey. Move further implementation details to the relevant appendix tasks. The diagram alone is enough when no context is needed.

For a trivial or no-flow change, write only `N/A - <reason>`.

---
## Testable Acceptance Criteria

<!-- Limit: at most 64 criteria; a full-run plan copies its spec's UTACs, so the cap counts only its DTACs, and a plan-only plan counts both. -->

<!-- A UTAC copied from the spec keeps its title and scenario verbatim and gains the Automated tests tree. `proof-standards` holds the proof catalog. -->

Every entry holds a title, a collapsed scenario, an Automated tests tree and a Proofs tree.

### DTAC-1: When <trigger>, the system shall <response>
<details>
<summary>Scenario</summary>

- **Given**
- **When**
- **Then**

</details>

**Automated tests**

- `path/to/file.test`
  - `it("title"); // T1`

**Proofs**

- <the proof> (step N of 7): <why this proof fits>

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

- **DECISION:** __Chose__ , __because__
  - __Discarded__ :

</details>

<!-- ── execution begins below; entries above are frozen, append-only below ── -->

<details>
<summary><strong>DECISION (Task N):</strong></summary>

- **DECISION (Task N):** __Chose__ , __because__
  - __Supersedes__ __because__

</details>
