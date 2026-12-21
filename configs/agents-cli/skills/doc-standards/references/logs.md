## Logs

On-call engineers read logs to find out what the system did. Apply the same documentation rules to logs.

### Log content and shape

- [Instruction] Show progress in I/O loops with a counter like `[3/70] item-name`.
  - [Why] The counter answers "progressing?" and "stuck where?" when a loop appears to hang.

- [Instruction] Emit structured, queryable logs with a level, timestamp, correlation or trace ID, message and context. Avoid bare string concatenation.
  - [Why] Searching free text requires grep and manual pattern matching.

- [Instruction] On failure, log the full input that caused the error.
  - [Why] The input lets engineers reproduce the error without searching for the original request.

- [Instruction] Keep every log key and use `null` for an empty field.
  - [Why] `null` confirms an empty field. A missing key may mean an old deployment or code that never ran.
  - [Example] Bad: `...(category && { category })`. Good: `category: category ?? null`. In JS, `category: undefined` also drops the key.

- [Instruction] Search the codebase with grep and reuse the existing log key for the value when one exists.
  - [Why] Two keys for one value split every log search in two.
  - [Example] Bad: `extendContext({ cnpj: CNPJ })`. Good: `extendContext({ schoolDocNumber: CNPJ })`, the name the rest of the code already logs.

- [Instruction] Before shipping logs that may contain sensitive data such as CPF, CNPJ, email, addresses, tokens or free text, identify each candidate field and ask whether to include it.
  - [Why] Including fields by default risks leaking personal data. Omitting them also bypasses the per-field decision.

### Log levels and log code

- [Instruction] Choose the log level by cause. Use `warn` for system degradation and `info` for invalid caller input.
  - [Why] If each bad request generates a warning, the warning rate tracks traffic and obscures system health.
  - [Example] Use `info` for expected outcomes like a 400 on an invalid body, a not-found lookup, a disabled feature flag, operation start and end, or outbound calls.

  - [Example] Use `warn` when the system recovers, such as when it serves a fallback after primary failure, retries successfully or normalizes an unexpected but recoverable state.

  - [Example] Use `error` for failures that require action, such as a downstream call that exhausted its retries or a payload no mapper can process.

- [Instruction] Pair each `info` log of counts, IDs or status with a `debug` log containing the full payload with sorted arrays.
  - [Why] Always-on `info` stays cheap to emit and easy to scan. Engineers can enable `debug` for details.

- [Instruction] Never add branches, variables, parameters passed through calls or early returns solely for logging.
  - [Why] An inline log gives the same information without adding another execution path for readers to trace.
  - [Example] Bad: `if (professorLines.length > 0) { logger.debug({ message: '…' }) }`. Good: log unconditionally and carry `professorLinesCount: professorLines.length` in the payload.

- [Instruction] Make every reducer, accessor and template expression in logs tolerate undefined or empty inputs so logging never interrupts the operation.
  - [Why] If logging crashes, engineers lose the evidence they need to diagnose the original failure.
