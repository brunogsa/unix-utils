# Non-deterministic bugs

Read this when a bug does not reproduce on every run, or before trusting a `git bisect` verdict on a flaky test.

- [Instruction] Increase the failure rate for intermittent bugs by repeating the reproduction 100×, adding load or contention, or narrowing the timing window.
  - [Why] A bug that appears in 30% of runs is frequent enough to investigate without waiting for a deterministic failure.

- [Instruction] Rerun a flaky test 3+ times on the bisected "first bad" commit. Unless it fails every time, discard the verdict and investigate outside the commit range.
  - [Why] `git bisect` assumes repeatable results. Environment or contention can produce a false "first bad" commit.
