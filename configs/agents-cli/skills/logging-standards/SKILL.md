---
name: logging-standards
description: Use when adding, changing or reviewing logs, progress updates or traces. Covers what to log, which level to use and how to protect sensitive data.
user-invocable: false
instructions-budget: 15
---

# Logging standards

See [code standards](../code-standards/SKILL.md) for runtime messages and [documentation standards](../doc-standards/SKILL.md) for project terms.

## Where to log

- [Instruction] Let the controller handle logging. Avoid duplicate `info` entries across layers. Helpers can use `debug`. Use `info` in a helper only for facts the controller cannot see.
  - [Why] Duplicate entries make one event look like several.

- [Instruction] When the caller supplies logging or tracing context, group the request ID, user and trace in one optional `ctx` object.
  - [Why] Otherwise every layer has to pass separate values that the business logic may never use.

## Which level to use

- [Instruction] Choose the level by cause. Use `info` for expected events and invalid caller input, `warn` for degraded service or recovery, and `error` for failures that need action.
  - [Why] Warnings for invalid requests make normal traffic look like a service problem.

  - [Example] `info` covers a 400 for invalid input, a lookup with no match, a disabled feature flag, an operation starting or ending, and an outbound call.

  - [Example] `warn` covers a fallback after the primary service fails, a successful retry or recovery from an unexpected state.

  - [Example] `error` covers a call that fails after all retries or a payload no mapper can process.

- [Instruction] When `info` reports counts, IDs or status, pair it with a `debug` entry containing the full permitted payload. Sort copies of arrays for the log.
  - [Why] Short summaries cost less to write and scan. Engineers can enable details without changing the order of the original data.

## What to record

- [Instruction] Before shipping logs, ask the user which sensitive fields to include. Check CPF, CNPJ, email, addresses, tokens and free text individually. Never log secret credentials.
  - [Why] A field that helps diagnose one problem can expose someone's personal data.

- [Instruction] When an operation fails, log the full input that caused it. Always remove secrets. Mask other sensitive values unless the user approved those specific fields.
  - [Why] Engineers can reproduce the failure without tracking down the original request.

- [Instruction] Give the level, timestamp, correlation or trace ID, message and context separate searchable fields.
  - [Why] Engineers can filter by request or level without parsing a string.

- [Instruction] Use `grep` to find the key the codebase already uses for a value. Reuse it when it exists.
  - [Why] A search for one key misses entries under another.
  - [Example] If the application logs `schoolDocNumber`, use `extendContext({ schoolDocNumber: CNPJ })` instead of introducing `cnpj`.

- [Instruction] Keep every key. Use `null` for an empty field.
  - [Why] A missing key can mean an older version ran or the code never reached that step.
  - [Example] In JavaScript, use `category: category ?? null`. Both `...(category && { category })` and `category: undefined` can omit the key from JSON.

## How to show progress

- [Instruction] For work lasting more than a minute, log progress regularly. Include the amount completed and the total when known.
  - [Why] People can tell whether a long calculation or transfer is still advancing.

- [Instruction] Show progress in I/O loops with a counter such as `[3/70] item-name`.
  - [Why] If the loop stalls, the last entry identifies where it stopped.

## Keep logging safe

- [Instruction] Use values already available where you log. Never add branches, variables, pass-through parameters or early returns just for logging.
  - [Why] Extra control flow makes the operation harder to follow.
  - [Example] Log `professorLinesCount: professorLines.length` even when the count is zero. Skip the `if (professorLines.length > 0)` guard.

- [Instruction] Handle empty or undefined inputs in every reducer, property lookup and template expression used for logging.
  - [Why] A log statement that throws can interrupt the operation and hide the original failure.
