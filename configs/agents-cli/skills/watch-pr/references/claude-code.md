# Waiting in Claude Code

Round the next allowed poll time up to the next whole minute in local time for cron.

- When that minute is before the deadline, schedule the exact prompt `/watch-pr --resume` as a one-shot `CronCreate`.

- On confirmed scheduling, end the turn with exactly `(_')> Next watch-pr poll scheduled.` so the Stop hook skips the alert.

- If you cannot schedule the poll or it would start at or after the deadline, wait in the current turn using [foreground waits](codex.md).

- If a scheduled resume wakes early, finish the [foreground wait](codex.md) in that turn before calling GitHub.
