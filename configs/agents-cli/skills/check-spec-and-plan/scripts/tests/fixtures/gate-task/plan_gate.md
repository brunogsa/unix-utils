# Plan: Widget export

Spec: spec_widget.md

Prod check after deploy: no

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

```mermaid
flowchart LR
    Request --> Permission{Can export?}
    Permission -->|Yes| CSV[CSV response]
    Permission -->|No| Denied[HTTP 403]
```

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

<a id="utac-1"></a>
##### UTAC-1: When the operator requests an export, the system shall stream the file
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch of widgets
- **When** the operator clicks export
- **Then** the system streams a CSV file

</details>

<a id="user-tests-1"></a>
<details>
<summary>Automated tests</summary>

- `src/widget-export/stream.test.ts`
  - `it("should stream a CSV file when the operator requests an export"); // T1`

</details>

<a id="user-proofs-1"></a>
<details>
<summary>Proofs</summary>

- Export test result showing a streamed CSV with the widget rows.
  - **Planned Evidence Score** - 4/7. Call the export directly with a batch of widgets.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Failure Scenarios

- **F1:** a batch above the row cap

<a id="utac-3"></a>
##### UTAC-3: If the batch exceeds the row cap, then the system shall reject the export
**Covers:** F1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** a batch above the row cap
- **When** the operator clicks export
- **Then** the system returns a 413 error

</details>

<a id="user-tests-3"></a>
<details>
<summary>Automated tests</summary>

- `src/widget-export/cap-check.test.ts`
  - `it("should return a 413 when the batch exceeds the row cap"); // T4`

</details>

<a id="user-proofs-3"></a>
<details>
<summary>Proofs</summary>

- Row-cap test result showing HTTP 413 for a batch above the cap.
  - **Planned Evidence Score** - 4/7. Call the export directly with a batch above the row cap.
  - **Required Score for category 'Backend & integrations'** - 6/7.

</details>

#### Corner Cases

- **E1:** an empty batch

<a id="utac-2"></a>
##### UTAC-2: When the batch is empty, the system shall return an empty file
**Covers:** E1
<details>
<summary>Scenario in Gherkin</summary>

- **Given** an empty batch
- **When** the operator clicks export
- **Then** the system returns a header-only CSV

</details>

<a id="user-tests-2"></a>
<details>
<summary>Automated tests</summary>

- `src/widget-export/stream.test.ts`
  - `it("should return a header-only CSV when the batch is empty"); // T1`

</details>

<a id="user-proofs-2"></a>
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

<a id="pr-1"></a>
### PR-1. [ ] Widget export streaming

<details>
<summary>Review PR 1</summary>

**Deliverable**:

Stream CSV exports, including empty batches.

**Tasks**:

- [Task 1. Stream the CSV writer](#task-1)
- [Task 2. Add the row-cap setting](#task-2)

**Dependencies**:

- none

**Acceptance criteria**:

- [UTAC-1: When the operator requests an export, the system shall stream the file](#utac-1)
- [UTAC-2: When the batch is empty, the system shall return an empty file](#utac-2)

**Tests**:

- [Export test 1](#user-tests-1)
- [Export test 2](#user-tests-2)

**Proofs**:

- [Export proof 1](#user-proofs-1)
- [Export proof 2](#user-proofs-2)

**Launch strategy**:

Start with small exports on Stage.

**Rollback**:

Restore the previous CSV writer.

**Branch**: `feat/widget-export-stream`

</details>

<a id="pr-2"></a>
### PR-2. [ ] Widget export row cap

<details>
<summary>Review PR 2</summary>

**Deliverable**:

Reject exports over the configured cap.

**Tasks**:

- [Task 4. Reject over-cap batches](#task-4)

**Dependencies**:

- [PR-1. Widget export streaming](#pr-1)
- [Task 3. Prove on Stage that a 10k-row export finishes under 30s](#task-3)

**Acceptance criteria**:

- [UTAC-3: If the batch exceeds the row cap, then the system shall reject the export](#utac-3)

**Tests**:

- [Export test 3](#user-tests-3)

**Proofs**:

- [Export proof 3](#user-proofs-3)

**Launch strategy**:

Check the cap on Stage before enabling production limits.

**Rollback**:

Disable the cap.

**Branch**: `feat/widget-export-cap`

</details>

## Open Questions

N/A - no open question; streaming covers the full range without pagination.

# Appendix

## Task Breakdown

<a id="task-1"></a>
### 1. Stream the CSV writer

<details>
<summary>Review task 1</summary>

**Dependencies**:

- none

**Brief Description**:

Add the streaming CSV writer and wire the happy/corner paths.

**Testable Acceptance criteria**:
- Covers UTAC-1 and UTAC-2 through the 2 tests tagged T1.

**Verification**:

- `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/stream.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): stream CSV for a batch`

</details>

<a id="task-2"></a>
### 2. Add the row-cap setting

<details>
<summary>Review task 2</summary>

**Dependencies**:

- [Task 1. Stream the CSV writer](#task-1)

**Brief Description**:

Add the configurable row-cap setting the export reads.

**Testable Acceptance criteria**:
- The over-cap response task verifies the setting through its cap test.

**Verification**:

- `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/row-cap-setting.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): add the row-cap setting`

</details>

<a id="task-3"></a>
### 3. [Gate] Prove on Stage that a 10k-row export finishes under 30s

<details>
<summary>Review task 3</summary>

**Dependencies**:

- none

**Brief Description**:

Run one 10k-row export on Stage and record its duration in the evidence file.

**Testable Acceptance criteria**:
- one Stage export of 10k rows finishes under 30s

**Verification**:

- the evidence file holds the export's request and its duration

</details>

<a id="task-4"></a>
### 4. Reject over-cap batches

<details>
<summary>Review task 4</summary>

**Dependencies**:

- [Task 2. Add the row-cap setting](#task-2)
- [Task 3. Prove on Stage that a 10k-row export finishes under 30s](#task-3)

**Brief Description**:

Add the row-cap check and 413 response.

**Testable Acceptance criteria**:
- Covers UTAC-3 through the 1 test tagged T4.

**Verification**:

- `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/cap-check.ts`

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): reject batches over the row cap`

</details>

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
