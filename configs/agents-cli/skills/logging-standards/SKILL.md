---
name: logging-standards
description: Use before adding, changing or reviewing log statements, progress reporting or tracing. Choose the event, level, fields and context to log.
user-invocable: false
instructions-budget: 15
---

# Logging standards

## Responsibility and progress

- [Instruction] Let the controller own logging. Avoid duplicate `info` across layers. Helpers may log at `debug`, or at `info` only for facts the controller cannot observe.
  - [Why] When only one layer logs each fact, readers know where to look and see each event once.

- [Instruction] When a caller provides context for logging or tracing, group the request ID, user and trace in one optional `ctx` object.
  - [Why] Separate parameters for these values complicate every layer, even where the business logic ignores them.

- [Instruction] For work that takes more than one minute, log progress at regular intervals. Include completed work and the total when known.
  - [Why] People need to tell whether a calculation or a slow transfer is still making progress.

- [Instruction] Show progress in I/O loops with a counter like `[3/70] item-name`.
  - [Why] If a loop seems to hang, the counter shows whether it is advancing and where it stopped.

## Fields and sensitive data

- [Instruction] Write logs with separate, searchable fields for the level, timestamp, correlation or trace ID, message and context. Do not combine them into one string.
  - [Why] Separate fields let engineers filter by request ID or level without parsing the message.

- [Instruction] On failure, log the full input that caused it. Exclude secrets and mask sensitive values unless the user approved those fields.
  - [Why] The input lets engineers reproduce the error without searching for the original request.

- [Instruction] Keep every log key and use `null` for an empty field.
  - [Why] `null` confirms an empty field. A missing key may mean an old deployment or code that never ran.
  - [Example] Replace `...(category && { category })` with `category: category ?? null`. In JavaScript, `category: undefined` also drops the key.

- [Instruction] Search the codebase with grep and reuse the existing log key for the value when one exists.
  - [Why] A search for one key misses records that use the other.
  - [Example] Replace `extendContext({ cnpj: CNPJ })` with `extendContext({ schoolDocNumber: CNPJ })` to match the name the rest of the code already logs.

- [Instruction] Before shipping logs, ask which sensitive fields to include. Check CPF, CNPJ, email, addresses, tokens and free text individually. Never log secret credentials.
  - [Why] Including a field by default can expose personal data. Omitting it by default also skips the decision.

## Levels and messages

For runtime messages, see [code-standards](../code-standards/SKILL.md). For project terms, see [doc-standards](../doc-standards/SKILL.md).

- [Instruction] Choose the log level by cause. Use `warn` for system degradation and `info` for invalid caller input.
  - [Why] If each bad request generates a warning, the warning rate tracks traffic and obscures system health.
  - [Example] Use `info` for expected outcomes like a 400 for an invalid body, a lookup with no match, a disabled feature flag, operation start and end, or outbound calls.

  - [Example] Use `warn` when the system recovers, for example by using a fallback after the primary fails, retrying successfully or returning to normal after an unexpected state.

  - [Example] Use `error` for failures that require action, such as a call to another service that failed after every retry or a payload no mapper can process.

- [Instruction] Pair each `info` log of counts, IDs or status with a `debug` log containing the full permitted payload. Sort copies of the arrays for the log.
  - [Why] Short `info` entries cost less to write and take less time to scan. Engineers can enable `debug` for details.

- [Instruction] Never add branches, variables, pass-through parameters or early returns solely for logging. Use context already available at the call site.
  - [Why] An inline log gives the same information without adding another execution path for readers to trace.
  - [Example] Replace `if (professorLines.length > 0) { logger.debug({ message: '…' }) }` with an unconditional log that includes `professorLinesCount: professorLines.length` in the payload.

- [Instruction] Make every reducer, accessor and template expression in logs tolerate undefined or empty inputs so logging never interrupts the operation.
  - [Why] If logging crashes, engineers lose the evidence they need to diagnose the original failure.
