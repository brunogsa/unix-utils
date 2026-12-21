
## Why the §3 legs have a 30-minute target and per-phase marks

The user waits for each run. A two-hour review per PR delays the whole stack.

The target covers §3 from the first leg's start to the last leg's end. The workflow controls this interval. Time spent applying fixes depends on how many findings the judge selects.

Exclude time spent merging (§4.1), judging (§4.2) and applying fixes (§6). Report total time without a target.

Mark the §3 legs once per run. The Scout leg never reruns and no leg restarts after §6, so the span excludes judge and apply time.
Report `timing: not measured` if the run lacks a measured §3 span.

The clock script records marks so the user can compare phase times across runs and tune the gate. Its history counts runs over target using the §3 span.
