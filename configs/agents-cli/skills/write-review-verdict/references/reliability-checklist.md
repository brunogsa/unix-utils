# Reliability Checklist

Both `to-plan` and the review's bug hunt use this checklist so the plan and its review apply the same reliability checks.

Check each item whose trigger matches the diff. Raise a finding for every applicable check the change fails.

Only approved findings-to-harness proposals can change this checklist. For each reliability bug missed in review, propose a new item for a new category or a Strengthen for an existing one.
Never add or edit an item automatically.

This repo is public. Describe incidents generically and use `<work-repo>` placeholders. For seed items, write "seed - no incident yet" in place of an incident.

---

## Retries

- Trigger: the diff adds or changes a retry loop, a retry decorator, or a queue redelivery setting.
- Check: Running the operation twice is safe. Attempts have a limit, and the delay between attempts grows or has an upper bound.
- Incident: seed - no incident yet.

## Migrations

- Trigger: the diff adds or changes a database migration or a backfill script.
- Check: the migration works on a populated table, can be re-run after a partial failure, and keeps deployed code working.
- Incident: seed - no incident yet.

## Queues

- Trigger: the diff adds or changes a queue producer, a consumer, or a message handler.
- Check: Duplicate or out-of-order delivery leaves the same final state. Messages that consistently fail go to a dead-letter destination.
- Incident: seed - no incident yet.

## Timeouts

- Trigger: the diff adds or changes a network call, a lock wait, or a job with a deadline.
- Check: The call has an explicit timeout shorter than its caller's. A timeout leaves no partial writes.
- Incident: seed - no incident yet.

## Idempotency

- Trigger: the diff adds or changes a write reachable from a retry, a webhook, a queue message, or a user double-click.
- Check: A key, unique constraint or conditional write ensures that repeating the same write with the same input changes the final state only once.
- Incident: seed - no incident yet.

## Persisted schema or message type change

- Trigger: the diff changes the shape of a persisted record, a stored document, or a message type that is queued or logged.
- Check: The new code loads older data, including records that lack the new field or use the old value format.
- Incident: seed - no incident yet. Source: a quoted item in https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/, written here generically.
