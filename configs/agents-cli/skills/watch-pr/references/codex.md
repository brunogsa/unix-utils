# Waiting in Codex

Keep the turn active and wait silently with `clock.sleep` or foreground shell `sleep`.

- Wait at most 60 seconds per call and recheck the clock after each wakeup.

- Run the next poll as soon as it is due and calls are allowed.
