# Spec: Widget export

## Executive Summary

Operators need a way to save a widget batch for offline use. The export streams CSV for batches of up to 10,000 rows in under 30 seconds.

An empty batch produces a CSV with column headers. A batch above the row cap is rejected.

## Glossary

None.

## Background and Context

The widget export button never worked for large batches.

## Goals and Success Metrics / KPIs

- Export completes for batches up to 10,000 rows.

## How success is verified (final user's view)

N/A - fixture for the projection check.

## Context Diagram

N/A - no new external integration.

## User Stories

- As an operator, I want to export a large widget batch so that I can share it offline.

## Non-Functional and Technical Requirements

- Exporting 10,000 rows takes less than 30 seconds.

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

**Edge inputs and states**

- **E1:** an empty batch

**What can go wrong in the happy path**

- **F1:** a batch above the row cap

#### Happy path

### UTAC-1: When the operator requests an export, the system shall stream the file
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch of widgets
- **When** the operator clicks export
- **Then** the system streams a CSV file

</details>

<details>
<summary>Proofs</summary>

- Export test result showing a streamed CSV with the widget rows.
  - **Planned Evidence Score** - 4/7. Call the export directly with a batch of widgets.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Corner cases

### UTAC-2: When the batch is empty, the system shall return an empty file
**Covers:** E1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an empty batch
- **When** the operator clicks export
- **Then** the system returns a header-only CSV

</details>

<details>
<summary>Proofs</summary>

- Empty-batch test result showing a CSV containing only the column headers.
  - **Planned Evidence Score** - 4/7. Call the export directly with an empty batch.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Failure modes

### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

</details>

<details>
<summary>Proofs</summary>

- Row-cap test result showing HTTP 413 for a batch above the cap.
  - **Planned Evidence Score** - 4/7. Call the export directly with a batch above the row cap.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

## Open Questions

N/A - no open question; the row cap is fixed at 10k.

# Appendix

## Coverage Checklists

### Boundary checklist

**DECISION:** Skip boundary checklist because this fixture only probes section placement.

### Failure category checklist

**DECISION:** Skip failure-category checklist because this fixture only probes section placement.

## Functional Decisions

<details>
<summary><strong>DECISION:</strong> stream instead of buffer</summary>

- **DECISION:** __Chose__ `streaming CSV writer`, __because__ `bounded memory use`
  - __Discarded__ **`buffer then write`**: `unbounded memory on 10k rows`

</details>
