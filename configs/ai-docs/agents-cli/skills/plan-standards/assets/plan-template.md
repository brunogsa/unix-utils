# Plan:

Spec:

Issues:

---
## Executive Summary

Follow `design-docs` for what this section holds and how long it runs.

Prod check after deploy: yes|no

---
## Glossary

Use [doc-sections-standards](../../doc-sections-standards/SKILL.md) to select and order terms. Give each retained term one bullet with what it means and why readers need it. Write "None." when this plan adds no new term.

---
## Technical Facts

Where the code stands today, newcomer's map first, at most 256 words, ranked most useful first.

---
## Technical Approach & High Level Architecture

Lead with a visible Mermaid diagram showing the architecture and relationships. Add prose only for context the diagram cannot convey clearly, such as design rationale or trade-offs. The diagram alone is enough when no context is needed.

For a trivial or no-flow change, write only `N/A - <reason>`.

---
## General Flow

Lead with a visible Mermaid diagram showing the steps and branches of the execution flow. Add prose only for context the diagram cannot convey clearly, such as non-obvious exceptions or limits. The diagram alone is enough when no context is needed.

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
