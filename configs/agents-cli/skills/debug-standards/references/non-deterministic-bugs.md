# Non-deterministic bugs

Read this when a bug does not reproduce on every run, or before trusting a `git bisect` verdict on a flaky test.

- [Instruction] On a non-deterministic bug, raise the reproduction rate - loop the repro 100×, add load or contention, narrow the timing window - rather than waiting for a clean repro.
  - [Why] A bug reproducing 30% per loop-run is already debuggable; demanding determinism first blocks progress on these bugs.

- [Instruction] On a flaky test, re-run the bisected "first bad" commit 3+ times; if it doesn't deterministically fail, discard the verdict and look outside the commit range.
  - [Why] `git bisect` assumes determinism; a flaky test yields a false "first bad" outside the range: env, contention.
