# Non-deterministic bugs

Read this when a bug does not reproduce on every run, or before trusting a `git bisect` verdict on a flaky test.

- Make intermittent failures happen more often. Repeat the steps 100×, increase load or competition for shared resources, or narrow the timing window.
  - A bug that appears in 30% of runs is frequent enough to investigate without waiting for a deterministic failure.

- Rerun an intermittent test 3+ times on the commit bisection identified as "first bad". Unless it fails every time, discard the verdict and investigate outside the commit range.
  - `git bisect` assumes repeatable results. Environment or contention can produce a false "first bad" commit.
