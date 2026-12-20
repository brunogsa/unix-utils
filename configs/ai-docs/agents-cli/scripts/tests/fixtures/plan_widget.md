# Plan: Widget export

Spec: spec_widget.md

## AS-IS

```mermaid
flowchart TD
    Button["Widget export button"] -->|"Large batch"| Failure["Export fails"]
```

Source: [widget spec](../../../skills/check-spec-and-plan/scripts/tests/fixtures/gate-task/spec_widget.md#background-and-context).

## TO-BE

### Architecture

```mermaid
flowchart LR
    Export["CSV exporter"] --> Widgets[("Widgets table")]
    Export --> Response["HTTP response"]
```

### Interfaces & Boundaries

The HTTP response streams CSV using the existing export permission.

### General Flow

```mermaid
sequenceDiagram
    Operator->>Server: Request export
    Server-->>Operator: Stream CSV
```

## Testable Acceptance Criteria

### UTAC-1: When the operator requests an export, the system shall stream the file
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch of widgets
- **When** the operator clicks export
- **Then** the system streams a CSV file

</details>

<details>
<summary>Automated tests</summary>

- `src/widget-export/stream.test.ts`
  - `it("should stream a CSV file when the operator requests an export"); // T1`

</details>

<details>
<summary>Proofs</summary>

- The test above (step 4 of 7): the use case is called directly.

</details>

### UTAC-2: When the batch is empty, the system shall return an empty file
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an empty batch
- **When** the operator clicks export
- **Then** the system returns a header-only CSV

</details>

<details>
<summary>Automated tests</summary>

- `src/widget-export/stream.test.ts`
  - `it("should return a header-only CSV when the batch is empty"); // T1`

</details>

<details>
<summary>Proofs</summary>

- The test above (step 4 of 7): the use case is called directly.

</details>

### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

</details>

<details>
<summary>Automated tests</summary>

- `src/widget-export/cap-check.test.ts`
  - `it("should return a 413 when the batch exceeds the row cap"); // T2`

</details>

<details>
<summary>Proofs</summary>

- The test above (step 4 of 7): the use case is called directly.

</details>

## PR Breakdown

### PR-1. [ ] Widget export streaming

**Tasks**: [Task 1], [Task 2]

**Depends on**: none

**Branch**: `feat/widget-export-stream`

[Task 1]: #1-stream-the-csv-writer
[Task 2]: #2-reject-over-cap-batches

## Open Questions

N/A - no open question; streaming covers the full range without pagination.

# Appendix

## Task Breakdown

### 1. Stream the CSV writer

**Depends on**: none

**Brief Description**: Add the streaming CSV writer and wire the happy/corner paths.

**Testable Acceptance criteria**:
- Covers UTAC-1 and UTAC-2 through the 2 tests tagged T1.

**Verification**: `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/stream.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): stream CSV for a batch`

### 2. Reject over-cap batches

**Depends on**:
- Task 1

**Brief Description**: Add the row-cap check and 413 response.

**Testable Acceptance criteria**:
- Covers UTAC-3 through the 1 test tagged T2.

**Verification**: `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/cap-check.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): reject batches over the row cap`

## Files to Create or Modify

<details>
<summary>Files union</summary>

- `src/widget-export/stream.ts`
- `src/widget-export/cap-check.ts`

</details>

## Threat Model

<details>
<summary>Security checklist</summary>

- [x] permissions change (who can see/do what)

N/A - export is read-only, reuses the existing export permission.

</details>

## Technical Decisions

<details>
<summary><strong>DECISION:</strong> row cap at 10k</summary>

- Large exports can fail. The row cap bounds the batch size.

- **DECISION:** __Chose__ `10k row cap`, __because__ `matches the spec's KPI`. Batches above the configured cap return 413.

  - __Discarded__ **`unbounded`**: `unbounded memory risk`

</details>
