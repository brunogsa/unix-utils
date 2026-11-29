# When there's no single root cause

Read this when you conclude a bug has no single root cause, before you accept it as environmental, timing-dependent, or external.

- [Instruction] When you conclude a bug has no single root cause, default to suspecting your own analysis first; only after thorough investigation accept it as environmental, timing-dependent, or external.
  - [Why] ~95% of "no root cause" claims are incomplete investigation - that belief is what stops you finding the real cause.

Once genuinely satisfied it's external, handle it so the next occurrence is a known state, not a silent recurring failure:

- [Instruction] Document what you ruled out to reach the external conclusion.
  - [Why] The next person to hit it needs your elimination trail, or they redo the whole investigation from scratch.

- [Instruction] Once a fault is confirmed external, make it a recoverable, observable state - cap retries, timeout, or raise a clear error, plus logging/monitoring firing on the next occurrence.
  - [Why] Left unhandled it returns as a silent failure; explicit handling plus an alert makes it visible and recoverable.
