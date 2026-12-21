# Spec:

---
## Executive Summary

<!-- Limit: at most 4 short paragraphs, at most 4 sentences each. -->

Follow the [executive summary rules](../../../skills/doc-sections-standards/SKILL.md#executive-summary) and the limits above.

Prod check after deploy: yes|no

---
## Glossary

<!-- Limit: at most 8 bullets, each at most 4 sentences, with no sub-bullets. -->

Use [doc-sections-standards](../../../skills/doc-sections-standards/SKILL.md#glossary) to simplify language and select up to eight terms.

Link to an Extended Glossary in the Appendix only if readers need more definitions. Write "None." when no definitions are needed.

---
## Background and Context

<!-- Limit: at most 512 words and 4 short paragraphs of at most 4 sentences each. -->

---
## Goals and Success Metrics / KPIs

<!-- Limit: at most 4 bullets, each at most 4 sentences, in SMART wording. -->

---
## Context Diagram

Start with a Mermaid diagram from the user's perspective. Use `N/A - <reason>` for a trivial change or one with no flow to show.

Give custom markers a visible legend. Explain only what the diagram cannot show. Limit prose to four short paragraphs of up to four sentences each.

---
## User Stories

<!-- Limit: bullets, at most 8. -->

---
## Non-Functional and Technical Requirements

<!-- Limit: bullets, at most 8, with no sub-bullets. -->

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

<!-- Limit: at most 64 UTACs. Every entry holds a visible title and separate, closed Scenario in Gherkin and Proofs blocks. -->

<!-- Give each artifact its planned method and both scores. `proof-standards` holds the proof catalog. -->

Replace an empty group's body with the single line `None`. At least one group must contain criteria.

### Happy Path

#### UTAC-1: When <trigger>, the system shall <response>
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Proofs</summary>

- Request and response logs showing the API returned the requested record.
  - **Planned Evidence Score** - 6/7. Call the API in staging and check the saved record.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### Failure Scenarios

- **F1:** <failure>

#### UTAC-2: If <failure>, then the system shall <response>
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Proofs</summary>

- The error response and database query showing a failed request saved nothing.
  - **Planned Evidence Score** - 6/7. Send invalid input to the staging API and read back the database.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

### Corner Cases

- **E1:** <edge input or state>

#### UTAC-3: When <edge input or state>, the system shall <response>
**Covers:** E1
<details>
<summary>Scenario in Gherkin</summary>

- **Given**
- **When**
- **Then**

</details>

<details>
<summary>Proofs</summary>

- The response body showing an empty result for an empty batch.
  - **Planned Evidence Score** - 6/7. Call the staging API with an empty batch.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

---
## Open Questions
- **QUESTION:**

### Deferred to brainstorm-how (do not answer in to-spec, spec review, or to-plan)
Leave questions about solutions, design, layout and tool choice to `brainstorm-how`. No earlier stage may offer to answer them.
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
