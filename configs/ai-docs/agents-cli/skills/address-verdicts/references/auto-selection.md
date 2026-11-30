# Select findings for automatic review

- `--auto` - never prompt; the AI judge rules every finding the developer would otherwise mark, and each ends `APPLIED`, `SKIPPED (<reason>)` or `INVALID`, with the AI judge as decider.

  - A valid finding the judge declines reads `SKIPPED (<why the judge declined it>)` with its evidence below, never `INVALID`.

  - A finding the judge cannot decide reads `SKIPPED (<why the judge could not decide>)` with its evidence below.

  - With an explicit list a caller passed, the judge rules only what would otherwise prompt, an ambiguity §2 would ask about; every other listed finding is applied as listed.
