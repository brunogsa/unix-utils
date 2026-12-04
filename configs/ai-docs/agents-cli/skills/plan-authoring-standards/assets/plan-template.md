# Plan:

Spec:

Linear:

tdd-mode: bottom-up|top-down

---
## Executive Summary

Follow `design-docs` for what this section holds and how long it runs.

---
## Glossary

Use [glossary-standards](../../glossary-standards/SKILL.md) to select and order terms. Give each retained term one bullet with what it means and why readers need it. Write "None." when this plan adds no new term.

---
## Technical Facts

---
## Technical Approach & High Level Architecture

---
## Threat Model

- [ ] untrusted input enters (user input, webhooks, files, LLM output)
- [ ] permissions change (who can see/do what)
- [ ] personal data (PII/LGPD) is stored, logged, or shared
- [ ] a secret/credential is read, written, or could be logged
- [ ] code, shell, or SQL is built from input (injection)

---
## General Flow

---
## Test Design

### Layers per slice

Only for `tdd-mode: top-down`; follow the top-down layers rules `plan-authoring-standards` returns. Delete this part for bottom-up.

---
## Verification

The agreed proof list, one row per item; `evidence-standards` holds the proof catalog and scale.

| Item | Proof-scale step | Before or after deploy | Who | When |
|---|---|---|---|---|
|  |  |  |  |  |

Confirmed by user:

Prod check after deploy: yes|no

---
## Verification per TAC

| TAC | Verification level | Why | Proof artifact |
|---|---|---|---|
|  |  |  |  |

---
## Task Breakdown

### 1.

**Depends on**:

**Brief Description**:

**Commits (sketch, minimum)**:

---
## PR Breakdown

### PR-1.

**Tasks**:

**Depends on**:

**Revert steps**:

**Flag or smaller first step**:

**Branch**:

**Linear**:

### PR-2.

**Tasks**:

**Depends on**:

**Revert steps**:

**Flag or smaller first step**:

**Branch**:

**Linear**:

---
## Open Questions

- **QUESTION:**

---
# Appendix

## Task Details

<details>
<summary>Task N - </summary>

**Testable Acceptance criteria**:

**Verification**:

**Files (logical order)**:

</details>

## Files to Create or Modify

<!-- Machine-facing: the body sits inside a <details> block collapsed by default, with this ## heading left outside it. Every other section written for scripts or the executing agent follows the same shape. -->

<details>
<summary>Files union</summary>

- `path/to/file`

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
