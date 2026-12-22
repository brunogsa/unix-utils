---
name: measure-code-changes
description: Measure source changes and historical coupling for a pinned range. Writes measurements to the supplied run directory. Trusted full runs can repair verified local detector configuration.
user-invocable: false
---

# Measure code changes

Accept the repository, base, reviewed SHA, run directory, session ID, execution policy and any gate decision, ranking or prior report paths.

Report detector gaps by default. Only repair detectors when the caller explicitly requests repairs in a trusted full run. A report-only request always leaves configuration untouched.

Let the metrics command decide whether an earlier report is reusable. Reuse change coupling results for the same commits.

The [coupling check](scripts/find-change-coupling.py) identifies files that often change together. Its [tests](scripts/tests/) cover the comparison.

If the caller asks only for a layer map, return the [declared or inferred layers](references/layer-map.md) without running measurements.

Follow [measurement preparation](references/metrics-leg.md) for full, source-only or non-Git inputs.

Return the metrics JSON or the reason measurement failed, the layer map when applicable, tool and setup outcomes, and the change coupling result.

The reviewer uses these results without repeating the measurements.
