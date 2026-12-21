---
name: measure-code-changes
description: Measure source changes and historical coupling for a pinned range. Writes measurements to the supplied run directory. Trusted full runs can repair verified local detector configuration.
user-invocable: false
---

# Measure code changes

Accept the repository, base, reviewed SHA, run directory, session ID, execution policy and any gate decision, ranking or prior report paths.
Let the metrics command validate report reuse. Reuse coupling for the same pinned range. For a layer map alone, return the [declared or inferred layers](references/layer-map.md) without running measurements.

Follow [measurement preparation](references/metrics-leg.md) for full, source-only or non-Git inputs. Return metrics JSON or its failure reason, the layer map when applicable, tool and setup outcomes, and the coupling result.
The review worker uses these results without repeating the measurements.
