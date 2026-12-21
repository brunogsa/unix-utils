# Reliability Checklist

Both `to-plan` and the review's bug hunt use this checklist so the plan and its review apply the same reliability checks.

An item applies only when its trigger matches the diff. Apply the check of each matched item, and raise a finding for each matched item the diff breaks.

Only approved findings-to-harness proposals can change this checklist. For each escaped reliability bug, propose one new item for a new class or a Strengthen for an existing class.
Never add or edit an item automatically.

This repo is public. Describe incidents generically and use `<work-repo>` placeholders. For seed items, write "seed - no incident yet" in place of an incident.

---

## Retries

- Trigger: the diff adds or changes a retry loop, a retry decorator, or a queue redelivery setting.
- Check: the retried operation is safe to run twice, the attempts are bounded, and the wait between attempts grows or is capped.
- Incident: seed - no incident yet.

## Migrations

- Trigger: the diff adds or changes a database migration or a backfill script.
- Check: the migration works on a populated table, can be re-run after a partial failure, and keeps deployed code working.
- Incident: seed - no incident yet.

## Queues

- Trigger: the diff adds or changes a queue producer, a consumer, or a message handler.
- Check: a message delivered twice or out of order leaves the same end state, and a poison message goes to a dead-letter path.
- Incident: seed - no incident yet.

## Timeouts

- Trigger: the diff adds or changes a network call, a lock wait, or a job with a deadline.
- Check: the call has an explicit timeout shorter than its caller's timeout, and the timeout path leaves no half-written state.
- Incident: seed - no incident yet.

## Idempotency

- Trigger: the diff adds or changes a write reachable from a retry, a webhook, a queue message, or a user double-click.
- Check: running the write twice with the same input changes the end state once, through a key, a unique constraint, or a conditional write.
- Incident: seed - no incident yet.

## Persisted schema or message type change

- Trigger: the diff changes the shape of a persisted record, a stored document, or a message type that is queued or logged.
- Check: the new code loads data written before the change, such as a record missing the new field or holding the old value form.
- Incident: seed - no incident yet. Source: a quoted item in https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/, written here generically.
