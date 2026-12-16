# Spec: Widget export

## Executive Summary

N/A - fixture for the projection check.

## Background and Context

The widget export button never worked for large batches.

## Goals and Success Metrics / KPIs

Export completes for batches up to 10k rows.

## How success is verified (final user's view)

N/A - fixture for the projection check.

## Glossary

None.

## Context Diagram

N/A - no new external integration.

## User Stories

- As an operator, I want to export a large widget batch so that I can share it offline.

## Non-Functional and Technical Requirements

1. Performance: export completes under 30s for 10k rows.

## Testable Acceptance Criteria

#### Happy path

### UTAC-1: When the operator requests an export, the system shall stream the file
<details>
<summary>Scenario</summary>

- **Given** a batch of widgets
- **When** the operator clicks export
- **Then** the system streams a CSV file

</details>

#### Corner cases

**Edge inputs and states**

- **E1:** an empty batch

### UTAC-2: When the batch is empty, the system shall return an empty file
**Covers:** E1
<details>
<summary>Scenario</summary>

- **Given** an empty batch
- **When** the operator clicks export
- **Then** the system returns a header-only CSV

</details>

#### Failure modes

**What can go wrong in the happy path**

- **F1:** a batch above the row cap

### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
**Covers:** F1
<details>
<summary>Scenario</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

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
