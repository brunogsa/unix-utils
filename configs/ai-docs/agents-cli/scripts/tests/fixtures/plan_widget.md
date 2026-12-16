# Plan: Widget export

Spec: spec_widget.md

## Technical Approach & High Level Architecture

Stream a CSV from the widgets table.

## Threat Model

- [x] permissions change (who can see/do what)

N/A - export is read-only, reuses the existing export permission.

## General Flow

Operator clicks export -> server streams CSV.

## Test Design

```
// widget-export
describe("WidgetExportUseCase", () => {
  // Happy cases
  it("should stream a CSV file when the operator requests an export");    // UTAC-1 T1
  // Corner cases
  it("should return a header-only CSV when the batch is empty");   // UTAC-2 T1
  // Failure scenarios
  it("should return a 413 when the batch exceeds the row cap");  // UTAC-3 T2
});
```

## Task Breakdown

### 1. Stream the CSV writer

**Depends on**: none

**Brief Description**: Add the streaming CSV writer and wire the happy/corner paths.

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): stream CSV for a batch`

### 2. Reject over-cap batches

**Depends on**:
- Task 1

**Brief Description**: Add the row-cap check and 413 response.

**Commits (sketch, minimum)**:
  1. `~/repo` - `feat(widget-export): reject batches over the row cap`

## PR Breakdown

### PR-1. [ ] Widget export streaming

**Tasks**: 1, 2

**Depends on**: none

**Branch**: `feat/widget-export-stream`

## Open Questions

N/A - no open question; streaming covers the full range without pagination.

# Appendix

## Task Details

<details>
<summary>Task 1 - Stream the CSV writer</summary>

**Testable Acceptance criteria**:
- UTAC-1
- UTAC-2

**Verification**:
- `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/stream.ts`

</details>

<details>
<summary>Task 2 - Reject over-cap batches</summary>

**Testable Acceptance criteria**:
- UTAC-3

**Verification**:
- `npm test -- widget-export`

**Files (logical order)**:
- `src/widget-export/cap-check.ts`

</details>

## Technical Decisions

<details>
<summary><strong>DECISION:</strong> row cap at 10k</summary>

- **DECISION:** __Chose__ `10k row cap`, __because__ `matches the spec's KPI`
  - __Discarded__ **`unbounded`**: `unbounded memory risk`

</details>
