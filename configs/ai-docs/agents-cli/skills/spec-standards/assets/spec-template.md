# Spec:

---
## Executive Summary

<!-- Limit: at most 4 short paragraphs, at most 4 sentences each. -->

Follow `design-docs` for what this section holds and how long it runs.

Prod check after deploy: yes|no

---
## Glossary

<!-- Limit: at most 8 bullets, each at most 4 sentences, with no sub-bullets. -->

Use [doc-sections-standards](../../doc-sections-standards/SKILL.md) to simplify language and select up to eight terms. Link to an optional Extended Glossary in the Appendix only when further definitions are necessary. Write "None." when no definitions are needed.

---
## Background and Context

<!-- Limit: at most 512 words and 4 short paragraphs of at most 4 sentences each. -->

---
## Goals and Success Metrics / KPIs

<!-- Limit: at most 4 bullets, each at most 4 sentences, in SMART wording. -->

---
## Context Diagram

Lead with a Mermaid diagram from the user's perspective, or `N/A - <reason>` for a trivial or no-flow change. Use visible legends for custom markers and add only complementary prose, within the shared section limits.

---
## User Stories

<!-- Limit: bullets, at most 8. -->

---
## Non-Functional and Technical Requirements

<!-- Limit: bullets, at most 8, with no sub-bullets. -->

---
## Testable Acceptance Criteria

<!-- Limit: at most 64 UTACs. Every entry holds a visible title and separate, closed Scenario in Gherkin and Proofs blocks.
Each Proofs leaf names its step on the 7-step proof scale and why. `proof-standards` holds the proof catalog. -->

#### Happy path

### UTAC-1: When <trigger>, the system shall <response>
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Proofs</summary>

- <the proof> (step N of 7): <why this proof fits>

</details>

#### Corner cases

**Edge inputs and states**

- **E1:**

### UTAC-2: When <edge input or state>, the system shall <response>
**Covers:** E1
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Proofs</summary>

- <the proof> (step N of 7): <why this proof fits>

</details>

#### Failure modes

**What can go wrong in the happy path**

- **F1:**

### UTAC-3: If <failure>, then the system shall <response>
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Proofs</summary>

- <the proof> (step N of 7): <why this proof fits>

</details>

---
## Open Questions
- **QUESTION:**

### Deferred to brainstorm-how (do not answer in to-spec, spec review, or to-plan)
These are how-questions (solution, design, layout, tool choice) owned by `brainstorm-how`; no earlier stage may offer to answer them.
- **HOW:**

---
# Appendix

## Coverage Checklists

### Boundary checklist

### Failure category checklist

## Functional Decisions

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
