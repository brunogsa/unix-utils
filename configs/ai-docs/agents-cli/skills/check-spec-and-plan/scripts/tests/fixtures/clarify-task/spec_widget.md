# Spec: Widget export

## Executive Summary

Operators need a way to save a widget batch for offline use.

The export streams CSV so the application can handle batches of up to 10,000 rows.

An empty batch produces a CSV with column headers. A batch above the row cap is rejected.

A 10,000-row export finishes in under 30 seconds.

## Background and Context

The widget export button never worked for large batches.

## Goals and Success Metrics / KPIs

- Export completes for batches up to 10,000 rows.

## How success is verified (final user's view)

N/A - fixture for the projection check.

## Glossary

None.

## Context Diagram

N/A - no new external integration.

## User Stories

- As an operator, I want to export a large widget batch so that I can share it offline.

## Non-Functional and Technical Requirements

- Exporting 10,000 rows takes less than 30 seconds.

## Testable Acceptance Criteria

**Edge inputs and states**

- **E1:** an empty batch

**What can go wrong in the happy path**

- **F1:** a batch above the row cap

#### Happy path

### UTAC-1: When the operator requests an export, the system shall stream the file
<details>
<summary>Scenario</summary>

- **Given** a batch of widgets
- **When** the operator clicks export
- **Then** the system streams a CSV file

</details>

**Proofs**

- Automated export test (step 4 of 7): call the export and check its CSV output.

#### Corner cases

### UTAC-2: When the batch is empty, the system shall return an empty file
**Covers:** E1
<details>
<summary>Scenario</summary>

- **Given** an empty batch
- **When** the operator clicks export
- **Then** the system returns a header-only CSV

</details>

**Proofs**

- Automated empty-batch test (step 4 of 7): check that the CSV contains only the header.

#### Failure modes

### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
**Covers:** F1
<details>
<summary>Scenario</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

</details>

**Proofs**

- Automated row-cap test (step 4 of 7): verify that a batch above the cap returns HTTP 413.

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
