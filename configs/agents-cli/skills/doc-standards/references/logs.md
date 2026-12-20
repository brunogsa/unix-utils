## Logs

Logs are runtime documentation: on-call reads them to see what the system did, so they follow the same reader-first rules.

### Log content and shape

- [Instruction] Log progress in I/O loops with a counter: `[3/70] item-name`.
  - [Why] Silent loops feel hung; the counter answers "progressing?" and "stuck where?" at once.

- [Instruction] Logs must be structured and queryable - level, timestamp, a correlation/trace id, message, and context - never bare string concatenation.
  - [Why] Structured logs are queryable; free-text needs grep + human pattern matching.

- [Instruction] On failure, log the full input that caused the error.
  - [Why] A failure log without input is a hunt; with input, it's a reproduction case.

- [Instruction] When a log field has no value, log it as `null` - never leave the key out.
  - [Why] `null` tells on-call the field was checked and empty; a missing key might mean an old deploy or code that never ran.
  - [Example] Bad: `...(category && { category })`. Good: `category: category ?? null`. In JS, `category: undefined` also drops the key.

- [Instruction] Name a log key the way the codebase already logs that value - grep for it before adding a new key.
  - [Why] Two keys for one value split every log search in two.
  - [Example] Bad: `extendContext({ cnpj: CNPJ })`. Good: `extendContext({ schoolDocNumber: CNPJ })`, the name the rest of the code already logs.

- [Instruction] When a log payload may carry sensitive data (CPF, CNPJ, email, address, tokens, free-text), surface the candidate fields and ask before shipping - never silently include or drop them.
  - [Why] Silent-include leaks PII; silent-drop robs the choice - both replace an explicit per-field pick with a default.

### Log levels and log code

- [Instruction] Pick a log level by who caused the condition - the system's own degradation is `warn`, a caller's invalid input is `info`.
  - [Why] Warn-rate is only alertable if it tracks the system's health; a warn per bad request makes it a traffic counter.
  - [Example] `info` - designed outcomes: a 400 on an invalid body, a not-found lookup, a feature flag off, operation start/end, outbound calls.
  - [Example] `warn` - degradation the system itself absorbed: a fallback served after the primary failed, a retry that succeeded, an unexpected-but-recoverable state normalized.
  - [Example] `error` - a failure the system must act on: a downstream call that exhausted its retries, a payload no mapper can process.

- [Instruction] Pair each `info` log (counts/IDs/status) with a `debug` log carrying the full payload (sorted arrays).
  - [Why] `info` stays cheap and scannable always-on; the heavy `debug` detail rides alongside for when you need it.

- [Instruction] Never add code whose only purpose is to emit a log - no log-only branch, variable, threaded parameter, or early return.
  - [Why] A log-only branch buys observability an inline log already gives, and charges every future reader for the extra path.
  - [Example] Bad: `if (professorLines.length > 0) { logger.debug({ message: '…' }) }`. Good: log unconditionally and carry `professorLinesCount: professorLines.length` in the payload.

- [Instruction] Logs must never crash the flow - every reducer/accessor/template expression must tolerate undefined or empty inputs.
  - [Why] Telemetry that crashes the flow removes the very thing meant to help you debug.
