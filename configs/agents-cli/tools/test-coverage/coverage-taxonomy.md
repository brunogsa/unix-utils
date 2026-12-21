# Coverage Taxonomy - corner cases and failure modes

Use this checklist through `test-standards` to spot common edge cases and failure modes during interviews, design, testing and review. Keep the categories here so everyone checks the same list.

In a spec, trace every foreseeable failure and corner case for the change, including cases specific to the domain that this list misses.

## Corner cases (data-shape boundaries)

For each input field or collection the change touches:

- empty / single / many / max-size / overflow
- null / undefined / missing
- unicode / whitespace-only / leading-trailing spaces
- duplicate / out-of-order entries
- boundary numbers (0, -1, MAX_INT, off-by-one)
- caps and limits - a cap of N owes an explicit N+1 case proving the cap engages
- numeric precision (float rounding, division remainders, shares that must reconcile to a total, currency as cents vs float)
- clock / timezone / DST boundaries (midnight, month-end, leap day)
- timestamp format / offset (ISO-8601 vs epoch, `Z` vs `+00:00`, fractional seconds, naive vs zoned)
- combined / composed filters (multiple filters active at once)

## Failure modes (adverse interactions and dependencies)

For each dependency call and state-changing operation - every call owes at minimum its success, error-response, and timeout/never-responds branches:

- validation error (4xx)
- downstream timeout / never-responds
- downstream 5xx
- partial failure (some items succeed, some fail)
- auth / authz failure
- rate limits / throttling (429)
- concurrency / race / double-submit
- idempotency (repeat-request behavior)
- network drop mid-operation
- datastore unavailable / deadlock / constraint violation
- crash mid-transaction (what state does the retry see?)
- cache in both directions - populate and read back, then clear or invalidate (value gone, refetch reloads)
- stale cache (serving pre-change data after the change lands)
- resource exhaustion (disk / memory / connection pool / queue backpressure)

For a guard that must block an action, test every failure path. Include missing input, parse errors, unmatched cases and dependency failures. Assert that the action stays blocked in each case.

### Async delivery (event/message consumers)

For each event or message the change consumes or emits:

- duplicate delivery (at-least-once redelivery)
- out-of-order delivery
- redelivery after partial processing (consumer crashed mid-message)
- poison message / dead-letter path

## Classification and probing notes

Concurrency and idempotency file under failure modes (adverse interaction with state), not corner cases (data shape) - probe and checklist them there.

Both take concrete forms per layer: on a UI, the control stays disabled during fetch; on an API, idempotency keys and retry-resistant operations.

Duplicate / out-of-order *entries* (data inside one input list) are a corner case; duplicate / out-of-order *delivery* (the broker re-sends or reorders messages) files under async failure modes.
