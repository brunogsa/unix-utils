# When there's no single root cause

Read this when you conclude a bug has no single root cause, before you accept it as environmental, timing-dependent, or external.

- [Instruction] If you find no single root cause, question your analysis first. Investigate thoroughly before concluding the cause is environmental, timing-dependent or external.
  - [Why] Incomplete investigations account for about 95% of "no root cause" claims. Stopping early can hide the cause.

Once you confirm an external cause, make the next occurrence visible and recoverable.

- [Instruction] Document what you ruled out before confirming an external cause.
  - [Why] Without that record, the next investigator has to repeat the same checks.

- [Instruction] Make sure you can detect and recover from confirmed external failures. Cap retries, set a timeout or raise a clear error, and log or monitor the next occurrence.
  - [Why] Otherwise the same failure can recur silently.
