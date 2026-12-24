# Plan: Widget export

Spec: spec_widget.md

## Executive Summary

N/A - fixture for the projection check.

## Glossary

None.

## AS-IS

```mermaid
flowchart TD
    Button["Widget export button"] -->|"Large batch"| Failure["Export fails"]
```

Source: `spec_widget.md`, Background and Context.

## TO-BE

### Architecture

```mermaid
flowchart LR
    Widgets[(Widgets table)] --> Export[CSV exporter] --> Response[HTTP response]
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

### User Testable Acceptance Criteria

<details>
<summary>Criteria copied from the spec</summary>

#### Happy Path

##### UTAC-1: When the operator requests an export, the system shall stream the file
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

- Export test result showing a streamed CSV with the widget rows.
  - **Planned Evidence Score** - 4/7. Call the export directly with a batch of widgets.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Failure Scenarios

- **F1:** a batch above the row cap

##### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

</details>

<details>
<summary>Automated tests</summary>

- `src/widget-export/cap-check.test.ts`
  - `it("should return a 413 when the batch exceeds the row cap"); // T4`

</details>

<details>
<summary>Proofs</summary>

- Row-cap test result showing HTTP 413 for a batch above the cap.
  - **Planned Evidence Score** - 4/7. Call the export directly with a batch above the row cap.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Corner Cases

- **E1:** an empty batch

##### UTAC-2: When the batch is empty, the system shall return an empty file
**Covers:** E1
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

- Empty-batch test result showing a CSV containing only the column headers.
  - **Planned Evidence Score** - 4/7. Call the export directly with an empty batch.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

</details>

### Delivery Testable Acceptance Criteria

#### Happy Path

None

#### Failure Scenarios

None

#### Corner Cases

None

## PR Breakdown

### PR-1. [ ] Widget export streaming

**Tasks**: [Task 1], [Task 2]

**Covers**: UTAC-1, UTAC-2

**Tests**: T1

**Depends on**: none

**Branch**: `feat/widget-export-stream`

### PR-2. [ ] Widget export row cap

**Tasks**: [Task 4]

**Covers**: UTAC-3

**Tests**: T4

**Depends on**: PR-1

**Gates**: [Task 3]

**Branch**: `feat/widget-export-cap`

[Task 1]: #1-stream-the-csv-writer
[Task 2]: #2-add-the-row-cap-setting
[Task 3]: #3-gate-prove-on-stage-that-a-10k-row-export-finishes-under-30s
[Task 4]: #4-reject-over-cap-batches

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

### 2. Add the row-cap setting

**Depends on**:
- Task 1

**Brief Description**: Add the configurable row-cap setting the export reads.

**Testable Acceptance criteria**:
- The over-cap response task verifies the setting through its cap test.

**Verification**: `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/row-cap-setting.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): add the row-cap setting`

### 3. [Gate] Prove on Stage that a 10k-row export finishes under 30s

**Depends on**: none

**Brief Description**: Run one 10k-row export on Stage and record its duration in the evidence file.

**Testable Acceptance criteria**:
- one Stage export of 10k rows finishes under 30s

**Verification**: the evidence file holds the export's request and its duration

### 4. Reject over-cap batches

**Depends on**:
- Task 2
- Task 3

**Brief Description**: Add the row-cap check and 413 response.

**Testable Acceptance criteria**:
- Covers UTAC-3 through the 1 test tagged T4.

**Verification**: `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/cap-check.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): reject batches over the row cap`

## Files to Create or Modify

<details>
<summary>Files union</summary>

- `src/widget-export/stream.ts`
- `src/widget-export/row-cap-setting.ts`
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
