## Logs

On-call engineers read logs to find out what the system did. Apply the same documentation rules to logs.

### Log content and shape

- [Instruction] Show progress in I/O loops with a counter like `[3/70] item-name`.
  - [Why] If a loop seems to hang, the counter shows whether it is advancing and where it stopped.

- [Instruction] Write logs with separate, searchable fields for the level, timestamp, correlation or trace ID, message and context. Avoid simply joining strings.
  - [Why] Searching free text requires grep and manual pattern matching.

- [Instruction] On failure, log the full input that caused the error.
  - [Why] The input lets engineers reproduce the error without searching for the original request.

- [Instruction] Keep every log key and use `null` for an empty field.
  - [Why] `null` confirms an empty field. A missing key may mean an old deployment or code that never ran.
  - [Example] Replace `...(category && { category })` with `category: category ?? null`. In JavaScript, `category: undefined` also drops the key.

- [Instruction] Search the codebase with grep and reuse the existing log key for the value when one exists.
  - [Why] Two keys for one value split every log search in two.
  - [Example] Replace `extendContext({ cnpj: CNPJ })` with `extendContext({ schoolDocNumber: CNPJ })` to match the name the rest of the code already logs.

- [Instruction] Before shipping logs, identify each field that might contain sensitive data (CPF, CNPJ, email, addresses, tokens or free text). Ask whether to include each one.
  - [Why] Including a field by default can expose personal data. Omitting it by default also skips the decision.

### Log levels and log code

- [Instruction] Choose the log level by cause. Use `warn` for system degradation and `info` for invalid caller input.
  - [Why] If each bad request generates a warning, the warning rate tracks traffic and obscures system health.
  - [Example] Use `info` for expected outcomes like a 400 for an invalid body, a lookup with no match, a disabled feature flag, operation start and end, or outbound calls.

  - [Example] Use `warn` when the system recovers, for example by using a fallback after the primary fails, retrying successfully or returning to normal after an unexpected state.

  - [Example] Use `error` for failures that require action, such as a call to another service that failed after every retry or a payload no mapper can process.

- [Instruction] Pair each `info` log of counts, IDs or status with a `debug` log containing the full payload with sorted arrays.
  - [Why] Always-on `info` stays cheap to emit and easy to scan. Engineers can enable `debug` for details.

- [Instruction] Never add branches, variables, parameters passed through calls or early returns solely for logging.
  - [Why] An inline log gives the same information without adding another execution path for readers to trace.
  - [Example] Replace `if (professorLines.length > 0) { logger.debug({ message: '…' }) }` with an unconditional log that includes `professorLinesCount: professorLines.length` in the payload.

- [Instruction] Make every reducer, accessor and template expression in logs tolerate undefined or empty inputs so logging never interrupts the operation.
  - [Why] If logging crashes, engineers lose the evidence they need to diagnose the original failure.
